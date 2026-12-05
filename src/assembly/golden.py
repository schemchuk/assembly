"""Golden frames (ADR 009): chosen stills of the generic samples against stored PNGs.

``samples/`` holds a sample hero, scene, voice and two plans made for this repo (CC0-1.0).
Each plan goes the real way (load, check, timing, the render's timeline) and the engine
renders its frames; each is compared with ``tests/golden/<name>.png``. ``plan.json`` gives
the frames named in ``FRAMES`` (heroes, T07); ``camera.json`` has one shot per size, angle
and move (T08), and ``camera_frames`` names the middle of each size and angle shot and the
start, middle and end of each move shot.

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
    found = assets_mod.load(assets_path or SAMPLES / "assets.yaml")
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


def all_frames() -> dict[str, int]:
    """Every golden frame name (both plans)."""
    return {**FRAMES, **camera_frames(sample_timeline(plan_path=CAMERA)[0])}


def render_frames(
    out: Path,
    frames: dict[str, int] | None = None,
    assets_path: Path | None = None,
    plan_path: Path = PLAN,
) -> dict[str, Path]:
    timeline, found = sample_timeline(assets_path, plan_path)
    if frames is None:
        frames = FRAMES if plan_path == PLAN else camera_frames(timeline)
    with engine.staged(timeline, found) as staging:
        return engine.stills(staging, frames, out, STILLS_TIMEOUT_S)


def render_all(out: Path) -> dict[str, Path]:
    """Every golden frame of both plans, rendered to ``out``."""
    pngs = render_frames(out / "plan")
    pngs.update(render_frames(out / "camera", plan_path=CAMERA))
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m assembly.golden", description=__doc__)
    parser.add_argument("--update", action="store_true", help="rewrite tests/golden/")
    parser.add_argument("--voice", action="store_true", help="rewrite the sample voice WAVs")
    args = parser.parse_args(argv)
    if args.voice:
        for line in assets_mod.load(SAMPLES / "assets.yaml", check_files=False).items("voice"):
            write_voice(SAMPLES / line["audio"])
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
