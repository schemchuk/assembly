"""Layered scenes and parallax (T15): the depth each layer gets, the profile's `parallax`, and
the camera's view of each layer (`engines/remotion/src/camera.ts`, run by Node). The pictures
themselves are the golden frames `layers-*`."""

import copy
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

from assembly import engine, golden
from assembly.assets import AssetsError, load
from assembly.render import scene_of

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")

STILL = {"id": "room", "image": "scenes/room.svg"}


def test_a_scene_without_layers_goes_to_the_engine_as_before() -> None:
    assert scene_of({**STILL, "source": "x", "licence": "CC0-1.0"}) == STILL
    assert scene_of({**STILL, "layers": []}) == STILL
    assert scene_of(None) is None


def test_layers_keep_their_depth() -> None:
    layers = [{"image": "a.svg", "depth": 1}, {"image": "b.svg", "depth": 0.25}]
    assert scene_of({**STILL, "layers": layers})["layers"] == layers  # type: ignore[index]


def test_layers_without_depth_step_equally_from_far_to_near() -> None:
    names = ["a.svg", "b.svg", "c.svg", "d.svg"]
    out = scene_of({**STILL, "layers": [{"image": n} for n in names]})
    assert [layer["depth"] for layer in out["layers"]] == [1, 2 / 3, 1 / 3, 0]  # type: ignore[index]
    one = scene_of({**STILL, "layers": [{"image": "a.svg"}]})
    assert one["layers"] == [{"image": "a.svg", "depth": 0}]  # type: ignore[index]


def test_the_timeline_carries_the_parallax_of_the_profile() -> None:
    timeline, _ = golden.sample_timeline(plan_path=golden.LAYERS)
    assert timeline["parallax"] == 0.5
    assert [layer["depth"] for layer in timeline["scene"]["layers"]] == [1, 0.6, 0]
    flat, _ = golden.sample_timeline()
    assert flat["parallax"] == 0.5 and "layers" not in flat["scene"]


def refused(tmp_path: Path, value: Any) -> list[str]:
    doc = yaml.safe_load(golden.LAYER_ASSETS.read_text(encoding="utf-8"))
    doc["profiles"]["golden"]["parallax"] = value
    shutil.copytree(golden.SAMPLES / "scenes", tmp_path / "scenes")
    shutil.copytree(golden.SAMPLES / "heroes", tmp_path / "heroes")
    path = tmp_path / "assets.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    try:
        load(path)
    except AssetsError as error:
        return list(error.problems)
    return []


def test_parallax_is_a_share_from_0_to_1(tmp_path: Path) -> None:
    assert refused(tmp_path / "a", 0) == []
    assert refused(tmp_path / "b", 1) == []
    for bad in (-0.1, 1.5, "big"):
        assert refused(tmp_path / f"c{bad}", bad), bad


# The view of a layer at depth 0 and 1 on the last frame of a shot, by `parallax`.
SCRIPT = """
import { camera } from "./src/camera.ts";
import { spots } from "./src/stage.ts";
const t = JSON.parse(process.argv[2]);
const rigs = Object.fromEntries(Object.entries(t.heroes).map(([id, h]) => [id, h.rig]));
const shot = t.shots.find((s) => s.id === process.argv[3]);
const placed = spots(shot.frame, rigs, t.width, t.height);
const at = (parallax) => camera(shot, placed, rigs, t.width, t.height, shot.frames - 1, parallax);
const out = {};
for (const p of [0, 0.5, 1]) {
  const c = at(p);
  out[p] = { near: c.layer(0), far: c.layer(1), heroes: c.heroes, scene: c.scene };
}
process.stdout.write(JSON.stringify(out));
"""


def views(shot: str, tmp_path: Path) -> dict[str, Any]:
    line = golden.sample_timeline(plan_path=golden.LAYERS)[0]
    script = engine.ENGINE_DIR / "layers-test.mjs"
    script.write_text(SCRIPT, encoding="utf-8")
    try:
        done = subprocess.run(
            ["node", "--no-warnings", str(script), json.dumps(line), shot],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            cwd=engine.ENGINE_DIR,
        )
    finally:
        script.unlink()
    found: dict[str, Any] = json.loads(done.stdout)
    return found


@needs_node
@pytest.mark.parametrize("shot", ["l1", "l2"])  # push_in, truck
def test_layers_part_by_depth_under_a_move(shot: str, tmp_path: Path) -> None:
    v = views(shot, tmp_path)
    for p in v.values():
        assert p["near"] == p["heroes"]  # the near layer moves with the heroes
    assert v["0"]["far"] == v["0"]["heroes"]  # parallax off: nothing parts
    far = v["0.5"]["far"]
    assert far == v["0.5"]["scene"]  # the default far layer is the flat scene's view
    assert far != v["0.5"]["heroes"]
    # more parallax, the far layer lags further behind the heroes
    lag = {
        k: abs(v[k]["far"]["x"] - v[k]["heroes"]["x"])
        + abs(v[k]["far"]["scale"] - v[k]["heroes"]["scale"])
        for k in v
    }
    assert lag["0"] == 0 < lag["0.5"] < lag["1"]


@needs_node
def test_a_move_that_does_not_part_the_scene_keeps_every_layer_with_the_heroes(
    tmp_path: Path,
) -> None:
    line = copy.deepcopy(golden.sample_timeline(plan_path=golden.LAYERS)[0])
    line["shots"][0]["move"] = "pan"
    script = engine.ENGINE_DIR / "layers-test.mjs"
    script.write_text(SCRIPT, encoding="utf-8")
    try:
        done = subprocess.run(
            ["node", "--no-warnings", str(script), json.dumps(line), "l1"],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            cwd=engine.ENGINE_DIR,
        )
    finally:
        script.unlink()
    for p in json.loads(done.stdout).values():
        assert p["far"] == p["heroes"]
