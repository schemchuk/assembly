"""Engine, lock and timeouts (T06): render, refuse a second render, kill on timeout; the
audio track as long as the video (T09).

The project is made here in a temp folder: the director's sample plan, this repo's sample
assets with a small profile, generated WAVs and plain SVGs. The real render runs only when
the engine is installed (`assembly setup`); the other tests stand in for the engine.
"""

import copy
import json
import math
import os
import subprocess
import tempfile
import threading
import time
import wave
from array import array
from pathlib import Path
from typing import Any

import pytest
import yaml

from assembly import engine, lock, record, timing
from assembly import plan as plan_mod
from assembly import render as render_mod
from assembly.assets import HERO_PARTS
from assembly.assets import load as load_assets
from assembly.cli import main

SAMPLES = Path(__file__).resolve().parent.parent / "schema" / "samples"
RATE = 48000
SIZE = (270, 480)  # a small 9:16 profile keeps the real render quick
FPS = 30

needs_engine = pytest.mark.skipif(
    engine.not_ready() is not None, reason="engine not installed (assembly setup)"
)


def write_wav(path: Path, seconds: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    count = round(seconds * RATE)
    samples = array(
        "h", (round(0.6 * 32767 * math.sin(2 * math.pi * 330 * i / RATE)) for i in range(count))
    )
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(samples.tobytes())


def hero_svg() -> str:
    parts = "".join(f'<g id="{part}"><rect width="10" height="10"/></g>' for part in HERO_PARTS)
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 400">{parts}</svg>'


SCENE_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 270 480">'
    '<rect width="270" height="480" fill="#3a7"/>'
    '<rect y="300" width="270" height="180" fill="#a73"/></svg>'
)


@pytest.fixture(scope="module")
def plan_file() -> Path:
    path = plan_mod.director_root() / "schema" / "samples" / "shotplan.v1.json"
    if not path.is_file():
        pytest.fail(f"director clone not found; set {plan_mod.DIRECTOR_ENV}")
    return path


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A consumer folder with the sample assets as real files; returns its assets YAML."""
    root = tmp_path / "project"
    doc = copy.deepcopy(load_assets(SAMPLES / "assets-plan-sample.yaml", check_files=False).doc)
    doc["profiles"] = {"small": {"aspect": "9:16", "width": SIZE[0], "height": SIZE[1], "fps": FPS}}
    for hero in doc["heroes"]:
        (root / hero["svg"]).parent.mkdir(parents=True, exist_ok=True)
        (root / hero["svg"]).write_text(hero_svg(), encoding="utf-8")
    for scene in doc["scenes"]:
        (root / scene["image"]).parent.mkdir(parents=True, exist_ok=True)
        (root / scene["image"]).write_text(SCENE_SVG, encoding="utf-8")
    for line in doc["voice"]:
        write_wav(root / line["audio"], 0.8)
    for sound in doc["sounds"]:
        sound["audio"] = sound["audio"].replace(".ogg", ".wav")
        write_wav(root / sound["audio"], 0.5)
    path = root / "assets.yaml"
    path.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
    return path


@pytest.fixture(autouse=True)
def state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Each test has its own lock, never the machine's."""
    path = tmp_path / "state"
    monkeypatch.setenv(lock.STATE_ENV, str(path))
    return path


def tree(root: Path) -> set[str]:
    return {p.relative_to(root).as_posix() for p in root.rglob("*")}


def stage_dirs() -> set[str]:
    return {p.name for p in Path(tempfile.gettempdir()).glob("assembly-stage-*")}


def fake_render(staging: engine.Staging, timeout: float) -> Path:
    staging.video.write_bytes(b"not really a video")
    return staging.video


def test_render_timeout_scales_with_length() -> None:
    assert render_mod.render_timeout(12) == 300
    assert render_mod.render_timeout(30 * 60) == 3 * 30 * 60


@needs_engine
def test_sample_plan_renders(plan_file: Path, project: Path) -> None:
    root = project.parent
    before, stages_before = tree(root), stage_dirs()
    out = root / "out" / "reel.mp4"
    found = render_mod.run(plan_file, project, out)
    assert found["status"] == "ok", found["failures"]
    assert found["release_blocked"] is False
    assert found["output"]["hash"] == record.sha256_files([out])
    assert found["engine"]["version"] == engine.version()
    record.read(out)  # written and valid

    probe = subprocess.run(
        [str(engine.remotion_bin()), "ffprobe", "-v", "error", "-select_streams", "v:0",
         "-count_frames", "-show_entries", "stream=width,height,r_frame_rate,nb_read_frames",
         "-of", "json", str(out)],
        check=True, capture_output=True, text=True,
    )  # fmt: skip
    stream = json.loads(probe.stdout)["streams"][0]
    assert (stream["width"], stream["height"]) == SIZE
    assert stream["r_frame_rate"] == f"{FPS}/1"
    assert int(stream["nb_read_frames"]) == 12 * FPS

    # The audio track (voice and sounds, T09) lasts as long as the video, to a frame.
    probe = subprocess.run(
        [str(engine.remotion_bin()), "ffprobe", "-v", "error", "-show_entries",
         "stream=codec_type,duration", "-of", "json", str(out)],
        check=True, capture_output=True, text=True,
    )  # fmt: skip
    lengths = {s["codec_type"]: float(s["duration"]) for s in json.loads(probe.stdout)["streams"]}
    assert abs(lengths["audio"] - lengths["video"]) <= 1 / FPS, lengths

    # Only the video and its record were written in the consumer's folder (spec AC 7).
    assert tree(root) - before == {"out", "out/reel.mp4", "out/reel.mp4.render.json"}
    assert stage_dirs() == stages_before


def test_second_render_is_refused(
    plan_file: Path, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(engine, "render", fake_render)
    out = project.parent / "reel.mp4"
    with lock.render_lock():
        found = render_mod.run(plan_file, project, out)
    assert found["status"] == "failed" and found["release_blocked"] is True
    assert [f["stage"] for f in found["failures"]] == ["lock"]
    assert "another render holds" in found["failures"][0]["reason"]
    assert not out.exists()
    assert record.read(out)["plan"]["id"] == "plan-sample-001-lively-comedy-1"


def test_wait_lets_the_second_render_go(
    plan_file: Path, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(engine, "render", fake_render)
    held = threading.Event()
    done = threading.Event()

    def holder() -> None:
        with lock.render_lock():
            held.set()
            time.sleep(0.6)
        done.set()

    thread = threading.Thread(target=holder)
    thread.start()
    held.wait()
    out = project.parent / "reel.mp4"
    found = render_mod.run(plan_file, project, out, wait=10)
    thread.join()
    assert done.is_set()
    assert found["status"] == "ok", found["failures"]
    assert out.read_bytes() == b"not really a video"


def test_lock_refuses_then_waits(tmp_path: Path) -> None:
    with lock.render_lock():
        with pytest.raises(lock.Busy):
            with lock.render_lock():
                pass
        started = time.monotonic()
        with pytest.raises(lock.Busy, match="waited"):
            with lock.render_lock(wait=0.5):
                pass
        assert time.monotonic() - started >= 0.5
    with lock.render_lock():  # free again
        pass


def alive(pid: int) -> bool:
    try:
        state = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
    except (OSError, IndexError):
        return False
    return state != "Z"


def test_timeout_kills_the_tree_and_records_it(
    plan_file: Path, project: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pidfile = tmp_path / "grandchild.pid"
    script = f"sleep 61 & echo $! > {pidfile}; wait"
    monkeypatch.setattr(engine, "not_ready", lambda engine_dir=engine.ENGINE_DIR: None)
    monkeypatch.setattr(
        engine, "render_command", lambda staging, engine_dir=engine.ENGINE_DIR: ["sh", "-c", script]
    )
    out = project.parent / "reel.mp4"
    before = stage_dirs()
    started = time.monotonic()
    found = render_mod.run(plan_file, project, out, timeout=1)
    assert time.monotonic() - started < 15
    assert found["status"] == "failed" and found["release_blocked"] is True
    (fail,) = found["failures"]
    assert fail["stage"] == "render" and "timeout" in fail["reason"]
    assert not out.exists()
    grandchild = int(pidfile.read_text())
    deadline = time.monotonic() + 5
    while alive(grandchild) and time.monotonic() < deadline:
        time.sleep(0.1)
    assert not alive(grandchild)
    assert stage_dirs() == before
    assert record.read(out)["failures"] == found["failures"]


def test_check_failure_names_the_shot(plan_file: Path, project: Path, tmp_path: Path) -> None:
    doc = json.loads(plan_file.read_text(encoding="utf-8"))
    doc["shots"][2]["move"] = "orbit"
    bad = tmp_path / "plan.json"
    bad.write_text(json.dumps(doc), encoding="utf-8")
    out = project.parent / "reel.mp4"
    found = render_mod.run(bad, project, out)
    assert found["failures"] == [
        {
            "stage": "check",
            "shot_id": "s3",
            "reason": "move: 'orbit' is not rendered by remotion-2d",
            "retries": 0,
        }
    ]
    assert found["output"]["width"] is None and found["output"]["duration_s"] == 12


def test_unreadable_inputs_still_leave_a_record(tmp_path: Path) -> None:
    out = tmp_path / "out" / "reel.mp4"
    found = render_mod.run(tmp_path / "missing.json", tmp_path / "missing.yaml", out)
    assert found["status"] == "failed"
    assert found["plan"] == {"id": None, "hash": None} and found["project"] == "unknown"
    assert {f["stage"] for f in found["failures"]} == {"validate"}
    record.read(out)


def test_staging_is_read_only_and_removed(plan_file: Path, project: Path) -> None:
    from assembly import timing

    found_plan = plan_mod.load(plan_file)
    found_assets = load_assets(project)
    line = timing.build(found_plan, found_assets)
    line["scene"] = {"id": "kitchen", "image": "scenes/kitchen.svg"}
    with engine.staged(line, found_assets) as staging:
        copy = staging.public / "voice" / "l1.wav"
        assert copy.read_bytes() == (project.parent / "voice" / "l1.wav").read_bytes()
        assert (staging.public / "scenes" / "kitchen.svg").is_file()
        assert (staging.public / "heroes" / "cat.svg").is_file()
        assert not os.access(copy, os.W_OK)
        assert not os.access(staging.public / "voice", os.W_OK)
        assert json.loads(staging.props.read_text())["plan_id"] == found_plan.id
        assert not staging.root.is_relative_to(project.parent)
        root = staging.root
    assert not root.exists()


def test_long_reasons_keep_their_end() -> None:
    found = render_mod.failure("render", "x" * 5000 + " the real error")
    assert len(found["reason"]) == render_mod.REASON_MAX
    assert found["reason"].endswith("the real error")


def test_cli_render_exits_non_zero_on_failure(
    plan_file: Path, project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = project.parent / "reel.mp4"
    with lock.render_lock():
        code = main(["render", str(plan_file), str(project), "-o", str(out), "--json"])
    assert code == 1
    printed: dict[str, Any] = json.loads(capsys.readouterr().out)
    assert printed["failures"][0]["stage"] == "lock"


def engine_processes() -> set[int]:
    """Live processes started from this repo's engine (Node and its headless browser)."""
    found = set()
    marker = str(engine.ENGINE_DIR).encode()
    for entry in Path("/proc").iterdir():
        if entry.name.isdigit() and alive(int(entry.name)):
            try:
                if marker in (entry / "cmdline").read_bytes():
                    found.add(int(entry.name))
            except OSError:
                continue
    return found


@needs_engine
def test_real_engine_timeout_leaves_no_process(plan_file: Path, project: Path) -> None:
    before = engine_processes()
    out = project.parent / "reel.mp4"
    found = render_mod.run(plan_file, project, out, timeout=3)
    assert found["failures"][0]["stage"] == "render", found["failures"]
    assert not out.exists()
    deadline = time.monotonic() + 5
    while engine_processes() - before and time.monotonic() < deadline:
        time.sleep(0.1)
    assert engine_processes() - before == set()


def test_dress_adds_the_scene_and_the_heroes_in_frame(plan_file: Path, project: Path) -> None:
    found_plan = plan_mod.load(plan_file)
    found_assets = load_assets(project)
    plan_doc = copy.deepcopy(found_plan.doc)
    for item in plan_doc["shots"]:
        item["frame"] = [m for m in item["frame"] if m["who"] != "cat"]
    plan_doc["shots"][0]["frame"].append({"who": "cat", "where": "off_screen"})
    found_plan = plan_mod.Plan(source=plan_file, doc=plan_doc)
    scene = found_assets.items("scenes")[0]
    line = render_mod.dress(timing.build(found_plan, found_assets), found_assets, scene)
    assert line["scene"] == {"id": "kitchen", "image": "scenes/kitchen.svg"}
    assert sorted(line["heroes"]) == ["a", "b"]  # the cat is only heard here
    hero = found_assets.by_id("heroes")["a"]
    assert line["heroes"]["a"] == {k: hero[k] for k in ("svg", "rig", "poses")}


def test_cli_render_refuses_a_sound_that_is_not_an_id(
    plan_file: Path, project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """T24, Hivewood 025: the check stage names the text, never a traceback or ``''``."""
    plan = json.loads(plan_file.read_text(encoding="utf-8"))
    plan["shots"][0]["sound"] = "тріск полум'я"
    cyrillic = project.parent / "plan.json"
    cyrillic.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    out = project.parent / "reel.mp4"
    code = main(["render", str(cyrillic), str(project), "-o", str(out), "--json"])
    assert code == 1 and not out.exists()
    printed: dict[str, Any] = json.loads(capsys.readouterr().out)
    [failure] = printed["failures"]
    assert failure["stage"] == "check"
    assert '"тріск полум\'я" is not a sound id' in failure["reason"]
