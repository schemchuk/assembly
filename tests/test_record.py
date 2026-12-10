"""`render/v1` record (T03): written records validate, --json round-trips, a failure record
without an output hash validates, the plan id is copied from the plan."""

import copy
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

from assembly import record
from assembly.assets import HERO_PARTS, load
from assembly.cli import main

SAMPLES = Path(__file__).resolve().parent.parent / "schema" / "samples"
OK = json.loads((SAMPLES / "render-ok.json").read_text(encoding="utf-8"))
FAILED = json.loads((SAMPLES / "render-failed.json").read_text(encoding="utf-8"))


def sample(name: str) -> dict[str, Any]:
    result: dict[str, Any] = copy.deepcopy(OK if name == "ok" else FAILED)
    return result


GENERATED = json.loads((SAMPLES / "render-generated.json").read_text(encoding="utf-8"))


def test_v11_record_validates_and_old_records_still_read() -> None:
    record.validate(copy.deepcopy(GENERATED))
    assert set(GENERATED) - set(OK) == {"generated", "fallbacks", "cost_credits"}
    record.validate(copy.deepcopy(OK))  # no new field needed


def test_v11_fields_are_checked() -> None:
    bad = copy.deepcopy(GENERATED)
    del bad["generated"][0]["prompt"]
    bad["cost_credits"] = -1
    found = record.problems(bad)
    assert any("prompt" in line for line in found)
    assert any("cost_credits" in line for line in found)


@pytest.mark.parametrize("name", ["ok", "failed"])
def test_samples_validate(name: str) -> None:
    record.validate(sample(name))


def test_write_then_read(tmp_path: Path) -> None:
    video = tmp_path / "reel.mp4"
    path = record.write(sample("ok"), video)
    assert path == tmp_path / "reel.mp4.render.json"
    assert record.read(video) == OK
    assert record.read(path) == OK
    assert [p.name for p in tmp_path.iterdir()] == ["reel.mp4.render.json"]


def test_json_round_trips(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    video = tmp_path / "reel.mp4"
    record.write(sample("ok"), video)
    assert main(["record", str(video), "--json"]) == 0
    printed = json.loads(capsys.readouterr().out)
    record.validate(printed)
    assert printed == OK


def test_console_script_prints_record(tmp_path: Path) -> None:
    video = tmp_path / "reel.mp4"
    record.write(sample("failed"), video)
    out = subprocess.run(
        ["assembly", "record", str(video)], check=True, capture_output=True, text=True
    ).stdout
    assert "failed, release blocked" in out
    assert "failed at check shot s3: camera.move 'orbit'" in out


def test_text_names_ai_and_third_party_assets(tmp_path: Path) -> None:
    text = record.describe(sample("ok"))
    assert "third-party hero sample-hero: CC0-1.0" in text
    assert "AI scene sample-yard: own" in text
    assert "retimed s2: 3.0 s -> 3.4 s" in text


def test_failure_without_output_hash_validates() -> None:
    failed = sample("failed")
    assert failed["output"]["hash"] is None
    failed["plan"] = {"id": None, "hash": None}
    failed["output"].update(duration_s=None, aspect=None, width=None, height=None, fps=None)
    failed["failures"][0].update(stage="validate", shot_id=None, reason="plan unreadable")
    record.validate(failed)
    assert "plan None" in record.describe(failed)


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        (lambda r: r["output"].update(hash=None), "output.hash"),
        (lambda r: r["plan"].update(id=None), "plan.id"),
        (lambda r: r.update(release_blocked=True), "release_blocked"),
        (lambda r: r["failures"].append(FAILED["failures"][0]), "failures"),
        (lambda r: r.pop("machine"), "'machine' is a required property"),
        (lambda r: r.update(contract="render/v2"), "unknown contract 'render/v2'"),
        (lambda r: r["output"].update(file="../reel.mp4"), "output.file"),
        (lambda r: r.update(finished_at="2026-12-05T08:00:00+00:00"), "before started_at"),
        (lambda r: r.update(started_at="2026-12-05T09:00:00"), "time zone"),
    ],
)
def test_ok_record_refused(change: Any, problem: str) -> None:
    bad = sample("ok")
    change(bad)
    with pytest.raises(record.RecordError) as err:
        record.validate(bad)
    assert problem in str(err.value)


@pytest.mark.parametrize(
    "change",
    [
        lambda r: r.update(failures=[]),
        lambda r: r.update(release_blocked=False),
        lambda r: r["failures"][0].update(stage="publish"),
    ],
)
def test_failed_record_refused(change: Any) -> None:
    bad = sample("failed")
    change(bad)
    with pytest.raises(record.RecordError):
        record.validate(bad)


def test_write_refuses_invalid_and_writes_nothing(tmp_path: Path) -> None:
    bad = sample("ok")
    bad["cost_eur"] = -1
    with pytest.raises(record.RecordError):
        record.write(bad, tmp_path / "reel.mp4")
    assert list(tmp_path.iterdir()) == []


def test_record_command_reports_missing_and_invalid(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["record", str(tmp_path / "none.mp4")]) == 1
    assert "cannot read" in capsys.readouterr().err
    (tmp_path / "bad.mp4.render.json").write_text('{"contract": "render/v1"}', encoding="utf-8")
    assert main(["record", str(tmp_path / "bad.mp4")]) == 1
    assert "required property" in capsys.readouterr().err


def test_plan_id_copied_from_plan(tmp_path: Path) -> None:
    plan = tmp_path / "plan.json"
    plan.write_text(
        json.dumps({"contract": "shotplan/v1", "id": "plan-x-1", "shots": []}), encoding="utf-8"
    )
    ref, contract = record.plan_ref(plan)
    assert ref["id"] == "plan-x-1"
    assert ref["hash"] == record.sha256_files([plan])
    assert contract == "shotplan/v1"
    built = sample("ok")
    built["plan"] = ref
    record.validate(built)
    plan.write_text("{}", encoding="utf-8")
    with pytest.raises(record.RecordError, match="plan has no id"):
        record.plan_ref(plan)


def test_asset_entries_hash_files_and_mark_rights(tmp_path: Path) -> None:
    files = {
        "hero.svg": "<svg>" + "".join(f'<g id="{p}"/>' for p in HERO_PARTS) + "</svg>",
        "bg.png": "bg",
        "fg.png": "fg",
        "l1.wav": "voice",
    }
    for name, content in files.items():
        (tmp_path / name).write_text(content, encoding="utf-8")
    own = {"source": "the project", "licence": "own", "commercial": True}
    doc = {
        "contract": "assets/v1",
        "project": "test",
        "profiles": {"short": {"aspect": "9:16", "width": 1080, "height": 1920, "fps": 30}},
        "heroes": [
            {
                "id": "ann",
                "svg": "hero.svg",
                "rig": {"viewbox": [300, 400], "neck": [1, 1], "front": [1, 1], "back": [1, 1]},
                "poses": ["idle"],
                "source": "a sample pack",
                "licence": "CC0-1.0",
                "commercial": True,
                "ai_generated": False,
            }
        ],
        "scenes": [
            {
                "id": "yard",
                "image": "bg.png",
                "layers": [{"image": "fg.png", "depth": 0.5}],
                **own,
                "ai_generated": True,
            }
        ],
        "voice": [
            {"id": "L1", "who": "ann", "text": "Hi.", "audio": "l1.wav"}
            | own
            | {"ai_generated": True}
        ],
    }
    (tmp_path / "assets.yaml").write_text(yaml.safe_dump(doc), encoding="utf-8")
    entries = record.asset_entries(load(tmp_path / "assets.yaml"))
    by_id = {e["id"]: e for e in entries}
    assert [e["kind"] for e in entries] == ["hero", "scene", "voice"]
    assert by_id["ann"]["third_party"] and not by_id["ann"]["ai_generated"]
    assert not by_id["yard"]["third_party"] and by_id["yard"]["ai_generated"]
    assert by_id["yard"]["hash"] == record.sha256_files([tmp_path / "bg.png", tmp_path / "fg.png"])
    assert by_id["L1"]["hash"] == record.sha256_files([tmp_path / "l1.wav"])
    built = sample("ok")
    built["assets"] = entries
    record.validate(built)


def test_new_render_id_is_a_valid_unique_id() -> None:
    ids = {record.new_render_id() for _ in range(20)}
    assert len(ids) == 20
    built = sample("ok")
    built["render_id"] = ids.pop()
    record.validate(built)
