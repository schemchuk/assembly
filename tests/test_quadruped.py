"""A four-legged rig (T18): the four-beat walk from data, the check that names a leg the walk
leaves still, and the golden frames of the beats. The renders run only when the engine is
installed (`assembly setup`)."""

import copy
import json
from itertools import combinations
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
    out: dict[str, Any] = yaml.safe_load(golden.QUADRUPED_ASSETS.read_text(encoding="utf-8"))
    return out


def problems(doc: dict[str, Any]) -> list[str]:
    return list(rig_problems("hero colt", doc["heroes"][0]))


def test_the_sample_passes_the_check(doc: dict[str, Any]) -> None:
    plan = Plan(
        source=golden.QUADRUPED, doc=json.loads(golden.QUADRUPED.read_text(encoding="utf-8"))
    )
    assets = Assets(source=golden.QUADRUPED_ASSETS, root=golden.SAMPLES, doc=doc)
    assert check(plan, assets, REMOTION_2D) == []
    assert problems(doc) == []


def test_capabilities_list_the_quadruped() -> None:
    assert "quadruped" in REMOTION_2D.as_json()["rig_features"]


def test_the_four_beats_are_distinct_and_each_leg_steps_a_quarter_later(
    doc: dict[str, Any],
) -> None:
    hero = doc["heroes"][0]
    phases = hero["moves"]["walk"]["phases"]
    legs = [p for p in hero["parts"] if p.startswith("leg")]
    assert len(legs) == 4 and len(phases) == 4
    # every beat is a different stance, and so is every leg's own series of angles
    stances = [tuple(phase[leg] for leg in legs) for phase in phases]
    assert len(set(stances)) == 4
    series = [tuple(phase[leg] for phase in phases) for leg in legs]
    assert len(set(series)) == 4
    # one leg is the furthest forward in each beat: the footfalls come one after another
    assert sorted(max(range(4), key=lambda i: s[i]) for s in series) == [0, 1, 2, 3]


def test_a_leg_the_walk_leaves_still_is_named(doc: dict[str, Any]) -> None:
    for phase in doc["heroes"][0]["moves"]["walk"]["phases"]:
        del phase["leg-fore-far"]
    assert problems(doc) == [
        "hero colt: move 'walk' of a four-legged hero does not turn 'leg-fore-far'"
    ]


def test_a_two_legged_hero_is_not_held_to_it(doc: dict[str, Any]) -> None:
    biped = copy.deepcopy(doc)
    hero = biped["heroes"][0]
    hero["parts"] = [p for p in hero["parts"] if p not in ("leg-hind-far", "leg-fore-far")]
    for name in ("leg-hind-far", "leg-fore-far"):
        del hero["rig"]["points"][name]
        for phase in hero["moves"]["walk"]["phases"]:
            del phase[name]
    assert problems(biped) == []


def test_the_golden_frames_are_four_beats_and_the_cycle_end() -> None:
    timeline, _ = golden.sample_timeline(plan_path=golden.QUADRUPED)
    assert golden.quadruped_frames(timeline) == {
        "quad-1": 0, "quad-2": 8, "quad-3": 16, "quad-4": 24, "quad-5": 32,
    }  # fmt: skip


@needs_engine
def test_the_fifth_beat_equals_the_first_and_the_four_beats_differ(tmp_path: Path) -> None:
    pngs = golden.render_frames(tmp_path, plan_path=golden.QUADRUPED)
    assert set(pngs) == {f"quad-{n}" for n in range(1, 6)}
    shots = {name: Image.open(png).convert("RGB") for name, png in pngs.items()}
    assert ImageChops.difference(shots["quad-5"], shots["quad-1"]).getbbox() is None
    for a, b in combinations(range(1, 5), 2):
        assert ImageChops.difference(shots[f"quad-{a}"], shots[f"quad-{b}"]).getbbox(), (a, b)
