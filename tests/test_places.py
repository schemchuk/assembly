"""A scene per shot (T21): a shot with a `place` (shotplan/v1.3) is drawn on the scene of that id;
a shot without one on the render's scene, as before. The pictures are the golden frames
`places-*`."""

import copy
import json
from pathlib import Path
from typing import Any

from assembly import assets, engine, golden, plan, timing
from assembly.capabilities import DEFAULT
from assembly.check import check
from assembly.render import dress


def places_doc() -> dict[str, Any]:
    doc: dict[str, Any] = json.loads(golden.PLACES.read_text(encoding="utf-8"))
    return doc


def problems_of(tmp_path: Path, doc: dict[str, Any]) -> list[str]:
    path = tmp_path / "places.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    return check(plan.load(path), assets.load(golden.PLACES_ASSETS), DEFAULT)


def test_each_shot_carries_the_scene_of_its_place() -> None:
    timeline, _ = golden.sample_timeline(plan_path=golden.PLACES)
    first, second = timeline["shots"]
    assert first["place"] == "meadow" and first["scene"]["id"] == "meadow"
    assert [layer["depth"] for layer in first["scene"]["layers"]] == [1, 0.6, 0]
    assert second["scene"] == {"id": "room", "image": "scenes/room.svg"}
    assert timeline["scene"]["id"] == "room"  # the render's own choice stays the default


def test_the_place_wins_over_the_render_scene() -> None:
    found_plan = plan.load(golden.PLACES)
    found = assets.load(golden.PLACES_ASSETS)
    meadow = found.by_id("scenes")["meadow"]
    timeline = dress(timing.build(found_plan, found), found, meadow)
    assert [shot["scene"]["id"] for shot in timeline["shots"]] == ["meadow", "room"]


def test_a_shot_without_a_place_keeps_the_render_scene(tmp_path: Path) -> None:
    doc = places_doc()
    del doc["shots"][1]["place"]
    path = tmp_path / "places.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    found = assets.load(golden.PLACES_ASSETS)
    timeline = dress(timing.build(plan.load(path), found), found, found.items("scenes")[0])
    first, second = timeline["shots"]
    assert first["scene"]["id"] == "meadow"
    assert "scene" not in second and "place" not in second


def test_a_plan_without_places_gives_the_engine_the_same_timeline() -> None:
    timeline, _ = golden.sample_timeline()
    assert all("scene" not in shot and "place" not in shot for shot in timeline["shots"])


def test_the_engine_gets_the_files_of_every_scene() -> None:
    timeline, found = golden.sample_timeline(plan_path=golden.PLACES)
    files = engine.timeline_files(timeline, found)
    for name in ("scenes/room.svg", "scenes/layers/sky.svg", "scenes/layers/hills.svg"):
        assert name in files


def test_a_place_with_no_scene_fails_by_name(tmp_path: Path) -> None:
    doc = copy.deepcopy(places_doc())
    doc["shots"][1]["place"] = "cellar"
    assert problems_of(tmp_path, doc) == ["shot 'p2': place: no scene 'cellar' in the assets"]


def test_the_sample_checks_ok(tmp_path: Path) -> None:
    assert problems_of(tmp_path, places_doc()) == []
