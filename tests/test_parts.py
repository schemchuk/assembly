"""Rig features (T17): a held part follows its parent while a movement swings it, and a part
with its own movement plays it standing and walking. The renders run only when the engine is
installed (`assembly setup`)."""

import copy
import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from PIL import Image, ImageChops

from assembly import engine, golden
from assembly.assets import Assets, rig_problems
from assembly.capabilities import REMOTION_2D
from assembly.check import check
from assembly.plan import Plan

needs_engine = pytest.mark.skipif(
    engine.not_ready() is not None, reason="engine not installed (assembly setup)"
)


@pytest.fixture
def doc() -> dict[str, Any]:
    out: dict[str, Any] = yaml.safe_load(golden.PARTS_ASSETS.read_text(encoding="utf-8"))
    return out


def problems(doc: dict[str, Any]) -> list[str]:
    return list(rig_problems("hero walker", doc["heroes"][0]))


def test_the_sample_passes_the_check(doc: dict[str, Any]) -> None:
    plan = Plan(source=golden.PARTS, doc=json.loads(golden.PARTS.read_text(encoding="utf-8")))
    assets = Assets(source=golden.PARTS_ASSETS, root=golden.SAMPLES, doc=doc)
    assert check(plan, assets, REMOTION_2D) == []
    assert problems(doc) == []


def test_capabilities_list_the_rig_features() -> None:
    assert REMOTION_2D.as_json()["rig_features"] == [
        "held_part",
        "own_animation",
        "quadruped",
        "flying",
    ]


def test_an_own_movement_the_hero_lacks_is_named(doc: dict[str, Any]) -> None:
    doc["heroes"][0]["rig"]["points"]["tail"]["own"] = "flap"
    assert problems(doc) == [
        "hero walker: rig.points.tail.own 'flap' is not a movement of the hero"
    ]


def test_an_own_movement_must_loop_and_turn_the_part(doc: dict[str, Any]) -> None:
    once = copy.deepcopy(doc)
    once["heroes"][0]["moves"]["wag"]["loop"] = False
    assert "rig.points.tail.own 'wag' must loop (loop: false)" in problems(once)[0]
    other = copy.deepcopy(doc)
    other["heroes"][0]["moves"]["wag"]["phases"] = [{"leg-front": 5}, {"leg-front": -5}]
    assert any("does not turn 'tail'" in line for line in problems(other))


def test_an_own_part_needs_a_pivot(doc: dict[str, Any]) -> None:
    del doc["heroes"][0]["rig"]["points"]["tail"]["pivot"]
    assert any("own needs rig.points.tail.pivot" in line for line in problems(doc))


def test_a_held_part_needs_a_part_for_a_parent(doc: dict[str, Any]) -> None:
    doc["heroes"][0]["rig"]["points"]["stick"]["parent"] = "wing"
    assert problems(doc) == [
        "hero walker: rig.points.stick.parent 'wing' is not a part of the hero"
    ]


def test_the_golden_frames_are_two_for_each_feature() -> None:
    timeline, _ = golden.sample_timeline(plan_path=golden.PARTS)
    assert sorted(golden.parts_frames(timeline)) == [
        "parts-held-a",
        "parts-held-b",
        "parts-own-a",
        "parts-own-b",
    ]


@needs_engine
def test_the_stick_follows_the_hand_and_the_tail_wags_standing(tmp_path: Path) -> None:
    pngs = golden.render_frames(tmp_path, plan_path=golden.PARTS)
    held = [Image.open(pngs[f"parts-held-{k}"]).convert("RGB") for k in "ab"]
    own = [Image.open(pngs[f"parts-own-{k}"]).convert("RGB") for k in "ab"]
    assert ImageChops.difference(*held).getbbox()
    assert ImageChops.difference(*own).getbbox()
    # Standing, only the tail (left of the body) moves: below the head the right side (the arm
    # and the stick) stays the same; the head has its own idle sway.
    width = own[0].width
    right = (width // 2 + 40, own[0].height // 2, width, own[0].height)
    assert ImageChops.difference(own[0].crop(right), own[1].crop(right)).getbbox() is None
