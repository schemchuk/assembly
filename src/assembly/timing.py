"""Timing and lip sync (ADR 004, 006): plan + assets -> the resolved timeline for the engine.

Voice drives timing. Everything is counted in whole frames at the profile's fps from a
running cursor, so nothing drifts:

- A shot with lines plays them back to back from its start, a short breath between two
  lines, and ends a tail after the last one. When that needs more than the plan gave, the
  shot is stretched and listed in ``retimed``; when the voice fits, the shot keeps the
  plan's length (the director's hold is never cut).
- A shot without lines keeps the plan's length.
- Speech is never cut: a line lasts as long as its audio, rounded up to a frame.
- If the total leaves the plan's length by more than the tolerance (the plan's style, else
  15%), timing fails naming the most stretched shot.

Mouth levels per frame (0 closed, 1 open, 2 wide) come from each line's WAV loudness, the
method Hivewood proved; levels a project supplies win.

Transitions, captions and sound (T09) are resolved here too, so the engine only draws:

- A shot's ``transition`` is how it passes into the next. The cuts (``cut``, ``match_cut``,
  ``smash_cut``, ``jump_cut``) change the picture between two frames: what makes them a
  match, a smash or a jump is in the shots the plan chose, not in the join. ``dissolve``
  and ``whip`` overlap the two shots in a window centred on the cut; ``fade`` goes down to
  black at the end of the shot and up from black at the start of the next. Each shot gives
  at most half its length to one side, so windows never meet and nothing moves in time:
  the voice keeps its frames. ``end`` closes the reel on its last frame; the last shot
  with ``fade`` fades to black, with anything else it just ends.
- Captions are the lines' own text, never changed: each line whole while it plays, or word
  by word from the line's word timings (profile ``captions``), in the upper safe band of
  the frame or just above a phone's controls (profile ``captions_at``, default ``top``).
- The audio track: every line from its first frame, every sound from its shot's start.
"""

from __future__ import annotations

import math
import wave
from array import array
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from assembly import plan as plan_mod
from assembly.assets import Assets
from assembly.check import line_pose, sound_id, sound_problem
from assembly.plan import Plan

FORMAT = 1  # timeline JSON version, read by the engine
TOLERANCE = 0.15  # ADR 004 default share of the plan's length
BREATH_S = 0.25  # between two lines in one shot
TAIL_S = 0.25  # after a shot's last line
MOUTH_OPEN = 0.18  # frame loudness, as a share of the line's loud level, that opens the mouth
MOUTH_WIDE = 0.85  # ... and that opens it wide
# Seconds each side of the cut gives to a transition (the window is twice this).
TRANSITION_HALF_S = {"dissolve": 0.25, "whip": 0.15, "fade": 0.3}
CAPTIONS = "line"  # the profile default
CAPTIONS_AT = "top"  # the profile default: the upper safe band
CAPTION_ROWS = 3  # at most this many rows on screen at once; a longer line comes in pages
CAPTION_EM = 0.6  # Noto Sans Bold's mean glyph width in em, Latin and Cyrillic, a little wide
PARALLAX = 0.5  # the profile default: the far layer moves half as far as the heroes


class TimingError(Exception):
    """Timing failed; ``problems`` holds one line per problem, naming the shot."""

    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        super().__init__("; ".join(problems))


@dataclass(frozen=True)
class Audio:
    """A 16-bit PCM WAV read once: its length and its mono samples."""

    rate: int
    samples: array[int]

    @property
    def seconds(self) -> float:
        return len(self.samples) / self.rate


def frames(seconds: float, fps: int) -> int:
    """Seconds -> frames, rounded up so audio is never cut (tolerant to float noise)."""
    return max(0, math.ceil(round(seconds * fps, 6)))


def read_wav(path: Path) -> Audio:
    """Read a 16-bit PCM WAV (first channel). Raises ValueError on anything else."""
    try:
        with wave.open(str(path), "rb") as w:
            if w.getsampwidth() != 2:
                raise ValueError("expected 16-bit PCM")
            channels, rate = w.getnchannels(), w.getframerate()
            samples = array("h", w.readframes(w.getnframes()))
    except (OSError, EOFError, wave.Error) as err:
        raise ValueError(f"not a readable WAV: {err}") from err
    if channels > 1:
        samples = samples[::channels]
    return Audio(rate=rate, samples=samples)


def mouth_from_audio(audio: Audio, length: int, fps: int) -> str:
    """One digit per frame for lip flaps, from the frame's loudness (RMS).

    The loud level is the 90th percentile of the frame RMS, so one shout does not shut the
    mouth for the rest of the line. Frames past the end of the audio stay closed.
    """
    step = audio.rate / fps
    rms = []
    for k in range(length):
        chunk = audio.samples[int(k * step) : int((k + 1) * step)]
        rms.append(math.sqrt(sum(x * x for x in chunk) / len(chunk)) if chunk else 0.0)
    loud = sorted(rms)[int(0.9 * (len(rms) - 1))] if rms else 0.0
    if loud <= 0:
        return "0" * length
    return "".join(
        "2" if r >= MOUTH_WIDE * loud else "1" if r >= MOUTH_OPEN * loud else "0" for r in rms
    )


def mouth_supplied(levels: str, source_fps: int, length: int, fps: int) -> str:
    """A project's levels resampled to ``fps`` and fitted to ``length`` frames."""
    out = []
    for k in range(length):
        index = int(k * source_fps / fps)
        out.append(levels[index] if index < len(levels) else "0")
    return "".join(out)


def style_tolerance(style: str, director: Path | None = None) -> float:
    """The plan's style's total-length tolerance, else the default.

    A style of the director (``knowledge/styles/<style>.yaml``) may carry a rule with
    primitive ``total_length`` and ``params.tolerance``; that share is used here too.
    """
    path = plan_mod.director_root(director) / "knowledge" / "styles" / f"{style}.yaml"
    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return TOLERANCE
    rules = doc.get("rules") if isinstance(doc, dict) else None
    for rule in (rules or {}).values():
        if isinstance(rule, dict) and rule.get("primitive") == "total_length":
            value = (rule.get("params") or {}).get("tolerance")
            if isinstance(value, int | float) and value >= 0:
                return float(value)
    return TOLERANCE


def pick_profile(plan: Plan, assets: Assets, name: str | None = None) -> tuple[str, dict[str, Any]]:
    """The named profile, else the first (by name) of the plan's aspect."""
    profiles: dict[str, dict[str, Any]] = assets.doc["profiles"]
    if name is not None:
        if name not in profiles:
            raise TimingError([f"plan: profile {name!r} not in the assets"])
        return name, profiles[name]
    aspect = plan.doc["format"]["aspect"]
    for key in sorted(profiles):
        if profiles[key]["aspect"] == aspect:
            return key, profiles[key]
    raise TimingError([f"plan: format.aspect: no profile of aspect {aspect} in the assets"])


def build(
    plan: Plan,
    assets: Assets,
    *,
    profile: str | None = None,
    tolerance: float | None = None,
    director: Path | None = None,
    sounds_required: bool = True,
) -> dict[str, Any]:
    """The resolved timeline (props JSON) for the engine. Raises TimingError.

    A shot whose ``sound`` names no sound of the assets is a problem by name (T24); with
    ``sounds_required`` false (``assembly music``, which needs only the length) the shot is
    kept without its sound.

    Run after ``assembly check`` passed: every line, hero and sound is known to exist.
    Paths stay relative to the assets YAML; the engine sees them through the staging dir.
    """
    profile_name, prof = pick_profile(plan, assets, profile)
    fps: int = prof["fps"]
    if tolerance is None:
        tolerance = style_tolerance(plan.doc["style"], director)
    voice = assets.by_id("voice")
    sounds = assets.by_id("sounds")
    audio_cache: dict[str, Audio] = {}
    problems: list[str] = []
    shots: list[dict[str, Any]] = []
    retimed: list[dict[str, Any]] = []
    cursor = 0
    for shot in plan.shots:
        where = f"shot {shot['id']!r}"
        planned = round(shot["length_s"] * fps)
        lines = []
        offset = 0
        for index, line_id in enumerate(shot.get("line_ids", [])):
            line = voice[line_id]
            if line_id not in audio_cache:
                try:
                    audio_cache[line_id] = read_wav(assets.resolve(line["audio"]))
                except ValueError as err:
                    problems.append(f"{where}: line {line_id!r}: {line['audio']}: {err}")
                    continue
            audio = audio_cache[line_id]
            if index:
                offset += frames(BREATH_S, fps)
            length = frames(audio.seconds, fps)
            if "mouth" in line:
                mouth = mouth_supplied(line["mouth"]["levels"], line["mouth"]["fps"], length, fps)
            else:
                mouth = mouth_from_audio(audio, length, fps)
            entry: dict[str, Any] = {
                "id": line_id,
                "who": line.get("who"),
                "text": line["text"],
                "audio": line["audio"],
                "pose": line_pose(line),
                "start": cursor + offset,
                "frames": length,
                "mouth": mouth,
            }
            if "words" in line:
                entry["words"] = line["words"]
            lines.append(entry)
            offset += length
        real = max(planned, offset + frames(TAIL_S, fps)) if lines else planned
        if real != planned:
            retimed.append(
                {
                    "shot_id": shot["id"],
                    "planned_s": shot["length_s"],
                    "real_s": round(real / fps, 3),
                }
            )
        item: dict[str, Any] = {
            "id": shot["id"],
            "beat_id": shot["beat_id"],
            "start": cursor,
            "frames": real,
            "planned_frames": planned,
            **{key: shot[key] for key in ("size", "angle", "move", "frame", "action")},
            "transition": shot.get("transition", "cut"),
            "lines": lines,
        }
        if "place" in shot:
            item["place"] = shot["place"]
        if "sound" in shot:
            problem = sound_problem(where, shot["sound"], sounds)
            if problem is None:
                sound = sounds[sound_id(shot["sound"])]
                item["sound"] = {"id": sound["id"], "audio": sound["audio"], "start": cursor}
            elif sounds_required:
                problems.append(problem)
        shots.append(item)
        cursor += real
    if problems:
        raise TimingError(problems)

    join(shots, fps)
    planned_total = plan.doc["length_s"]
    real_total = cursor / fps
    if abs(real_total - planned_total) > tolerance * planned_total:
        worst = max(retimed, key=lambda r: r["real_s"] - r["planned_s"], default=None)
        name = f"shot {worst['shot_id']!r}" if worst else "plan"
        raise TimingError(
            [
                f"{name}: the voice makes the reel {real_total:.2f} s against the plan's "
                f"{planned_total:g} s, beyond the {tolerance:.0%} tolerance"
            ]
        )
    return {
        "format": FORMAT,
        "plan_id": plan.id,
        "profile": profile_name,
        "aspect": prof["aspect"],
        "width": prof["width"],
        "height": prof["height"],
        "fps": fps,
        "frames": cursor,
        "seconds": round(real_total, 3),
        "tolerance": tolerance,
        "retimed": retimed,
        "shots": shots,
        "captions": captions(
            shots, prof.get("captions", CAPTIONS), fps, prof["width"], prof["height"]
        ),
        "captions_at": prof.get("captions_at", CAPTIONS_AT),
        "parallax": prof.get("parallax", PARALLAX),
        "audio": audio_track(shots),
    }


def join(shots: list[dict[str, Any]], fps: int) -> None:
    """Give each shot ``in`` and ``out``: the transition kind and the frames it takes on
    that side of the cut (0 for a cut). Mutates ``shots``."""
    for shot in shots:
        shot["in"] = {"kind": "cut", "frames": 0}
    for index, shot in enumerate(shots):
        kind = shot["transition"]
        after = shots[index + 1] if index + 1 < len(shots) else None
        half = round(TRANSITION_HALF_S.get(kind, 0) * fps)
        if after is None and kind != "fade":
            half = 0  # nothing follows: the reel ends on the shot's last frame
        half = min(half, shot["frames"] // 2, after["frames"] // 2 if after else half)
        shot["out"] = {"kind": kind, "frames": half}
        if after is not None:
            after["in"] = {"kind": kind, "frames": half}


def row_chars(width: int, height: int) -> int:
    """About how many characters fit one caption row, as the engine draws it (Caption.tsx:
    Noto Sans Bold at 0.065 of the short side, inside the safe sides)."""
    side = 0.083 if height > width else 0.1
    size = 0.065 * min(width, height)
    return max(8, int(width * (1 - 2 * side) / (size * CAPTION_EM)))


def _rows(words: list[str], chars: int) -> int:
    """The rows these words take when wrapped at word gaps into rows of ``chars``."""
    rows, used = 1, 0
    for word in words:
        need = len(word) if used == 0 else used + 1 + len(word)
        if used and need > chars:
            rows, used = rows + 1, len(word)
        else:
            used = need
    return rows


def pages(text: str, chars: int, rows: int = CAPTION_ROWS) -> list[str]:
    """A line's text cut at single spaces into pages of at most ``rows`` rows each; the
    pages joined by one space give the text back, character for character. A gap of more
    than one space is never a cut, so nothing of the text is lost."""
    gaps = [
        i
        for i, c in enumerate(text)
        if c == " " and text[i - 1 : i] not in ("", " ") and text[i + 1 : i + 2] not in ("", " ")
    ]
    out, begin = [], 0
    cut_at = None  # the last gap where the page still fit
    for gap in [*gaps, len(text)]:
        if _rows(text[begin:gap].split(), chars) <= rows or cut_at is None:
            cut_at = gap
            continue
        out.append(text[begin:cut_at])
        begin = cut_at + 1
        cut_at = gap
    out.append(text[begin:])
    return [p for p in out if p] or [text]


def captions(
    shots: list[dict[str, Any]], mode: str, fps: int, width: int = 1080, height: int = 1920
) -> list[dict[str, Any]]:
    """The captions the engine shows: each line's own text over the line's frames, with
    its words (frames from the caption's start) when shown word by word. A line too long
    for three rows is shown as pages one after another, same ``line_id``, each for its share
    of the line's frames (by characters, or from its first word's timing word by word);
    the pages joined by one space are the line's text."""
    if mode == "none":
        return []
    chars = row_chars(width, height)
    out = []
    for shot in shots:
        for line in shot["lines"]:
            texts = pages(line["text"], chars)
            words = None
            if mode == "words" and "words" in line:
                words = [
                    {"text": w["text"], "start": round(w["start_s"] * fps)} for w in line["words"]
                ]
            starts = _page_starts(texts, line["frames"], words)
            ends = [*starts[1:], line["frames"]]
            taken = 0
            for text, start, end in zip(texts, starts, ends, strict=True):
                item: dict[str, Any] = {
                    "line_id": line["id"],
                    "start": line["start"] + start,
                    "frames": end - start,
                    "text": text,
                }
                if words is not None:
                    count = len(text.split(" "))
                    item["words"] = [
                        {"text": w["text"], "start": max(0, w["start"] - start)}
                        for w in words[taken : taken + count]
                    ]
                    taken += count
                out.append(item)
    return out


def _page_starts(texts: list[str], frames: int, words: list[dict[str, Any]] | None) -> list[int]:
    """The frame (from the line's start) where each page begins: by the page's first word
    when there are word timings, else by each page's share of the characters."""
    if len(texts) == 1:
        return [0]
    if words is not None and sum(len(t.split(" ")) for t in texts) == len(words):
        starts: list[int] = []
        taken = 0
        for text in texts:
            starts.append(0 if not starts else min(frames - 1, words[taken]["start"]))
            taken += len(text.split(" "))
    else:
        total = sum(len(t) for t in texts)
        starts = []
        done = 0
        for text in texts:
            starts.append(round(frames * done / total))
            done += len(text)
    for i in range(1, len(starts)):  # every page at least one frame
        starts[i] = max(starts[i], starts[i - 1] + 1)
    return starts


def audio_track(shots: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What plays on the audio track and from which frame: lines and shot sounds."""
    out = []
    for shot in shots:
        if "sound" in shot:
            sound = shot["sound"]
            out.append(
                {
                    "kind": "sound",
                    "id": sound["id"],
                    "audio": sound["audio"],
                    "start": sound["start"],
                }
            )
        for line in shot["lines"]:
            out.append(
                {"kind": "voice", "id": line["id"], "audio": line["audio"], "start": line["start"]}
            )
    return out
