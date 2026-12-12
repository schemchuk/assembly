"""Golden frames (ADR 009): chosen stills of the generic samples against stored PNGs.

``samples/`` holds a sample hero, scene, voice, sound and four plans made for this repo
(CC0-1.0).
Each plan goes the real way (load, check, timing, the render's timeline) and the engine
renders its frames; each is compared with ``tests/golden/<name>.png``. ``plan.json`` gives
the frames named in ``FRAMES`` (heroes, T07); ``camera.json`` has one shot per size, angle
and move (T08), and ``camera_frames`` names the middle of each size and angle shot and the
start, middle and end of each move shot; ``walk.json`` has a rig walking in place (T13): the
four phases of ``walk`` and the fifth frame, which equals the first; ``transitions.json``
has one shot per transition (T09), and ``transition_frames`` names each join mid-way and the
captions, line and word; ``layers.json`` has a layered scene under ``push_in`` and ``truck``
(T15); ``cross.json`` has a rig crossing the frame left to right and back (T14);
``places.json`` has two shots, each on the scene of its ``place`` (T21); ``fly.json`` has a
legless hero hovering, then flying across along an arc (T22).

A frame matches when at most ``MAX_SHARE`` of its pixels differ by more than
``PIXEL_TOLERANCE`` in any channel: anti-aliasing passes, a moved arm does not.

    uv run python -m assembly.golden            # compare, print each frame's difference
    uv run python -m assembly.golden --update   # rewrite tests/golden/ (commit the PNGs)
    uv run python -m assembly.golden --voice    # rewrite the sample voice WAVs
"""

from __future__ import annotations

import argparse
import math
import shutil
import sys
import tempfile
import wave
from array import array
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from assembly import assets as assets_mod
from assembly import engine, timing
from assembly import plan as plan_mod
from assembly.capabilities import DEFAULT
from assembly.check import check
from assembly.render import dress

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "samples"
GOLDEN = ROOT / "tests" / "golden"
PLAN = SAMPLES / "plan.json"
CAMERA = SAMPLES / "camera.json"
TRANSITIONS = SAMPLES / "transitions.json"
WALK = SAMPLES / "walk.json"
LAYERS = SAMPLES / "layers.json"
CROSS = SAMPLES / "cross.json"
MOVES = SAMPLES / "moves.json"  # wave, sit, carry, look_around, hands_on_hips, head_shake (T16)
PARTS = SAMPLES / "parts.json"  # a held stick and a wagging tail (T17)
QUADRUPED = SAMPLES / "quadruped.json"  # a four-legged hero's four-beat walk (T18)
VIEWS = SAMPLES / "views.json"  # a hero with a side and a back view crossing three ways (T20)
PLACES = SAMPLES / "places.json"  # two shots, each on the scene of its place (T21)
FLY = SAMPLES / "fly.json"  # a legless hero hovers, then flies across (T22)
LAYER_ASSETS = SAMPLES / "assets-layers.yaml"  # the assets of the layered plan (T15)
RIG_ASSETS = SAMPLES / "assets-rig.yaml"  # the assets of the plans that move a rig (T13)
CROSS_ASSETS = SAMPLES / "assets-cross.yaml"  # the assets of the crossing plan (T14)
MOVES_ASSETS = SAMPLES / "assets-moves.yaml"  # the assets of the movements plan (T16)
PARTS_ASSETS = SAMPLES / "assets-parts.yaml"  # the assets of the parts plan (T17)
QUADRUPED_ASSETS = SAMPLES / "assets-quadruped.yaml"  # the assets of the quadruped plan (T18)
VIEWS_ASSETS = SAMPLES / "assets-views.yaml"  # the assets of the views plan (T20)
PLACES_ASSETS = SAMPLES / "assets-places.yaml"  # the assets of the places plan (T21)
FLY_ASSETS = SAMPLES / "assets-fly.yaml"  # the assets of the flying plan (T22)
# Frame name -> frame number of the sample plan (30 fps, six shots of 45 frames).
FRAMES = {
    "idle": 20,  # s1: both heroes stand, eyes open
    "blink": 1,  # s1: hero-a blinks, hero-b (offset 48) does not
    "talking": 54,  # s2: hero-a talks, mouth open
    "point": 95,  # s3: hero-b points
    "shrug": 140,  # s4: hero-a shrugs
    "laugh": 185,  # s5: hero-b laughs
    "depth": 245,  # s6: hero-a in the foreground, hero-b in the background
}
PIXEL_TOLERANCE = 40  # of 255, per channel
MAX_SHARE = 0.001  # of the frame's pixels
STILLS_TIMEOUT_S = 600.0
VOICE_RATE = 8000


@dataclass(frozen=True)
class Diff:
    pixels: int  # pixels beyond the tolerance
    total: int
    size_ok: bool

    @property
    def share(self) -> float:
        return self.pixels / self.total if self.total else 1.0

    @property
    def matches(self) -> bool:
        return self.size_ok and self.share <= MAX_SHARE


def compare(actual: Path, expected: Path) -> Diff:
    from PIL import Image, ImageChops  # dev dependency: only golden tests compare pixels

    with Image.open(actual) as a, Image.open(expected) as b:
        if a.size != b.size:
            return Diff(pixels=0, total=0, size_ok=False)
        diff = ImageChops.difference(a.convert("RGB"), b.convert("RGB"))
        worst = ImageChops.lighter(ImageChops.lighter(*diff.split()[:2]), diff.split()[2])
        histogram = worst.histogram()
        return Diff(
            pixels=sum(histogram[PIXEL_TOLERANCE + 1 :]),
            total=a.size[0] * a.size[1],
            size_ok=True,
        )


def sample_timeline(
    assets_path: Path | None = None, plan_path: Path = PLAN
) -> tuple[dict[str, Any], assets_mod.Assets]:
    """The engine's timeline for a sample plan, the way `assembly render` builds it."""
    found_plan = plan_mod.load(plan_path)
    default = (
        RIG_ASSETS
        if plan_path == WALK
        else MOVES_ASSETS
        if plan_path == MOVES
        else CROSS_ASSETS
        if plan_path == CROSS
        else VIEWS_ASSETS
        if plan_path == VIEWS
        else QUADRUPED_ASSETS
        if plan_path == QUADRUPED
        else PARTS_ASSETS
        if plan_path == PARTS
        else LAYER_ASSETS
        if plan_path == LAYERS
        else PLACES_ASSETS
        if plan_path == PLACES
        else FLY_ASSETS
        if plan_path == FLY
        else SAMPLES / "assets.yaml"
    )
    found = assets_mod.load(assets_path or default)
    problems = check(found_plan, found, DEFAULT)
    if problems:
        raise ValueError("; ".join(problems))
    line = timing.build(found_plan, found)
    scenes = found.items("scenes")
    return dress(line, found, scenes[0] if scenes else None), found


def camera_frames(timeline: dict[str, Any]) -> dict[str, int]:
    """Frame names of the camera plan: ``size-<size>``, ``angle-<angle>`` (middle frames) and
    ``move-<move>-start|mid|end``."""
    out: dict[str, int] = {}
    for shot in timeline["shots"]:
        kind = shot["id"].split("-", 1)[0]
        start, frames = shot["start"], shot["frames"]
        if kind in ("size", "angle"):
            out[f"{kind}-{shot[kind]}"] = start + frames // 2
        elif kind == "move":
            out[f"move-{shot['move']}-start"] = start
            out[f"move-{shot['move']}-mid"] = start + frames // 2
            out[f"move-{shot['move']}-end"] = start + frames - 1
    return out


def transition_frames(timeline: dict[str, Any]) -> dict[str, int]:
    """Frame names of the transitions plan: ``transition-<kind>`` mid-way through each join
    (a cut: the first frame after it; a fade: half way down to black; ``end``: the last
    frame), ``caption-line`` and ``caption-word`` (the second word lit)."""
    out: dict[str, int] = {}
    shots = timeline["shots"]
    for shot, after in zip(shots, [*shots[1:], None], strict=True):
        kind, half = shot["out"]["kind"], shot["out"]["frames"]
        cut = shot["start"] + shot["frames"]
        if after is None:
            out[f"transition-{kind}"] = cut - 1
        elif kind == "fade":
            out[f"transition-{kind}"] = cut - half // 2
        else:
            out[f"transition-{kind}"] = cut
    for caption in timeline["captions"]:
        if "words" in caption:
            out["caption-word"] = caption["start"] + caption["words"][1]["start"] + 2
        else:
            out.setdefault("caption-line", caption["start"] + caption["frames"] // 2)
    return out


def walk_frames(timeline: dict[str, Any]) -> dict[str, int]:
    """Frame names of the walk plan: ``walk-1``..``walk-<n>`` at each phase of the movement,
    and ``walk-<n+1>``, the cycle's end, which must equal ``walk-1`` (a closed loop)."""
    act = next(a for shot in timeline["shots"] for a in shot.get("acts", []))
    move = timeline["heroes"][act["who"]]["moves"][act["move"]]
    count = len(move["phases"])
    return {f"walk-{k + 1}": act["start"] + k * move["cycle"] // count for k in range(count + 1)}


def moves_frames(timeline: dict[str, Any]) -> dict[str, int]:
    """Frame names of the movements plan: ``moves-<move>-a|b`` of each act, a quarter and half
    way through its cycle (the two ends of a swing; for a loop of two phases the first and last)."""
    out: dict[str, int] = {}
    for shot in timeline["shots"]:
        for act in shot.get("acts", []):
            cycle = timeline["heroes"][act["who"]]["moves"][act["move"]]["cycle"]
            out[f"moves-{act['move']}-a"] = act["start"] + cycle // 4
            out[f"moves-{act['move']}-b"] = act["start"] + cycle // 2
    return out


def layers_frames(timeline: dict[str, Any]) -> dict[str, int]:
    """Frame names of the layers plan: ``layers-<move>-mid|end`` of each shot (the layers
    part as the camera moves, so the first frame is the same as a flat scene's)."""
    out: dict[str, int] = {}
    for shot in timeline["shots"]:
        out[f"layers-{shot['move']}-mid"] = shot["start"] + shot["frames"] // 2
        out[f"layers-{shot['move']}-end"] = shot["start"] + shot["frames"] - 1
    return out


def cross_frames(timeline: dict[str, Any]) -> dict[str, int]:
    """Frame names of the crossing plan: ``cross-<shot>-start|mid|end`` (the first frame, half
    way, the last: the hero stands at ``from``, half way across, and at ``to``)."""
    out: dict[str, int] = {}
    for shot in timeline["shots"]:
        out[f"cross-{shot['id']}-start"] = shot["start"]
        out[f"cross-{shot['id']}-mid"] = shot["start"] + (shot["frames"] - 1) // 2
        out[f"cross-{shot['id']}-end"] = shot["start"] + shot["frames"] - 1
    return out


def views_frames(timeline: dict[str, Any]) -> dict[str, int]:
    """Frame names of the views plan: ``views-<shot>-mid|end`` (half way across, and arrived)."""
    out: dict[str, int] = {}
    for shot in timeline["shots"]:
        out[f"views-{shot['id']}-mid"] = shot["start"] + (shot["frames"] - 1) // 2
        out[f"views-{shot['id']}-end"] = shot["start"] + shot["frames"] - 1
    return out


def parts_frames(timeline: dict[str, Any]) -> dict[str, int]:
    """Frame names of the parts plan: ``parts-held-a|b`` (the walk's two arm swings: the stick
    stays in the hand) and ``parts-own-a|b`` (the standing hero's tail at both ends of its wag)."""
    held, own = timeline["shots"]
    walk = timeline["heroes"]["walker"]["moves"]
    wag = walk["wag"]["cycle"]
    return {
        "parts-held-a": held["start"],
        "parts-held-b": held["start"] + walk["walk"]["cycle"] // 2,
        "parts-own-a": own["start"],
        "parts-own-b": own["start"] + wag // 2,
    }


def quadruped_frames(timeline: dict[str, Any]) -> dict[str, int]:
    """Frame names of the quadruped plan: ``quad-1``..``quad-<n>`` at each beat of the walk, and
    ``quad-<n+1>``, the cycle's end, which must equal ``quad-1`` (a closed loop)."""
    act = next(a for shot in timeline["shots"] for a in shot.get("acts", []))
    move = timeline["heroes"][act["who"]]["moves"][act["move"]]
    count = len(move["phases"])
    return {f"quad-{k + 1}": act["start"] + k * move["cycle"] // count for k in range(count + 1)}


def places_frames(timeline: dict[str, Any]) -> dict[str, int]:
    """Frame names of the places plan: ``places-<shot>`` half way through each shot."""
    return {
        f"places-{shot['id']}": shot["start"] + shot["frames"] // 2 for shot in timeline["shots"]
    }


def fly_frames(timeline: dict[str, Any]) -> dict[str, int]:
    """Frame names of the flying plan: ``fly-hover-a|b`` (the hovering hero half a wing beat
    apart) and ``fly-cross-start|mid|end`` (at ``from``, at the top of the arc, at ``to``)."""
    hover, cross = timeline["shots"]
    flap = timeline["heroes"]["flyer"]["moves"]["flap"]["cycle"]
    return {
        "fly-hover-a": hover["start"],
        "fly-hover-b": hover["start"] + flap // 2,
        "fly-cross-start": cross["start"],
        "fly-cross-mid": cross["start"] + (cross["frames"] - 1) // 2,
        "fly-cross-end": cross["start"] + cross["frames"] - 1,
    }


PLANS = {
    "plan": PLAN,
    "camera": CAMERA,
    "transitions": TRANSITIONS,
    "walk": WALK,
    "moves": MOVES,
    "layers": LAYERS,
    "cross": CROSS,
    "views": VIEWS,
    "parts": PARTS,
    "quadruped": QUADRUPED,
    "places": PLACES,
    "fly": FLY,
}


def frames_of(plan_path: Path, timeline: dict[str, Any]) -> dict[str, int]:
    if plan_path == CAMERA:
        return camera_frames(timeline)
    if plan_path == TRANSITIONS:
        return transition_frames(timeline)
    if plan_path == WALK:
        return walk_frames(timeline)
    if plan_path == MOVES:
        return moves_frames(timeline)
    if plan_path == LAYERS:
        return layers_frames(timeline)
    if plan_path == CROSS:
        return cross_frames(timeline)
    if plan_path == VIEWS:
        return views_frames(timeline)
    if plan_path == PARTS:
        return parts_frames(timeline)
    if plan_path == QUADRUPED:
        return quadruped_frames(timeline)
    if plan_path == PLACES:
        return places_frames(timeline)
    if plan_path == FLY:
        return fly_frames(timeline)
    return FRAMES


def all_frames() -> dict[str, int]:
    """Every golden frame name (all five plans)."""
    out: dict[str, int] = {}
    for path in PLANS.values():
        out.update(frames_of(path, sample_timeline(plan_path=path)[0]))
    return out


def render_frames(
    out: Path,
    frames: dict[str, int] | None = None,
    assets_path: Path | None = None,
    plan_path: Path = PLAN,
) -> dict[str, Path]:
    timeline, found = sample_timeline(assets_path, plan_path)
    if frames is None:
        frames = frames_of(plan_path, timeline)
    with engine.staged(timeline, found) as staging:
        return engine.stills(staging, frames, out, STILLS_TIMEOUT_S)


def render_all(out: Path) -> dict[str, Path]:
    """Every golden frame of the five plans, rendered to ``out``."""
    pngs: dict[str, Path] = {}
    for name, path in PLANS.items():
        pngs.update(render_frames(out / name, plan_path=path))
    return pngs


def write_voice(path: Path, seconds: float = 1.0) -> None:
    """A synthetic line: a 220 Hz tone in three syllables a second (mouth flaps)."""
    count = round(seconds * VOICE_RATE)
    samples = array("h")
    for i in range(count):
        t = i / VOICE_RATE
        level = 0.15 + 0.85 * abs(math.sin(3 * math.pi * t))
        samples.append(round(0.6 * 32767 * level * math.sin(2 * math.pi * 220 * t)))
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(VOICE_RATE)
        w.writeframes(samples.tobytes())


def write_sound(path: Path, seconds: float = 0.6) -> None:
    """A synthetic knock: two short 140 Hz bursts that die away."""
    count = round(seconds * VOICE_RATE)
    samples = array("h")
    for i in range(count):
        t = i / VOICE_RATE
        hit = t if t < 0.25 else t - 0.25
        level = math.exp(-hit * 30)
        samples.append(round(0.7 * 32767 * level * math.sin(2 * math.pi * 140 * t)))
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(VOICE_RATE)
        w.writeframes(samples.tobytes())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m assembly.golden", description=__doc__)
    parser.add_argument("--update", action="store_true", help="rewrite tests/golden/")
    parser.add_argument(
        "--voice", action="store_true", help="rewrite the sample voice and sound WAVs"
    )
    args = parser.parse_args(argv)
    if args.voice:
        found = assets_mod.load(SAMPLES / "assets.yaml", check_files=False)
        for line in found.items("voice"):
            write_voice(SAMPLES / line["audio"])
        for sound in found.items("sounds"):
            write_sound(SAMPLES / sound["audio"])
        return 0
    with tempfile.TemporaryDirectory(prefix="assembly-golden-") as tmp:
        pngs = render_all(Path(tmp))
        if args.update:
            GOLDEN.mkdir(parents=True, exist_ok=True)
            for old in GOLDEN.glob("*.png"):
                old.unlink()
            for name, png in pngs.items():
                shutil.copyfile(png, GOLDEN / f"{name}.png")
            print(f"wrote {len(pngs)} frames to {GOLDEN}")
            return 0
        failed = 0
        for name, png in pngs.items():
            diff = compare(png, GOLDEN / f"{name}.png")
            failed += not diff.matches
            print(f"{name}: {diff.share:.4%} differ {'ok' if diff.matches else 'FAIL'}")
        return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
