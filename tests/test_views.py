"""Views of a hero (T20): a hero that faces the viewer draws the side view when it crosses the
frame sideways and the back view when it walks away, so it never slides sideways facing the
viewer. The check names a missing view; the renders run only when the engine is installed."""

import copy
from pathlib import Path
from typing import Any

import pytest
import yaml

from assembly import engine, golden
from assembly.assets import AssetsError, load, view_of
from assembly.capabilities import REMOTION_2D

needs_engine = pytest.mark.skipif(
    engine.not_ready() is not None, reason="engine not installed (assembly setup)"
)
FILES = ("rig-human", "rig-human-side", "rig-human-back")


@pytest.fixture
def doc() -> dict[str, Any]:
    out: dict[str, Any] = yaml.safe_load(golden.VIEWS_ASSETS.read_text(encoding="utf-8"))
    return out


def write(tmp_path: Path, doc: dict[str, Any]) -> Path:
    for name in FILES:
        (tmp_path / f"heroes/{name}.svg").parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / f"heroes/{name}.svg").write_bytes(
            (golden.SAMPLES / f"heroes/{name}.svg").read_bytes()
        )
    for name in ("sky", "hills", "ground"):
        (tmp_path / f"scenes/layers/{name}.svg").parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / f"scenes/layers/{name}.svg").write_bytes(
            (golden.SAMPLES / f"scenes/layers/{name}.svg").read_bytes()
        )
    path = tmp_path / "assets.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    return path


def problems(tmp_path: Path, doc: dict[str, Any]) -> list[str]:
    with pytest.raises(AssetsError) as err:
        load(write(tmp_path, doc))
    return list(err.value.problems)


def test_the_direction_picks_the_view() -> None:
    assert view_of("left", "right") == view_of("right", "center") == "side"
    assert view_of("background", "foreground") == "front"
    assert view_of("foreground", "background") == "back"
    assert view_of("left", "background") == "side"  # across the frame wins


def test_the_sample_loads_and_capabilities_list_the_views(
    tmp_path: Path, doc: dict[str, Any]
) -> None:
    load(write(tmp_path, doc))
    assert REMOTION_2D.views == ("side", "back")
    assert REMOTION_2D.as_json()["views"] == ["side", "back"]


@pytest.mark.parametrize("view", ["side", "back"])
def test_a_missing_view_fails_by_name(tmp_path: Path, doc: dict[str, Any], view: str) -> None:
    del doc["heroes"][0]["views"][view]
    found = problems(tmp_path, doc)
    way = "left to right" if view == "side" else "foreground to background"
    assert any(
        f"hero 'walker' faces the viewer and has no {view!r} view, so crossing {way}" in line
        and "slide it sideways" in line
        for line in found
    )


def test_a_view_without_the_movement_fails_by_name(tmp_path: Path, doc: dict[str, Any]) -> None:
    del doc["heroes"][0]["views"]["side"]["moves"]["walk"]
    found = problems(tmp_path, doc)
    assert "act #1: the 'side' view of hero 'walker' does not list movement 'walk'" in found


def test_views_need_facing_front(tmp_path: Path, doc: dict[str, Any]) -> None:
    del doc["heroes"][0]["facing"]
    assert any("views need facing: front" in line for line in problems(tmp_path, doc))


def test_a_view_keeps_the_viewbox(tmp_path: Path, doc: dict[str, Any]) -> None:
    doc["heroes"][0]["views"]["back"]["rig"]["viewbox"] = [200, 400]
    assert any("view 'back': rig.viewbox must equal" in line for line in problems(tmp_path, doc))


def test_a_view_turns_only_its_own_parts(tmp_path: Path, doc: dict[str, Any]) -> None:
    doc["heroes"][0]["views"]["side"]["parts"] = ["body", "head"]
    found = problems(tmp_path, doc)
    assert any("view 'side': move 'walk' turns 'leg-front'" in line for line in found)


def test_a_hero_without_facing_is_drawn_as_before(tmp_path: Path, doc: dict[str, Any]) -> None:
    plain = copy.deepcopy(doc)
    del plain["heroes"][0]["views"], plain["heroes"][0]["facing"]
    load(write(tmp_path, plain))  # crossing in any direction: the T14 behaviour


def test_the_timeline_carries_the_views() -> None:
    timeline, _ = golden.sample_timeline(plan_path=golden.VIEWS)
    walker = timeline["heroes"]["walker"]
    assert walker["facing"] == "front" and set(walker["views"]) == {"side", "back"}
    assert [shot["acts"][0]["to"] for shot in timeline["shots"]] == [
        "right",
        "foreground",
        "background",
    ]


@needs_engine
def test_the_views_are_staged_with_the_hero(tmp_path: Path) -> None:
    timeline, found = golden.sample_timeline(plan_path=golden.VIEWS)
    files = engine.timeline_files(timeline, found)
    assert {"heroes/rig-human-side.svg", "heroes/rig-human-back.svg"} <= set(files)
