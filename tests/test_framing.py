"""Captions in the safe area and heads never cut by the frame edge (issue #11).

The framing comes from `engines/remotion/src/camera.ts`, run by Node over a timeline
(`scripts/heads.mjs`): which heroes a shot leaves out and whose head the frame edge cuts on
a frame the shot rests on. The pictures themselves are in the golden frames.
"""

import copy
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from assembly import engine, golden, timing
from assembly import plan as plan_mod
from assembly.assets import AssetsError, load

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")


def framing(line: dict[str, Any], tmp_path: Path) -> dict[str, Any]:
    props = tmp_path / "timeline.json"
    props.write_text(json.dumps(line, ensure_ascii=False), encoding="utf-8")
    script = engine.ENGINE_DIR / "scripts" / "heads.mjs"
    done = subprocess.run(
        ["node", "--no-warnings", str(script), str(props)],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    found: dict[str, Any] = json.loads(done.stdout)
    return found


@needs_node
@pytest.mark.parametrize("plan", sorted(golden.PLANS))
def test_no_sample_shot_cuts_a_head(plan: str, tmp_path: Path) -> None:
    line = golden.sample_timeline(plan_path=golden.PLANS[plan])[0]
    assert {sid: f["cut"] for sid, f in framing(line, tmp_path).items() if f["cut"]} == {}


def staged(size: str, move: str, frame: list[dict[str, str]]) -> dict[str, Any]:
    """The sample camera timeline cut down to one shot of the given framing."""
    line = copy.deepcopy(golden.sample_timeline(plan_path=golden.CAMERA)[0])
    shot = line["shots"][0]
    shot.update(id="x", size=size, angle="eye", move=move, frame=frame, lines=[])
    line["shots"] = [shot]
    return line


# Issue #11: a close shot on one hero with another behind and higher, whose head the frame
# edge cut (reel 002, s1 and s3).
BEHIND = [
    [{"who": "hero-a", "where": "foreground"}, {"who": "hero-b", "where": "background"}],
    [{"who": "hero-a", "where": "center"}, {"who": "hero-b", "where": "background"}],
]


@needs_node
@pytest.mark.parametrize("size", ["medium", "medium_close", "close"])
@pytest.mark.parametrize("move", ["static", "handheld", "push_in", "zoom", "pan"])
@pytest.mark.parametrize("frame", BEHIND, ids=["foreground", "center"])
def test_a_hero_whose_head_would_be_cut_is_left_out(
    size: str, move: str, frame: list[dict[str, str]], tmp_path: Path
) -> None:
    found = framing(staged(size, move, frame), tmp_path)["x"]
    assert found["cut"] == []  # the subject's head too, push-in and all
    if move == "static":
        assert found["hidden"] == ["hero-b"]  # behind and higher: the head is out of frame


@needs_node
def test_a_hero_whose_head_is_whole_stays(tmp_path: Path) -> None:
    frame = [{"who": "hero-a", "where": "left"}, {"who": "hero-b", "where": "right"}]
    found = framing(staged("wide", "static", frame), tmp_path)["x"]
    assert found == {"hidden": [], "cut": [], "covered": []}


@needs_node
def test_over_the_shoulder_keeps_the_hero_at_the_edge(tmp_path: Path) -> None:
    line = golden.sample_timeline(plan_path=golden.CAMERA)[0]
    assert framing(line, tmp_path)["angle-over-shoulder"]["hidden"] == []


def test_captions_sit_at_the_top_unless_the_profile_asks_for_the_bottom() -> None:
    line, found = golden.sample_timeline(plan_path=golden.TRANSITIONS)
    assert line["captions_at"] == timing.CAPTIONS_AT == "top"
    found.doc["profiles"]["golden"]["captions_at"] = "bottom"
    assert timing.build(plan_mod.load(golden.TRANSITIONS), found)["captions_at"] == "bottom"


def test_captions_at_takes_top_or_bottom_only(tmp_path: Path) -> None:
    text = (golden.SAMPLES / "assets.yaml").read_text(encoding="utf-8")
    path = tmp_path / "assets.yaml"
    path.write_text(text.replace("captions: words", "captions: words\n    captions_at: middle"))
    with pytest.raises(AssetsError) as exc:
        load(path, check_files=False)
    assert any("captions_at" in p for p in exc.value.problems)


# T25: captions never lie over a face.
@needs_node
@pytest.mark.parametrize("plan", sorted(golden.PLANS))
def test_no_sample_shot_puts_a_head_under_the_captions(plan: str, tmp_path: Path) -> None:
    line = golden.sample_timeline(plan_path=golden.PLANS[plan])[0]
    assert line["captions_at"] == "top"
    line["captions"] = line["captions"] or [{"line_id": "l", "start": 0, "frames": 1, "text": "a"}]
    found = framing(line, tmp_path)
    assert {sid: f["covered"] for sid, f in found.items() if f["covered"]} == {}


@needs_node
@pytest.mark.parametrize(
    "size", ["wide", "full", "medium", "medium_close", "close", "extreme_close", "insert"]
)
@pytest.mark.parametrize("move", ["static", "handheld", "push_in", "tilt"])
def test_every_size_keeps_the_head_under_no_caption(size: str, move: str, tmp_path: Path) -> None:
    line = staged(size, move, [{"who": "hero-a", "where": "center"}])
    line["captions"] = [{"line_id": "l", "start": 0, "frames": 1, "text": "a"}]
    found = framing(line, tmp_path)["x"]
    assert (found["covered"], found["cut"]) == ([], [])


def test_the_room_kept_for_captions_fits_the_rows_timing_allows() -> None:
    source = (engine.ENGINE_DIR / "src" / "captions.ts").read_text(encoding="utf-8")
    assert f"export const ROWS = {timing.CAPTION_ROWS};" in source
