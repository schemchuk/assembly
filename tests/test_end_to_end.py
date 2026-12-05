"""End to end (T10): `assembly render` on the sample plan through every stage.

The consumer here is a copy of `samples/` (CC0) in a temp folder. The real render runs only
when the engine is installed (`assembly setup`); the failure tests stand in for the engine
and break one stage each, by error and by timeout.
"""

import json
import shutil
import time
from collections.abc import Callable
from contextlib import ExitStack
from pathlib import Path
from typing import Any

import pytest

from assembly import engine, lock, record, timing
from assembly import plan as plan_mod
from assembly import render as render_mod
from assembly.cli import main

SAMPLES = Path(__file__).resolve().parent.parent / "samples"

needs_engine = pytest.mark.skipif(
    engine.not_ready() is not None, reason="engine not installed (assembly setup)"
)


@pytest.fixture(autouse=True)
def state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Each test has its own lock, never the machine's."""
    monkeypatch.setenv(lock.STATE_ENV, str(tmp_path / "state"))


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    shutil.copytree(SAMPLES, root)
    return root


def files(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def render(
    project: Path, capsys: pytest.CaptureFixture[str], plan: Path | None = None
) -> tuple[int, dict[str, Any], Path]:
    out = project / "out" / "reel.mp4"
    plan = plan or project / "plan.json"
    code = main(["render", str(plan), str(project / "assets.yaml"), "-o", str(out), "--json"])
    return code, json.loads(capsys.readouterr().out), out


def fake_render(staging: engine.Staging, timeout: float) -> Path:
    staging.video.write_bytes(b"not really a video")
    return staging.video


@needs_engine
def test_sample_plan_end_to_end(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    before = files(project)
    code, first, out = render(project, capsys)
    assert code == 0, first["failures"]
    video = out.read_bytes()

    # AC 5: every field of F4, the --json output valid, the plan id the plan's id.
    assert record.problems(first) == []
    plan_doc = json.loads((project / "plan.json").read_text(encoding="utf-8"))
    assert first["plan"] == {
        "id": plan_doc["id"],
        "hash": record.sha256_files([project / "plan.json"]),
    }
    assert first["project"] == "golden-sample"
    assert set(first["contracts"]) == {"render", "shotplan", "assets"}
    assert {(a["kind"], a["id"]) for a in first["assets"]} >= {
        ("hero", "hero-a"),
        ("scene", "room"),
        ("voice", "l1"),
    }
    for asset in first["assets"]:
        assert len(asset["hash"]) == 64 and asset["licence"] == "CC0-1.0"
        assert asset["ai_generated"] is False and asset["third_party"] is True
    assert first["engine"]["name"] == engine.NAME and first["engine"]["hash"]
    assert first["output"] == {
        "file": "reel.mp4",
        "hash": record.sha256_files([out]),
        "duration_s": 9.0,
        "aspect": "9:16",
        "width": 360,
        "height": 640,
        "fps": 30,
    }
    assert first["wall_minutes"] >= 0 and first["machine"] and first["cost_eur"] == 0
    assert first["failures"] == [] and first["release_blocked"] is False
    assert record.read(out) == first

    # AC 2: the same plan and assets give the same video and the same record, bar the
    # run's time and machine.
    code, second, out = render(project, capsys)
    assert code == 0, second["failures"]
    assert out.read_bytes() == video
    assert record.stable(second) == record.stable(first)
    assert second["render_id"] != first["render_id"]

    # AC 7: nothing in the consumer's folder but the video and its record.
    after = files(project)
    assert set(after) - set(before) == {"out/reel.mp4", "out/reel.mp4.render.json"}
    assert {k: after[k] for k in before} == before


def test_check_fails_before_rendering(
    project: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """AC 3: a plan asking for more than the adapter draws fails before any frame."""

    def never(*args: object, **kwargs: object) -> Path:
        raise AssertionError("the engine ran")

    monkeypatch.setattr(engine, "render", never)
    doc = json.loads((project / "plan.json").read_text(encoding="utf-8"))
    doc["shots"][3]["move"] = "orbit"
    plan = project / "orbit.json"
    plan.write_text(json.dumps(doc), encoding="utf-8")
    code, found, out = render(project, capsys, plan)
    assert code == 1
    assert found["failures"] == [
        {
            "stage": "check",
            "shot_id": "s4",
            "reason": "move: 'orbit' is not rendered by remotion-2d",
            "retries": 0,
        }
    ]
    assert found["release_blocked"] is True and not out.exists()
    assert record.read(out) == found


def broken_assets(project: Path, monkeypatch: pytest.MonkeyPatch, stack: ExitStack) -> None:
    (project / "assets.yaml").write_text("contract: assets/v1\nproject: x\n", encoding="utf-8")


def bad_move(project: Path, monkeypatch: pytest.MonkeyPatch, stack: ExitStack) -> None:
    doc = json.loads((project / "plan.json").read_text(encoding="utf-8"))
    doc["shots"][0]["move"] = "crane"
    (project / "plan.json").write_text(json.dumps(doc), encoding="utf-8")


def raises(target: object, name: str, error: Exception) -> Callable[..., None]:
    def patch(project: Path, monkeypatch: pytest.MonkeyPatch, stack: ExitStack) -> None:
        def fail(*args: object, **kwargs: object) -> Any:
            raise error

        monkeypatch.setattr(target, name, fail)

    return patch


def held_lock(project: Path, monkeypatch: pytest.MonkeyPatch, stack: ExitStack) -> None:
    stack.enter_context(lock.render_lock())  # another render holds the machine


def unreadable_video(project: Path, monkeypatch: pytest.MonkeyPatch, stack: ExitStack) -> None:
    """The video is in place, then hashing it fails: the video goes again."""
    original = record.sha256_files

    def sha(paths: Any) -> str:
        paths = list(paths)
        if any(Path(p).suffix == ".mp4" for p in paths):
            raise OSError("input/output error")
        return original(paths)

    monkeypatch.setattr(record, "sha256_files", sha)


FAILURES = {
    "validate": broken_assets,
    "check": bad_move,
    "timing": raises(timing, "build", timing.TimingError(["shot 's2': too long"])),
    "lock": held_lock,
    "stage": raises(engine, "staged", OSError("no space left on device")),
    "render": raises(engine, "render", engine.EngineError("the browser crashed")),
    "hash": raises(render_mod, "publish", OSError("no space left on device")),
    "hash-after-publish": unreadable_video,
}


@pytest.mark.parametrize("stage", FAILURES)
def test_every_stage_failure_leaves_a_valid_record(
    stage: str, project: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(engine, "render", fake_render)
    with ExitStack() as stack:
        FAILURES[stage](project, monkeypatch, stack)
        code, found, out = render(project, capsys)
    assert code == 1
    assert found["status"] == "failed" and found["release_blocked"] is True
    assert {f["stage"] for f in found["failures"]} == {stage.split("-")[0]}
    assert not out.exists()
    assert record.read(out) == found  # written, and valid against render/v1


def slow(target: object, name: str) -> Callable[[pytest.MonkeyPatch], None]:
    def patch(monkeypatch: pytest.MonkeyPatch) -> None:
        original = getattr(target, name)

        def late(*args: Any, **kwargs: Any) -> Any:
            time.sleep(3)
            return original(*args, **kwargs)

        monkeypatch.setattr(target, name, late)

    return patch


SLOW = {
    "validate": slow(plan_mod, "load"),
    "check": slow(render_mod, "check"),
    "timing": slow(timing, "build"),
    "stage": slow(engine, "staged"),
    "hash": slow(render_mod, "publish"),
}


@pytest.mark.parametrize("stage", SLOW)
def test_every_stage_stops_at_its_timeout(
    stage: str, project: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """AC 8: each in-process stage stops at its timeout (the engine's has its own test)."""
    monkeypatch.setattr(engine, "render", fake_render)
    monkeypatch.setitem(render_mod.STAGE_TIMEOUTS, stage, 0.3)
    SLOW[stage](monkeypatch)
    started = time.monotonic()
    code, found, out = render(project, capsys)
    assert time.monotonic() - started < 2.5
    assert code == 1
    assert found["failures"] == [
        {"stage": stage, "shot_id": None, "reason": "ran past its 0.3 s timeout", "retries": 0}
    ]
    assert not out.exists()
    assert record.read(out) == found


def test_an_unplanned_error_still_leaves_a_record(
    project: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(engine, "render", fake_render)
    raises(render_mod, "dress", KeyError("rig"))(project, monkeypatch, ExitStack())
    code, found, out = render(project, capsys)
    assert code == 1
    (fail,) = found["failures"]
    assert fail["stage"] == "timing" and fail["reason"] == "unexpected KeyError: 'rig'"
    assert record.read(out) == found


def test_stable_drops_only_the_run_fields() -> None:
    found = {key: key for key in (*record.RUN_FIELDS, "output", "plan")}
    assert record.stable(found) == {"output": "output", "plan": "plan"}
