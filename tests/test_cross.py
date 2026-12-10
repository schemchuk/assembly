"""A hero crosses the frame (T14): `from` and `to` in an assets `acts` entry, the eased position
while the movement plays, the framing that keeps the whole head, the record that notes the
entry, and the golden frames `cross-*`. The renders run only when the engine is installed."""

import copy
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml
from PIL import Image

from assembly import engine, golden, record
from assembly.assets import Assets, AssetsError, load
from assembly.capabilities import REMOTION_2D
from assembly.check import check
from assembly.plan import Plan

SKIN = (242, 198, 158)
needs_engine = pytest.mark.skipif(
    engine.not_ready() is not None, reason="engine not installed (assembly setup)"
)
needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")


def framing(line: dict[str, Any], tmp_path: Path) -> dict[str, Any]:
    """`scripts/heads.mjs` over a timeline: per shot the hidden heroes, the cut heads and the
    x of a crossing hero along its act."""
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


@pytest.fixture
def assets_doc() -> dict[str, Any]:
    doc: dict[str, Any] = yaml.safe_load(golden.CROSS_ASSETS.read_text(encoding="utf-8"))
    return doc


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


def test_the_sample_crossing_passes_the_check(assets_doc: dict[str, Any]) -> None:
    plan = Plan(source=golden.CROSS, doc=json.loads(golden.CROSS.read_text(encoding="utf-8")))
    found = Assets(source=golden.CROSS_ASSETS, root=golden.SAMPLES, doc=assets_doc)
    assert check(plan, found, REMOTION_2D) == []


@pytest.mark.parametrize("missing", ["from", "to"])
def test_a_missing_where_word_fails_by_name(
    tmp_path: Path, assets_doc: dict[str, Any], missing: str
) -> None:
    del assets_doc["acts"][0][missing]
    present = "to" if missing == "from" else "from"
    with pytest.raises(AssetsError) as err:
        load(write(tmp_path, assets_doc))
    assert err.value.problems == [f"act #1: {missing!r} is a dependency of {present!r}"]


def test_a_word_that_is_not_a_where_word_fails_by_name(
    tmp_path: Path, assets_doc: dict[str, Any]
) -> None:
    assets_doc["acts"][0]["to"] = "off_screen"
    with pytest.raises(AssetsError, match=r"act #1: to: 'off_screen' is not one of"):
        load(write(tmp_path, assets_doc))


def test_the_timeline_carries_the_crossing_in_absolute_frames() -> None:
    timeline, _ = golden.sample_timeline(plan_path=golden.CROSS)
    first, second = (shot["acts"][0] for shot in timeline["shots"])
    assert (first["from"], first["to"], first["start"]) == ("left", "right", 0)
    assert (second["from"], second["to"], second["start"]) == ("right", "left", 60)
    # a walk in place stays free of the words
    walk, _ = golden.sample_timeline(plan_path=golden.WALK)
    assert "from" not in walk["shots"][0]["acts"][0]


def test_the_record_notes_the_entry(assets_doc: dict[str, Any], tmp_path: Path) -> None:
    found = load(write(tmp_path, assets_doc))
    assert record.act_entries(found) == [
        {"hero": "walker", "move": "walk", "shot": "c1", "from": "left", "to": "right"},
        {"hero": "walker", "move": "walk", "shot": "c2", "from": "right", "to": "left"},
    ]
    assert record.CONTRACT == "render/v1.2"


@needs_node
def test_the_position_is_eased_and_the_head_stays_whole(tmp_path: Path) -> None:
    line = golden.sample_timeline(plan_path=golden.CROSS)[0]
    found = framing(line, tmp_path)
    right, left = found["c1"]["x"]["walker"], found["c2"]["x"]["walker"]
    width = line["width"]
    # left to right: strictly on, ends on the slots, half way at the middle ...
    assert right == sorted(right) and len(set(right)) == 5
    assert right[0] == pytest.approx(0.27 * width) and right[4] == pytest.approx(0.73 * width)
    assert right[2] == pytest.approx(0.5 * width, abs=0.01 * width)
    # ... slow in and slow out: the first quarter of the time covers less than a quarter
    assert right[1] - right[0] < 0.25 * (right[4] - right[0])
    assert right[4] - right[3] < 0.25 * (right[4] - right[0])
    assert left == pytest.approx([width - x for x in right])
    assert found["c1"]["cut"] == [] and found["c2"]["cut"] == []
    assert found["c1"]["hidden"] == []


@needs_node
def test_a_close_shot_steps_back_to_keep_the_head_whole_all_the_way(tmp_path: Path) -> None:
    line = copy.deepcopy(golden.sample_timeline(plan_path=golden.CROSS)[0])
    for shot in line["shots"]:
        shot["size"] = "close"
    assert [f["cut"] for f in framing(line, tmp_path).values()] == [[], []]


@needs_engine
def test_the_hero_is_drawn_where_the_golden_frames_say(tmp_path: Path) -> None:
    pngs = golden.render_frames(tmp_path, plan_path=golden.CROSS)

    def head_x(name: str) -> float:
        """Mean column of the skin-coloured pixels above the shoulders (the face)."""
        image = Image.open(pngs[name]).convert("RGB")
        data = image.load()
        assert data is not None
        hits = [
            x
            for y in range(250, 380)
            for x in range(image.width)
            if all(abs(a - b) < 14 for a, b in zip(data[x, y], SKIN, strict=False))  # type: ignore[arg-type]
        ]
        assert hits, name
        return sum(hits) / len(hits)

    assert head_x("cross-c1-start") < head_x("cross-c1-mid") < head_x("cross-c1-end")
    assert head_x("cross-c2-start") > head_x("cross-c2-mid") > head_x("cross-c2-end")
