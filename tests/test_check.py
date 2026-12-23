"""Plan intake and `assembly check` (T04): every refusal names the shot id and the field."""

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from assembly import plan as plan_mod
from assembly.assets import Assets
from assembly.assets import load as load_assets
from assembly.capabilities import FIELDS, REMOTION_2D
from assembly.check import check, sound_id
from assembly.cli import main
from assembly.plan import Plan, PlanError

SAMPLES = Path(__file__).resolve().parent.parent / "schema" / "samples"
SAMPLE_ASSETS = SAMPLES / "assets-plan-sample.yaml"


@pytest.fixture(scope="module")
def director() -> Path:
    root = plan_mod.director_root()
    if not plan_mod.schema_path(root).is_file():
        pytest.fail(f"director clone not found at {root}; set {plan_mod.DIRECTOR_ENV}")
    return root


@pytest.fixture(scope="module")
def sample_plan_file(director: Path) -> Path:
    return director / "schema" / "samples" / "shotplan.v1.json"


@pytest.fixture
def plan_doc(sample_plan_file: Path) -> dict[str, Any]:
    doc: dict[str, Any] = json.loads(sample_plan_file.read_text(encoding="utf-8"))
    return doc


@pytest.fixture
def assets_doc() -> dict[str, Any]:
    return copy.deepcopy(load_assets(SAMPLE_ASSETS, check_files=False).doc)


def run(plan_doc: dict[str, Any], assets_doc: dict[str, Any]) -> list[str]:
    return check(
        Plan(source=Path("plan.json"), doc=plan_doc),
        Assets(source=SAMPLE_ASSETS, root=SAMPLES, doc=assets_doc),
        REMOTION_2D,
    )


def shot(doc: dict[str, Any], shot_id: str) -> dict[str, Any]:
    found: dict[str, Any] = next(s for s in doc["shots"] if s["id"] == shot_id)
    return found


def drop(doc: dict[str, Any], kind: str, item_id: str) -> None:
    doc[kind] = [item for item in doc[kind] if item["id"] != item_id]


def test_director_sample_plan_checks_ok(
    sample_plan_file: Path, assets_doc: dict[str, Any], director: Path
) -> None:
    found = plan_mod.load(sample_plan_file, director=director)
    assert found.id == found.doc["id"]
    assert run(found.doc, assets_doc) == []


def test_missing_hero_names_shot_and_field(
    plan_doc: dict[str, Any], assets_doc: dict[str, Any]
) -> None:
    drop(assets_doc, "heroes", "cat")
    assert run(plan_doc, assets_doc) == [
        "shot 's3': frame[2].who: hero 'cat' not in the assets",
        "shot 's4': frame[0].who: hero 'cat' not in the assets",
    ]


def test_off_screen_hero_needs_no_rig(plan_doc: dict[str, Any], assets_doc: dict[str, Any]) -> None:
    drop(assets_doc, "heroes", "cat")
    for name in ("s3", "s4"):
        for member in shot(plan_doc, name)["frame"]:
            if member["who"] == "cat":
                member["where"] = "off_screen"
    assert run(plan_doc, assets_doc) == []


def test_missing_line_names_shot_and_field(
    plan_doc: dict[str, Any], assets_doc: dict[str, Any]
) -> None:
    drop(assets_doc, "voice", "l2")
    assert run(plan_doc, assets_doc) == ["shot 's2': line_ids[0]: line 'l2' not in the assets"]


def test_orbit_is_refused(plan_doc: dict[str, Any], assets_doc: dict[str, Any]) -> None:
    shot(plan_doc, "s3")["move"] = "orbit"
    assert run(plan_doc, assets_doc) == ["shot 's3': move: 'orbit' is not rendered by remotion-2d"]


def test_overhead_is_refused(plan_doc: dict[str, Any], assets_doc: dict[str, Any]) -> None:
    shot(plan_doc, "s1")["angle"] = "overhead"
    assert run(plan_doc, assets_doc) == [
        "shot 's1': angle: 'overhead' is not rendered by remotion-2d"
    ]


def test_missing_sound_names_the_id_it_needs(
    plan_doc: dict[str, Any], assets_doc: dict[str, Any]
) -> None:
    drop(assets_doc, "sounds", "loud-chewing")
    have = ", ".join(sorted(s["id"] for s in assets_doc["sounds"]))
    assert run(plan_doc, assets_doc) == [
        "shot 's4': sound: 'loud chewing' names sound 'loud-chewing', not in the assets; "
        f"the plan must use the project's sound ids (director `sounds`); the assets have: {have}"
    ]


def test_a_cyrillic_sound_text_is_not_an_id(
    plan_doc: dict[str, Any], assets_doc: dict[str, Any]
) -> None:
    """T24, Hivewood 025: the director wrote what is heard, not the project's sound id."""
    shot(plan_doc, "s4")["sound"] = "тріск полум'я, спалах на пачці"
    [problem] = run(plan_doc, assets_doc)
    assert problem.startswith(
        "shot 's4': sound: \"тріск полум'я, спалах на пачці\" is not a sound id; "
        "the plan must use the project's sound ids (director `sounds`); the assets have: "
    )
    assert "''" not in problem and "plate-scrape" in problem


def test_a_refusal_names_at_most_five_ids(
    plan_doc: dict[str, Any], assets_doc: dict[str, Any]
) -> None:
    extra = [dict(assets_doc["sounds"][0], id=f"z{n}") for n in range(8)]
    assets_doc["sounds"] = assets_doc["sounds"] + extra
    shot(plan_doc, "s4")["sound"] = "ніщо"
    [problem] = run(plan_doc, assets_doc)
    named = problem.split("the assets have: ")[1].split(", ")
    assert len(named) == 6 and named[-1] == "..."


def test_sound_id_from_plan_text() -> None:
    assert sound_id("Plate scrape") == "plate-scrape"
    assert sound_id(" loud chewing, then a burp! ") == "loud-chewing-then-a-burp"


def test_aspect_needs_a_profile(plan_doc: dict[str, Any], assets_doc: dict[str, Any]) -> None:
    plan_doc["format"]["aspect"] = "16:9"
    assert run(plan_doc, assets_doc) == [
        "plan: format.aspect: no profile of aspect 16:9 in the assets"
    ]


def test_all_problems_reported_together(
    plan_doc: dict[str, Any], assets_doc: dict[str, Any]
) -> None:
    shot(plan_doc, "s1")["angle"] = "pov"
    shot(plan_doc, "s5")["move"] = "crane"
    drop(assets_doc, "voice", "l3")
    assert len(run(plan_doc, assets_doc)) == 3


def write(tmp_path: Path, doc: dict[str, Any]) -> Path:
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path


def test_unknown_major_refused(tmp_path: Path, plan_doc: dict[str, Any], director: Path) -> None:
    plan_doc["contract"] = "shotplan/v2"
    with pytest.raises(PlanError) as exc:
        plan_mod.load(write(tmp_path, plan_doc), director=director)
    assert exc.value.problems == ["unknown contract 'shotplan/v2', expected shotplan/v1"]


def test_minor_of_known_major_accepted(
    tmp_path: Path, plan_doc: dict[str, Any], director: Path
) -> None:
    plan_doc["contract"] = "shotplan/v1.3"
    assert plan_mod.load(write(tmp_path, plan_doc), director=director).id == plan_doc["id"]


def test_schema_error_names_shot(tmp_path: Path, plan_doc: dict[str, Any], director: Path) -> None:
    shot(plan_doc, "s2")["move"] = "teleport"
    with pytest.raises(PlanError) as exc:
        plan_mod.load(write(tmp_path, plan_doc), director=director)
    assert len(exc.value.problems) == 1
    assert exc.value.problems[0].startswith("shot 's2': move: 'teleport' is not one of")


def test_missing_director_clone_is_explained(tmp_path: Path, plan_doc: dict[str, Any]) -> None:
    with pytest.raises(PlanError) as exc:
        plan_mod.load(write(tmp_path, plan_doc), director=tmp_path / "nowhere")
    assert "shotplan/v1 schema not found" in exc.value.problems[0]
    assert plan_mod.DIRECTOR_ENV in exc.value.problems[0]


def test_director_from_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(plan_mod.DIRECTOR_ENV, str(tmp_path))
    assert plan_mod.director_root() == tmp_path
    assert plan_mod.director_root(Path("/x")) == Path("/x")


def test_cli_check_ok(
    sample_plan_file: Path, director: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main(
        ["check", str(sample_plan_file), str(SAMPLE_ASSETS), "--no-files", "--director",
         str(director)]
    )  # fmt: skip
    assert code == 0
    assert capsys.readouterr().out.startswith("ok: plan 'plan-sample-001-lively-comedy-1'")


def test_cli_check_fails_non_zero(
    tmp_path: Path, plan_doc: dict[str, Any], director: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    shot(plan_doc, "s3")["move"] = "orbit"
    code = main(
        ["check", str(write(tmp_path, plan_doc)), str(SAMPLE_ASSETS), "--no-files",
         "--director", str(director)]
    )  # fmt: skip
    assert code == 1
    assert "shot 's3': move: 'orbit' is not rendered by remotion-2d" in capsys.readouterr().err


def test_cli_check_reports_missing_files(
    sample_plan_file: Path, director: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main(["check", str(sample_plan_file), str(SAMPLE_ASSETS), "--director", str(director)])
    assert code == 1
    assert "hero 'a': file 'heroes/a.svg' not found" in capsys.readouterr().err


def test_capabilities_json(director: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["capabilities", "--json"]) == 0
    caps = json.loads(capsys.readouterr().out)
    assert caps["adapter"] == "remotion-2d"
    shot_schema = json.loads(plan_mod.schema_path(director).read_text())["$defs"]["shot"]
    enums = {name: shot_schema["properties"][name]["enum"] for name in FIELDS}
    for field, key in FIELDS.items():
        assert set(caps[key]) <= set(enums[field]), f"{key} names a value the plan cannot hold"
    missing = {v for f, k in FIELDS.items() for v in enums[f] if v not in caps[k]}
    assert missing == {"overhead", "pov", "crane", "orbit"}


def test_line_pose_must_be_one_of_the_heroes(
    plan_doc: dict[str, Any], assets_doc: dict[str, Any]
) -> None:
    next(v for v in assets_doc["voice"] if v["id"] == "l1")["pose"] = "point"
    assert run(plan_doc, assets_doc) == [
        "shot 's1': line_ids[0]: hero 'a' has no pose 'point' (line 'l1')"
    ]


def test_line_pose_the_adapter_cannot_draw(
    plan_doc: dict[str, Any], assets_doc: dict[str, Any]
) -> None:
    next(v for v in assets_doc["voice"] if v["id"] == "l1")["pose"] = "dance"
    next(h for h in assets_doc["heroes"] if h["id"] == "a")["poses"].append("dance")
    assert run(plan_doc, assets_doc) == [
        "shot 's1': line_ids[0]: pose 'dance' of line 'l1' is not drawn by remotion-2d"
    ]


def test_speaker_off_screen_takes_no_pose(
    plan_doc: dict[str, Any], assets_doc: dict[str, Any]
) -> None:
    next(v for v in assets_doc["voice"] if v["id"] == "l1")["pose"] = "point"
    shot(plan_doc, "s1")["frame"][0]["where"] = "off_screen"
    assert run(plan_doc, assets_doc) == []


def test_capabilities_list_the_poses() -> None:
    assert REMOTION_2D.as_json()["poses"] == ["idle", "talking", "point", "shrug", "laugh"]
