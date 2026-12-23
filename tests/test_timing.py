"""Timing and lip sync (T05): voice drives shot lengths, mouth levels from loudness.

The WAVs are generated here; the plan is the director's sample (12 s, five shots, lines
l1-l3 in s1-s3, s4 and s5 silent), the assets are this repo's sample for it.
"""

import copy
import json
import math
import wave
from array import array
from pathlib import Path
from typing import Any

import pytest

from assembly import plan as plan_mod
from assembly import timing
from assembly.assets import Assets
from assembly.assets import load as load_assets
from assembly.plan import Plan
from assembly.timing import TimingError

SAMPLES = Path(__file__).resolve().parent.parent / "schema" / "samples"
RATE = 48000
FPS = 30
STEP = RATE // FPS  # samples per frame


def tone(seconds: float, amp: float = 0.8) -> list[int]:
    count = round(seconds * RATE)
    return [round(amp * 32767 * math.sin(2 * math.pi * 440 * i / RATE)) for i in range(count)]


def write_wav(path: Path, samples: list[int], *, width: int = 2) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(width)
        w.setframerate(RATE)
        if width == 2:
            w.writeframes(array("h", samples).tobytes())
        else:
            w.writeframes(bytes(len(samples)))


@pytest.fixture(scope="module")
def plan_doc() -> dict[str, Any]:
    path = plan_mod.director_root() / "schema" / "samples" / "shotplan.v1.json"
    if not path.is_file():
        pytest.fail(f"director clone not found; set {plan_mod.DIRECTOR_ENV}")
    doc: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return doc


@pytest.fixture
def plan(plan_doc: dict[str, Any]) -> Plan:
    return Plan(source=Path("plan.json"), doc=copy.deepcopy(plan_doc))


@pytest.fixture
def project(tmp_path: Path) -> Assets:
    """The sample assets in a temp folder, each line 1 s of tone."""
    doc = load_assets(SAMPLES / "assets-plan-sample.yaml", check_files=False).doc
    for line in doc["voice"]:
        write_wav(tmp_path / line["audio"], tone(1.0))
    return Assets(source=tmp_path / "assets.yaml", root=tmp_path, doc=copy.deepcopy(doc))


def build(plan: Plan, assets: Assets, **kwargs: Any) -> dict[str, Any]:
    kwargs.setdefault("director", Path("/nonexistent"))  # default tolerance
    return timing.build(plan, assets, **kwargs)


def shot(timeline: dict[str, Any], shot_id: str) -> dict[str, Any]:
    found: dict[str, Any] = next(s for s in timeline["shots"] if s["id"] == shot_id)
    return found


def test_lines_that_fit_keep_the_plan(plan: Plan, project: Assets) -> None:
    timeline = build(plan, project)
    assert timeline["fps"] == FPS and (timeline["width"], timeline["height"]) == (1080, 1920)
    assert timeline["frames"] == 12 * FPS and timeline["retimed"] == []
    assert [s["start"] for s in timeline["shots"]] == [0, 75, 150, 240, 315]
    first = shot(timeline, "s1")["lines"][0]
    assert (first["id"], first["start"], first["frames"]) == ("l1", 0, FPS)
    assert first["text"] == "That plate is mine." and first["audio"] == "voice/l1.wav"
    assert shot(timeline, "s1")["sound"] == {
        "id": "plate-scrape",
        "audio": "sounds/plate-scrape.ogg",
        "start": 0,
    }


def test_long_line_stretches_its_shot_silent_shots_keep(plan: Plan, project: Assets) -> None:
    write_wav(project.root / "voice/l2.wav", tone(3.0))
    timeline = build(plan, project)
    s2 = shot(timeline, "s2")
    assert s2["frames"] == 90 + 8 and s2["planned_frames"] == 75  # 3 s + tail
    assert timeline["retimed"] == [{"shot_id": "s2", "planned_s": 2.5, "real_s": 3.267}]
    assert shot(timeline, "s4")["frames"] == 75 and shot(timeline, "s5")["frames"] == 45
    assert shot(timeline, "s3")["start"] == 75 + 98
    assert timeline["frames"] == 12 * FPS + 23


def test_two_lines_in_one_shot_take_a_breath(plan: Plan, project: Assets) -> None:
    plan.shots[0]["line_ids"] = ["l1", "l2"]
    timeline = build(plan, project)
    first, second = shot(timeline, "s1")["lines"]
    assert second["start"] == first["frames"] + 8
    assert shot(timeline, "s1")["frames"] == 30 + 8 + 30 + 8


def test_over_tolerance_fails_naming_the_shot(plan: Plan, project: Assets) -> None:
    write_wav(project.root / "voice/l3.wav", tone(5.0))
    with pytest.raises(TimingError) as err:
        build(plan, project)
    assert err.value.problems == [
        "shot 's3': the voice makes the reel 14.27 s against the plan's 12 s, "
        "beyond the 15% tolerance"
    ]
    assert build(plan, project, tolerance=0.25)["retimed"][0]["shot_id"] == "s3"


def test_tolerance_from_the_plan_style(tmp_path: Path) -> None:
    styles = tmp_path / "knowledge" / "styles"
    styles.mkdir(parents=True)
    (styles / "slow.yaml").write_text(
        "rules:\n  fit:\n    primitive: total_length\n    params: {tolerance: 0.3}\n",
        encoding="utf-8",
    )
    (styles / "plain.yaml").write_text("rules: {}\n", encoding="utf-8")
    assert timing.style_tolerance("slow", tmp_path) == 0.3
    assert timing.style_tolerance("plain", tmp_path) == timing.TOLERANCE
    assert timing.style_tolerance("missing", tmp_path) == timing.TOLERANCE


def test_mouth_levels_match_a_known_tone() -> None:
    samples = [0] * (10 * STEP) + tone(10 / FPS, 0.4) + tone(10 / FPS, 0.8)
    audio = timing.Audio(rate=RATE, samples=array("h", samples))
    assert timing.mouth_from_audio(audio, 32, FPS) == "0" * 10 + "1" * 10 + "2" * 10 + "00"


def test_mouth_levels_in_the_timeline(plan: Plan, project: Assets) -> None:
    write_wav(project.root / "voice/l1.wav", [0] * (15 * STEP) + tone(0.5))
    mouth = shot(build(plan, project), "s1")["lines"][0]["mouth"]
    assert mouth == "0" * 15 + "2" * 15


def test_supplied_mouth_levels_win(plan: Plan, project: Assets) -> None:
    project.by_id("voice")["l1"]["mouth"] = {"fps": 15, "levels": "012"}
    mouth = shot(build(plan, project), "s1")["lines"][0]["mouth"]
    assert mouth == "001122" + "0" * 24


def test_unreadable_audio_names_shot_and_line(plan: Plan, project: Assets) -> None:
    write_wav(project.root / "voice/l2.wav", [0] * 100, width=1)
    (project.root / "voice/l3.wav").write_bytes(b"not a wav")
    with pytest.raises(TimingError) as err:
        build(plan, project)
    assert err.value.problems[0] == "shot 's2': line 'l2': voice/l2.wav: expected 16-bit PCM"
    assert err.value.problems[1].startswith("shot 's3': line 'l3': voice/l3.wav: not a readable")


def test_profile_by_name_or_aspect(plan: Plan, project: Assets) -> None:
    project.doc["profiles"]["slow"] = {"aspect": "9:16", "width": 540, "height": 960, "fps": 24}
    assert build(plan, project)["profile"] == "short"
    assert build(plan, project, profile="slow")["frames"] == 12 * 24
    with pytest.raises(TimingError, match="profile 'nope'"):
        build(plan, project, profile="nope")


def test_lines_carry_their_pose(plan: Plan, project: Assets) -> None:
    next(v for v in project.doc["voice"] if v["id"] == "l3")["pose"] = "shrug"
    timeline = build(plan, project)
    assert shot(timeline, "s1")["lines"][0]["pose"] == "talking"
    assert shot(timeline, "s3")["lines"][0]["pose"] == "shrug"


def plan_shot(plan: Plan, shot_id: str) -> dict[str, Any]:
    found: dict[str, Any] = next(s for s in plan.doc["shots"] if s["id"] == shot_id)
    return found


def test_a_sound_that_is_not_an_id_is_a_problem_not_a_key_error(
    plan: Plan, project: Assets
) -> None:
    """T24: Hivewood 025 died here on ``KeyError: ''``."""
    plan_shot(plan, "s1")["sound"] = "тріск полум'я"
    with pytest.raises(TimingError) as err:
        build(plan, project)
    [problem] = err.value.problems
    assert problem.startswith("shot 's1': sound: \"тріск полум'я\" is not a sound id;")


def test_a_latin_text_not_in_the_assets_is_named(plan: Plan, project: Assets) -> None:
    plan_shot(plan, "s1")["sound"] = "door creak"
    with pytest.raises(TimingError) as err:
        build(plan, project)
    assert "names sound 'door-creak', not in the assets" in err.value.problems[0]


def test_sounds_not_required_keeps_the_shot_and_its_length(plan: Plan, project: Assets) -> None:
    plan_shot(plan, "s1")["sound"] = "тріск полум'я"
    timeline = build(plan, project, sounds_required=False)
    assert "sound" not in shot(timeline, "s1")
    assert timeline["frames"] == 12 * FPS
