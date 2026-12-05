"""Heroes, camera, transitions and golden frames (T07-T09, ADR 009): the sample frames match
the stored PNGs, a moved arm does not, a frame renders the same twice. The renders run only when the
engine is installed (`assembly setup`)."""

import re
import shutil
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from assembly import engine, golden
from assembly.capabilities import DEFAULT

needs_engine = pytest.mark.skipif(
    engine.not_ready() is not None, reason="engine not installed (assembly setup)"
)


def test_frames_cover_idle_talking_and_each_pose() -> None:
    timeline, _ = golden.sample_timeline()
    lines = [line for shot in timeline["shots"] for line in shot["lines"]]
    for pose in DEFAULT.poses:
        assert pose in golden.FRAMES
        if pose == "idle":
            continue
        frame = golden.FRAMES[pose]
        line = next(x for x in lines if x["start"] <= frame < x["start"] + x["frames"])
        assert line["pose"] == pose
        assert line["mouth"][frame - line["start"]] != "0", f"{pose}: mouth shut"


def test_golden_files_exist_for_every_frame() -> None:
    assert sorted(p.stem for p in golden.GOLDEN.glob("*.png")) == sorted(golden.all_frames())


def test_camera_frames_cover_each_size_angle_and_move() -> None:
    frames = golden.camera_frames(golden.sample_timeline(plan_path=golden.CAMERA)[0])
    expected = {f"size-{v}" for v in DEFAULT.sizes} | {f"angle-{v}" for v in DEFAULT.angles}
    expected |= {f"move-{v}-{at}" for v in DEFAULT.moves for at in ("start", "mid", "end")}
    assert set(frames) == expected
    assert len(set(frames.values())) == len(frames)  # no two names share a frame


def test_transition_frames_cover_each_transition_mid_way_and_the_captions() -> None:
    timeline = golden.sample_timeline(plan_path=golden.TRANSITIONS)[0]
    frames = golden.transition_frames(timeline)
    expected = {f"transition-{v}" for v in DEFAULT.transitions} | {"caption-line", "caption-word"}
    assert set(frames) == expected
    for shot in timeline["shots"]:
        half = shot["out"]["frames"]
        cut = shot["start"] + shot["frames"]
        if shot["transition"] in ("whip", "dissolve"):  # the frame lies inside the overlap
            assert cut - half < frames[f"transition-{shot['transition']}"] < cut + half
        if shot["transition"] == "fade":
            assert cut - half < frames["transition-fade"] < cut


def picture(path: Path, box: tuple[int, int, int, int] | None, shade: int = 0) -> Path:
    image = Image.new("RGB", (100, 100), (200 + shade, 180, 160))
    if box:
        ImageDraw.Draw(image).rectangle(box, fill=(20, 60, 90))
    image.save(path)
    return path


def test_compare_passes_noise_and_fails_a_move(tmp_path: Path) -> None:
    base = picture(tmp_path / "base.png", (40, 20, 50, 80))
    assert golden.compare(base, base).matches
    shaded = picture(tmp_path / "shaded.png", (40, 20, 50, 80), shade=golden.PIXEL_TOLERANCE)
    assert golden.compare(shaded, base).matches  # anti-aliasing and colour noise
    moved = picture(tmp_path / "moved.png", (45, 20, 55, 80))
    diff = golden.compare(moved, base)
    assert not diff.matches and diff.pixels == 2 * 5 * 61


def test_compare_fails_another_size(tmp_path: Path) -> None:
    base = picture(tmp_path / "base.png", None)
    Image.new("RGB", (100, 50)).save(tmp_path / "small.png")
    assert not golden.compare(tmp_path / "small.png", base).matches


@pytest.fixture(scope="module")
def rendered(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    return golden.render_all(tmp_path_factory.mktemp("golden"))


@needs_engine
@pytest.mark.parametrize("name", sorted(golden.all_frames()))
def test_frame_matches_golden(rendered: dict[str, Path], name: str) -> None:
    diff = golden.compare(rendered[name], golden.GOLDEN / f"{name}.png")
    assert diff.matches, (
        f"{name}: {diff.share:.3%} of pixels differ, see {rendered[name]}; "
        "if the change is meant, run `uv run python -m assembly.golden --update`"
    )


@needs_engine
def test_moved_arm_fails(tmp_path: Path) -> None:
    samples = shutil.copytree(golden.SAMPLES, tmp_path / "samples")
    svg = samples / "heroes" / "hero.svg"
    text, count = re.subn(
        r'(<g id="arm-front">)(.*?)(</g>)',
        r'\1<g transform="translate(14 0)">\2</g>\3',
        svg.read_text(encoding="utf-8"),
        flags=re.S,
    )
    assert count == 1
    svg.write_text(text, encoding="utf-8")
    pngs = golden.render_frames(
        tmp_path / "out", {"idle": golden.FRAMES["idle"]}, samples / "assets.yaml"
    )
    assert not golden.compare(pngs["idle"], golden.GOLDEN / "idle.png").matches


@needs_engine
def test_same_frame_renders_identically(tmp_path: Path) -> None:
    from PIL import Image, ImageChops

    frames = golden.camera_frames(golden.sample_timeline(plan_path=golden.CAMERA)[0])
    picks = {"handheld": "move-handheld-mid", "whip": "move-whip_pan-mid"}
    twice = {f"{key}-{n}": frames[name] for key, name in picks.items() for n in (1, 2)}
    pngs = golden.render_frames(tmp_path, twice, plan_path=golden.CAMERA)
    for key in picks:
        with Image.open(pngs[f"{key}-1"]) as a, Image.open(pngs[f"{key}-2"]) as b:
            assert ImageChops.difference(a.convert("RGB"), b.convert("RGB")).getbbox() is None
