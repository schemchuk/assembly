"""The music bed and generated sounds at render time (G06; ADR 011, 013): offline, no key.

Run on the resolved timeline before staging. Three jobs:

- **Fallbacks.** A sound or bed whose file is missing (a generated one nobody made, or one
  deleted) is replaced by its ``fallback`` sound, else dropped; the render goes on and the
  record names each substitution and its reason (spec F9). Nothing is asked of the network.
- **The bed.** The first ``music`` entry becomes ``timeline["music"]``: its file, the frame
  it starts at and one linear gain per frame. The gain is a pure function of the timeline
  (ADR 013): the bed sits at ``gain_db``, drops a further ``duck_db`` while a voice line
  plays (reaching it as the line starts, leaving it over ``RELEASE_S`` after the line) and
  fades in and out over ``fade_s`` at the ends of its stretch. The engine only applies it.
- **Provenance.** Each generated file the render uses is read from its sidecar into the
  record's ``generated``; ``cost_credits`` is their sum.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from assembly import sidecar
from assembly.assets import Assets

GAIN_DB = -18.0  # ADR 013 defaults, overridable in the `music` entry
DUCK_DB = -10.0
FADE_S = 0.5
ATTACK_S = 0.15
RELEASE_S = 0.5
GAIN_DIGITS = 5  # gains are rounded so the props file is the same on every machine


@dataclass
class Mixed:
    """What the audio step found, for the render record."""

    generated: list[dict[str, Any]] = field(default_factory=list)
    fallbacks: list[dict[str, Any]] = field(default_factory=list)

    @property
    def credits(self) -> float:
        total: float = sum(item["credits"] for item in self.generated)
        return round(total, 6)


def voice_windows(timeline: dict[str, Any]) -> list[tuple[int, int]]:
    """Every voice line's first frame and the frame after its last."""
    return [
        (line["start"], line["start"] + line["frames"])
        for shot in timeline["shots"]
        for line in shot["lines"]
    ]


def duck_depth(frame: int, windows: list[tuple[int, int]], fps: int) -> float:
    """How far the bed is ducked at ``frame``: 0 clear, 1 fully. Linear ramps: down over
    ``ATTACK_S`` ending where the line starts, back up over ``RELEASE_S`` from where it ends."""
    attack, release = ATTACK_S * fps, RELEASE_S * fps
    depth = 0.0
    for start, end in windows:
        rise = (frame - (start - attack)) / attack
        fall = 1 - (frame - end) / release
        depth = max(depth, min(rise, fall, 1.0))
    return max(0.0, depth)


def envelope(
    *,
    fps: int,
    start: int,
    frames: int,
    windows: list[tuple[int, int]],
    gain_db: float = GAIN_DB,
    duck_db: float = DUCK_DB,
    fade_s: float = FADE_S,
) -> list[float]:
    """The bed's linear gain for each of its ``frames`` frames, which begin at timeline frame
    ``start``. The level moves linearly in dB between the open and the ducked level; the
    fades are linear in amplitude."""
    fade = fade_s * fps
    gains = []
    for index in range(frames):
        depth = duck_depth(start + index, windows, fps)
        level = 10 ** ((gain_db + duck_db * depth) / 20)
        if fade > 0:
            level *= min(1.0, index / fade, (frames - index) / fade)
        gains.append(round(level, GAIN_DIGITS))
    return gains


def _read_sidecar(assets: Assets, rel: str) -> dict[str, Any] | None:
    side = sidecar.path_for(assets.resolve(rel))
    if not side.is_file():
        return None
    found: dict[str, Any] = json.loads(side.read_text(encoding="utf-8"))
    return found


def _missing(assets: Assets, item: dict[str, Any]) -> str | None:
    """Why the entry's file cannot play, or None."""
    return None if assets.resolve(item["audio"]).is_file() else f"file {item['audio']!r} not found"


def playable(assets: Assets, sound_id: str) -> tuple[dict[str, Any] | None, str | None]:
    """The sound that plays in place of ``sound_id``: itself, else the first of its fallback
    chain whose file is there, else None. Also why the first choice was missing, if it was."""
    sounds = assets.by_id("sounds")
    reason = None
    seen: set[str] = set()
    current: str | None = sound_id
    while current is not None and current not in seen and current in sounds:
        seen.add(current)
        item = sounds[current]
        problem = _missing(assets, item)
        if problem is None:
            return item, reason
        reason = reason or problem
        current = item.get("fallback")
    return None, reason


def apply(timeline: dict[str, Any], assets: Assets) -> Mixed:
    """Resolve missing generated sounds, build the bed and collect provenance. Mutates
    ``timeline``: shot sounds and audio cues stay in step, ``music`` is added when a bed plays."""
    mixed = Mixed()
    fps = timeline["fps"]
    used: list[tuple[str, str, str]] = []  # (kind, id, audio path) of every file that plays
    substituted: dict[str, str | None] = {}

    for shot in timeline["shots"]:
        sound = shot.get("sound")
        if sound is None:
            continue
        wanted = sound["id"]
        if wanted not in substituted:
            item, reason = playable(assets, wanted)
            if reason is not None:
                mixed.fallbacks.append(
                    {
                        "kind": "sound",
                        "id": wanted,
                        "fallback": item["id"] if item else None,
                        "reason": reason,
                    }
                )
            substituted[wanted] = item["id"] if item else None
            if item:
                used.append(("sound", item["id"], item["audio"]))
        target = substituted[wanted]
        cues = [
            c for c in timeline["audio"] if c["kind"] == "sound" and c["start"] == sound["start"]
        ]
        if target is None:
            del shot["sound"]
            timeline["audio"] = [c for c in timeline["audio"] if c not in cues]
        elif target != wanted:
            audio = assets.by_id("sounds")[target]["audio"]
            shot["sound"] = {"id": target, "audio": audio, "start": sound["start"]}
            for cue in cues:
                cue.update({"id": target, "audio": audio})

    beds = assets.items("music")
    if beds:
        bed = beds[0]
        _bed(timeline, assets, bed, fps, mixed, used)

    seen: set[tuple[str, str]] = set()
    for kind, asset_id, rel in used:
        meta = _read_sidecar(assets, rel)
        if meta is None or (kind, asset_id) in seen:
            continue
        seen.add((kind, asset_id))
        mixed.generated.append(
            {
                "kind": kind,
                "id": asset_id,
                **{
                    key: meta[key]
                    for key in (
                        "source",
                        "model",
                        "prompt",
                        "plan",
                        "date",
                        "licence",
                        "credits",
                        "sha256",
                    )
                },
            }
        )
    return mixed


def _bed(
    timeline: dict[str, Any],
    assets: Assets,
    bed: dict[str, Any],
    fps: int,
    mixed: Mixed,
    used: list[tuple[str, str, str]],
) -> None:
    total = timeline["frames"]
    start = round(bed.get("start_s", 0) * fps)
    end = min(total, round(bed["end_s"] * fps)) if "end_s" in bed else total
    if end <= start:
        return  # the bed's stretch lies outside the video: nothing to play
    reason = _missing(assets, bed)
    if reason is not None:
        item, _ = playable(assets, bed["fallback"]) if "fallback" in bed else (None, None)
        mixed.fallbacks.append(
            {
                "kind": "music",
                "id": bed["id"],
                "fallback": item["id"] if item else None,
                "reason": reason,
            }
        )
        if item:
            used.append(("sound", item["id"], item["audio"]))
            timeline["audio"].append(
                {"kind": "sound", "id": item["id"], "audio": item["audio"], "start": start}
            )
        return
    used.append(("music", bed["id"], bed["audio"]))
    timeline["music"] = {
        "id": bed["id"],
        "audio": bed["audio"],
        "start": start,
        "frames": end - start,
        "gains": envelope(
            fps=fps,
            start=start,
            frames=end - start,
            windows=voice_windows(timeline),
            gain_db=bed.get("gain_db", GAIN_DB),
            duck_db=bed.get("duck_db", DUCK_DB),
            fade_s=bed.get("fade_s", FADE_S),
        ),
    }
