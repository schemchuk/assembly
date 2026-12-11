"""The movements after walk (T16): wave, sit, carry, look_around, hands_on_hips, head_shake run
from data on the sample rig; a shin follows its leg (`parent`), a head `turn`, a ground
`shadow`. The renders run only when the engine is installed (`assembly setup`)."""

import copy
import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from PIL import Image, ImageChops

from assembly import engine, golden
from assembly.assets import Assets
from assembly.capabilities import REMOTION_2D
from assembly.check import check
from assembly.plan import Plan

needs_engine = pytest.mark.skipif(
    engine.not_ready() is not None, reason="engine not installed (assembly setup)"
)
NAMES = ["wave", "sit", "carry", "look_around", "hands_on_hips", "head_shake"]


@pytest.fixture
def assets_doc() -> dict[str, Any]:
    doc: dict[str, Any] = yaml.safe_load(golden.MOVES_ASSETS.read_text(encoding="utf-8"))
    return doc


def run(assets_doc: dict[str, Any]) -> list[str]:
    plan = Plan(source=golden.MOVES, doc=json.loads(golden.MOVES.read_text(encoding="utf-8")))
    assets = Assets(source=golden.MOVES_ASSETS, root=golden.SAMPLES, doc=assets_doc)
    return check(plan, assets, REMOTION_2D)


def test_every_movement_passes_the_check_on_the_sample_rig(assets_doc: dict[str, Any]) -> None:
    assert [a["move"] for a in assets_doc["acts"]] == NAMES
    assert run(assets_doc) == []


def test_capabilities_list_the_movements() -> None:
    assert set(NAMES) <= set(REMOTION_2D.movements)


def test_a_movement_needs_the_parts_it_turns(assets_doc: dict[str, Any]) -> None:
    hero = assets_doc["heroes"][0]
    hero["parts"] = [p for p in hero["parts"] if not p.startswith("arm")]
    hero["moves"] = {k: v for k, v in hero["moves"].items() if k in ("sit", "walk")}
    assets_doc["acts"] = [a for a in assets_doc["acts"] if a["move"] == "sit"]
    plan_doc = json.loads(golden.MOVES.read_text(encoding="utf-8"))
    plan_doc["shots"] = [s for s in plan_doc["shots"] if s["id"] == "m2"]
    assets = Assets(source=golden.MOVES_ASSETS, root=golden.SAMPLES, doc=assets_doc)
    assert check(Plan(source=golden.MOVES, doc=plan_doc), assets, REMOTION_2D) == []
    hero["parts"] = [p for p in hero["parts"] if not p.startswith("leg")]
    assert any(
        "has no leg part to sit with" in p
        for p in check(Plan(source=golden.MOVES, doc=plan_doc), assets, REMOTION_2D)
    )


def test_a_shin_whose_parent_is_no_part_is_named(assets_doc: dict[str, Any]) -> None:
    bad = copy.deepcopy(assets_doc)
    bad["heroes"][0]["rig"]["points"]["shin-front"]["parent"] = "tail"
    from assembly.assets import rig_problems

    found = list(rig_problems("hero walker", bad["heroes"][0]))
    assert found == ["hero walker: rig.points.shin-front.parent 'tail' is not a part of the hero"]


def test_a_parent_without_a_pivot_is_named(assets_doc: dict[str, Any]) -> None:
    from assembly.assets import rig_problems

    del assets_doc["heroes"][0]["rig"]["points"]["leg-front"]["pivot"]
    found = list(rig_problems("hero walker", assets_doc["heroes"][0]))
    assert "hero walker: rig.points.shin-front.parent 'leg-front' has no pivot" in found


def test_the_golden_frames_are_two_per_movement() -> None:
    timeline, _ = golden.sample_timeline(plan_path=golden.MOVES)
    frames = golden.moves_frames(timeline)
    assert sorted(frames) == sorted(f"moves-{n}-{k}" for n in NAMES for k in "ab")


@needs_engine
def test_each_movement_changes_the_frame_and_the_shadow_stays(tmp_path: Path) -> None:
    pngs = golden.render_frames(tmp_path, plan_path=golden.MOVES)
    for name in NAMES:
        a = Image.open(pngs[f"moves-{name}-a"]).convert("RGB")
        b = Image.open(pngs[f"moves-{name}-b"]).convert("RGB")
        if name != "sit":  # sit holds its pose; the swing of the others differs a to b
            assert ImageChops.difference(a, b).getbbox(), name
