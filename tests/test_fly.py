"""A flying hero (T22): a hero with no legs lists `fly`; standing it hovers, crossing the frame
it flies along a gentle arc, its wings on their own loop. A walk asked of it fails by name. The
renders run only when the engine is installed (`assembly setup`)."""

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml
from PIL import Image, ImageChops

from assembly import engine, golden
from assembly.assets import Assets, AssetsError, load, rig_problems
from assembly.capabilities import REMOTION_2D
from assembly.check import check
from assembly.plan import Plan

needs_engine = pytest.mark.skipif(
    engine.not_ready() is not None, reason="engine not installed (assembly setup)"
)
needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
FILES = (
    "heroes/rig-flyer.svg",
    *(f"scenes/layers/{n}.svg" for n in ("sky", "hills", "ground")),
)


@pytest.fixture
def doc() -> dict[str, Any]:
    out: dict[str, Any] = yaml.safe_load(golden.FLY_ASSETS.read_text(encoding="utf-8"))
    return out


def write(tmp_path: Path, doc: dict[str, Any]) -> Path:
    for rel in FILES:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_bytes((golden.SAMPLES / rel).read_bytes())
    path = tmp_path / "assets.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    return path


def test_the_sample_passes_the_check(doc: dict[str, Any]) -> None:
    plan = Plan(source=golden.FLY, doc=json.loads(golden.FLY.read_text(encoding="utf-8")))
    assets = Assets(source=golden.FLY_ASSETS, root=golden.SAMPLES, doc=doc)
    assert check(plan, assets, REMOTION_2D) == []
    assert list(rig_problems("hero flyer", doc["heroes"][0])) == []


def test_capabilities_list_flying() -> None:
    caps = REMOTION_2D.as_json()
    assert "fly" in caps["movements"] and "flying" in caps["rig_features"]


def test_a_walk_on_a_hero_without_legs_is_named(tmp_path: Path, doc: dict[str, Any]) -> None:
    hero = doc["heroes"][0]
    hero["moves"]["walk"] = {"cycle": 24, "phases": [{"wing-front": 10}, {"wing-front": -10}]}
    with pytest.raises(AssetsError) as err:
        load(write(tmp_path, doc))
    assert err.value.problems == [
        "hero 'flyer': move 'walk' needs a leg part; a hero without legs flies (move 'fly')"
    ]


def test_an_act_asking_a_walk_of_the_flyer_fails_by_name(
    tmp_path: Path, doc: dict[str, Any]
) -> None:
    doc["acts"][0]["move"] = "walk"
    with pytest.raises(AssetsError) as err:
        load(write(tmp_path, doc))
    assert err.value.problems == ["act #1: hero 'flyer' does not list movement 'walk'"]


def test_a_legged_hero_may_still_walk() -> None:
    found = load(golden.CROSS_ASSETS)
    assert "walk" in found.by_id("heroes")["walker"]["moves"]


def test_the_golden_frames_are_hover_and_flight() -> None:
    timeline, _ = golden.sample_timeline(plan_path=golden.FLY)
    assert golden.fly_frames(timeline) == {
        "fly-hover-a": 0,
        "fly-hover-b": 3,
        "fly-cross-start": 60,
        "fly-cross-mid": 89,
        "fly-cross-end": 119,
    }


@needs_node
def test_the_flight_is_an_arc_and_a_walk_is_not(tmp_path: Path) -> None:
    def along(plan: Path) -> tuple[list[float], list[float]]:
        line = golden.sample_timeline(plan_path=plan)[0]
        props = tmp_path / f"{plan.stem}.json"
        props.write_text(json.dumps(line), encoding="utf-8")
        script = engine.ENGINE_DIR / "scripts" / "heads.mjs"
        done = subprocess.run(
            ["node", "--no-warnings", str(script), str(props)],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        found = json.loads(done.stdout)
        shot = next(s for s in found.values() if "x" in s)
        assert shot["cut"] == []
        (who,) = shot["x"]
        return shot["x"][who], shot["feet"][who]

    x, feet = along(golden.FLY)
    height = 640
    # it goes left to right like a walker, ...
    assert x == sorted(x) and len(set(x)) == 5
    # ... starts and lands on the ground line, and is highest half way: 8 % of the frame
    assert feet[0] == pytest.approx(0.9 * height) and feet[4] == pytest.approx(0.9 * height)
    assert feet[2] == pytest.approx(0.82 * height, abs=0.005 * height)
    assert feet[1] < feet[0] and feet[3] < feet[4] and feet[2] < min(feet[1], feet[3])
    # a walker crossing the same way keeps its feet on the ground
    _, walked = along(golden.CROSS)
    assert walked == pytest.approx([0.9 * height] * 5)


@needs_engine
def test_the_wings_beat_hovering_and_flying(tmp_path: Path, doc: dict[str, Any]) -> None:
    pngs = golden.render_frames(tmp_path / "a", plan_path=golden.FLY)
    shots = {name: Image.open(png).convert("RGB") for name, png in pngs.items()}
    # hovering: half a wing beat later the frame differs
    assert ImageChops.difference(shots["fly-hover-a"], shots["fly-hover-b"]).getbbox()
    # flying: the same frame with the wing beat turned over differs only by the wings
    for phase in doc["heroes"][0]["moves"]["flap"]["phases"]:
        phase["wing-front"], phase["wing-back"] = -phase["wing-front"], -phase["wing-back"]
    frames = {"mid": golden.fly_frames(golden.sample_timeline(plan_path=golden.FLY)[0])}
    turned = golden.render_frames(
        tmp_path / "b",
        frames={"fly-cross-mid": frames["mid"]["fly-cross-mid"]},
        assets_path=write(tmp_path / "assets", doc),
        plan_path=golden.FLY,
    )
    again = Image.open(turned["fly-cross-mid"]).convert("RGB")
    assert ImageChops.difference(shots["fly-cross-mid"], again).getbbox()
