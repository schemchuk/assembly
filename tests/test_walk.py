"""The movement interpreter and `walk` (T13): `acts` in assets/v1.5, the check that names a
movement a hero cannot play, the timeline that carries it, and the golden frames of the walk.
The renders run only when the engine is installed (`assembly setup`)."""

import copy
import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from PIL import Image, ImageChops

from assembly import engine, golden
from assembly.assets import Assets, AssetsError, load
from assembly.capabilities import REMOTION_2D
from assembly.check import check
from assembly.cli import main
from assembly.plan import Plan

needs_engine = pytest.mark.skipif(
    engine.not_ready() is not None, reason="engine not installed (assembly setup)"
)


@pytest.fixture
def assets_doc() -> dict[str, Any]:
    doc: dict[str, Any] = yaml.safe_load(golden.RIG_ASSETS.read_text(encoding="utf-8"))
    return doc


@pytest.fixture
def plan_doc() -> dict[str, Any]:
    doc: dict[str, Any] = json.loads(golden.WALK.read_text(encoding="utf-8"))
    return doc


def run(plan_doc: dict[str, Any], assets_doc: dict[str, Any], caps: Any = REMOTION_2D) -> list[str]:
    return check(
        Plan(source=golden.WALK, doc=plan_doc),
        Assets(source=golden.RIG_ASSETS, root=golden.SAMPLES, doc=assets_doc),
        caps,
    )


def test_the_sample_walk_passes_the_check(
    plan_doc: dict[str, Any], assets_doc: dict[str, Any]
) -> None:
    assert run(plan_doc, assets_doc) == []


def test_capabilities_list_walk(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["capabilities", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["movements"] == [
        "walk",
        "wave",
        "sit",
        "carry",
        "look_around",
        "hands_on_hips",
        "head_shake",
        "fly",
    ]


def test_a_movement_the_adapter_cannot_draw_is_named(
    plan_doc: dict[str, Any], assets_doc: dict[str, Any]
) -> None:
    assets_doc["heroes"][0]["moves"]["moonwalk"] = copy.deepcopy(
        assets_doc["heroes"][0]["moves"]["walk"]
    )
    assets_doc["acts"][0]["move"] = "moonwalk"
    assert run(plan_doc, assets_doc) == [
        "act #1: movement 'moonwalk' is not rendered by remotion-2d"
    ]


def test_a_hero_without_legs_is_refused_by_name(
    plan_doc: dict[str, Any], assets_doc: dict[str, Any]
) -> None:
    hero = assets_doc["heroes"][0]
    hero["parts"] = [p for p in hero["parts"] if not p.startswith("leg")]
    assert run(plan_doc, assets_doc) == ["act #1: hero 'walker' has no leg part to walk with"]


def test_an_act_names_its_shot_and_the_hero_in_it(
    plan_doc: dict[str, Any], assets_doc: dict[str, Any]
) -> None:
    assets_doc["acts"][0]["shot"] = "w9"
    assert run(plan_doc, assets_doc) == ["act #1: shot 'w9' not in the plan"]
    assets_doc["acts"][0]["shot"] = "w1"
    plan_doc["shots"][0]["frame"][0]["where"] = "off_screen"
    assert run(plan_doc, assets_doc) == ["act #1: hero 'walker' is not drawn in shot 'w1'"]


def write(tmp_path: Path, doc: dict[str, Any]) -> Path:
    for rel in (
        "heroes/rig-human.svg",
        *(f"scenes/layers/{n}.svg" for n in ("sky", "hills", "ground")),
    ):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_bytes((golden.SAMPLES / rel).read_bytes())
    path = tmp_path / "assets.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    return path


def test_a_hero_that_does_not_list_the_movement_is_named(
    tmp_path: Path, assets_doc: dict[str, Any]
) -> None:
    assets_doc["acts"][0]["move"] = "wave"
    with pytest.raises(AssetsError) as err:
        load(write(tmp_path, assets_doc))
    assert err.value.problems == ["act #1: hero 'walker' does not list movement 'wave'"]


def test_an_act_of_an_unknown_hero_is_named(tmp_path: Path, assets_doc: dict[str, Any]) -> None:
    assets_doc["acts"][0]["hero"] = "ghost"
    with pytest.raises(AssetsError) as err:
        load(write(tmp_path, assets_doc))
    assert err.value.problems == ["act #1: hero 'ghost' not in the assets"]


def test_an_act_missing_its_shot_fails_the_schema(
    tmp_path: Path, assets_doc: dict[str, Any]
) -> None:
    del assets_doc["acts"][0]["shot"]
    with pytest.raises(AssetsError, match=r"act #1: .*'shot' is a required property"):
        load(write(tmp_path, assets_doc))


def test_the_timeline_carries_the_walk_in_absolute_frames(assets_doc: dict[str, Any]) -> None:
    timeline, _ = golden.sample_timeline(plan_path=golden.WALK)
    shot = timeline["shots"][0]
    assert shot["acts"] == [{"who": "walker", "move": "walk", "start": 0, "frames": shot["frames"]}]
    assert timeline["heroes"]["walker"]["moves"]["walk"]["cycle"] == 24
    # a shot without acts is the timeline of cycle 1 and 2, untouched
    plain, _ = golden.sample_timeline()
    assert all("acts" not in s for s in plain["shots"])
    assert all("moves" not in h for h in plain["heroes"].values())


def test_the_golden_walk_frames_are_four_phases_and_the_cycle_end() -> None:
    timeline, _ = golden.sample_timeline(plan_path=golden.WALK)
    assert golden.walk_frames(timeline) == {
        "walk-1": 0, "walk-2": 6, "walk-3": 12, "walk-4": 18, "walk-5": 24,
    }  # fmt: skip


@needs_engine
def test_the_fifth_phase_equals_the_first_and_the_steps_differ(tmp_path: Path) -> None:
    timeline, _ = golden.sample_timeline(plan_path=golden.WALK)
    pngs = golden.render_frames(tmp_path, plan_path=golden.WALK)
    assert set(pngs) == {f"walk-{n}" for n in range(1, 6)}
    shots = {name: Image.open(png).convert("RGB") for name, png in pngs.items()}
    assert ImageChops.difference(shots["walk-5"], shots["walk-1"]).getbbox() is None
    # phases 2 and 4 are the same passing stance on purpose; every other pair differs
    for a, b in [(1, 2), (1, 3), (1, 4), (2, 3), (3, 4)]:
        assert ImageChops.difference(shots[f"walk-{a}"], shots[f"walk-{b}"]).getbbox(), (a, b)
    assert timeline["fps"] == 30
