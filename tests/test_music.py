"""`assembly music` (G05): the bed is as long as the timeline, one call per id, reuse without
a call or a key, a changed request refuses, a failure leaves nothing."""

import json
import shutil
from pathlib import Path
from typing import Any

import pytest
import yaml

from assembly import assets, cli, generate, music, sidecar, timing
from assembly.generate import FixtureGenerator, GenerationError, Generator, Made

FIXTURES = Path(__file__).parent / "fixtures" / "elevenlabs"
SAMPLES = Path(__file__).resolve().parents[1] / "samples"
BRIEF = "calm folk bed, slow"
SAMPLE_MS = 9000  # the sample plan's timeline


class Counting:
    """Answers with PCM of the asked length plus a few ms of padding, as an mp3 decode does."""

    def __init__(self, extra_ms: int = 25) -> None:
        self.calls = 0
        self.extra_ms = extra_ms

    def sound(self, prompt: str, *, duration_s: float | None, loop: bool) -> Made:
        raise AssertionError("music never asks for a sound")

    def music(self, prompt: str, *, length_ms: int, instrumental: bool) -> Made:
        self.calls += 1
        samples = (length_ms + self.extra_ms) * 44100 // 1000
        return Made(
            b"\x00\x00" * samples,
            "pcm_44100",
            generate.MUSIC_MODEL,
            0.0,
            "starter",
            generate.licence_for("starter"),
            {"length_ms": length_ms, "instrumental": instrumental},
        )


class Failing:
    def sound(self, prompt: str, *, duration_s: float | None, loop: bool) -> Made:
        raise AssertionError

    def music(self, prompt: str, *, length_ms: int, instrumental: bool) -> Made:
        raise GenerationError("ElevenLabs call failed: boom")


REQUEST = music.Request("bed", BRIEF, SAMPLE_MS)


def files(root: Path) -> list[str]:
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())


@pytest.fixture
def project(tmp_path: Path) -> Path:
    shutil.copytree(SAMPLES, tmp_path / "project")
    return tmp_path / "project"


def test_length_is_the_timelines(project: Path) -> None:
    assert music.timeline_length_ms(project / "plan.json", project / "assets.yaml") == SAMPLE_MS


def test_bed_length_equals_the_timeline_within_a_frame(tmp_path: Path) -> None:
    music.make(tmp_path, REQUEST, generator=lambda: Counting())
    wav = timing.read_wav(music.wav_path(tmp_path, "bed"))
    assert abs(wav.seconds - SAMPLE_MS / 1000) < 1 / 24


def test_brief_and_length_are_in_the_sidecar(tmp_path: Path) -> None:
    music.make(tmp_path, REQUEST, generator=lambda: Counting())
    doc = json.loads(sidecar.path_for(music.wav_path(tmp_path, "bed")).read_text("utf-8"))
    assert doc["kind"] == "music" and doc["prompt"] == BRIEF
    assert doc["parameters"] == {"length_ms": SAMPLE_MS, "instrumental": True}
    assert doc["ai_generated"] is True
    assert list(sidecar.problems("music", music.wav_path(tmp_path, "bed"))) == []


def test_same_id_and_brief_reuse_with_no_call_and_no_key(tmp_path: Path) -> None:
    gen = Counting()
    first = music.make(tmp_path, REQUEST, generator=lambda: gen)

    def no_key() -> Generator:
        raise AssertionError("a reused bed must not read the key")

    second = music.make(tmp_path, REQUEST, generator=no_key)
    assert gen.calls == 1 and (first.reused, second.reused) == (False, True)
    assert first.entry == second.entry


def test_changed_brief_or_length_refuses_without_force(tmp_path: Path) -> None:
    gen = Counting()
    music.make(tmp_path, REQUEST, generator=lambda: gen)
    for other in (
        music.Request("bed", "fast drums", SAMPLE_MS),
        music.Request("bed", BRIEF, SAMPLE_MS + 1000),
        music.Request("bed", BRIEF, SAMPLE_MS, instrumental=False),
    ):
        with pytest.raises(music.MusicError, match="--force"):
            music.make(tmp_path, other, generator=lambda: gen)
    assert gen.calls == 1
    again = music.make(
        tmp_path, music.Request("bed", "fast drums", SAMPLE_MS), force=True, generator=lambda: gen
    )
    assert gen.calls == 2 and not again.reused


def test_a_length_over_the_api_limit_makes_no_call_and_says_why(tmp_path: Path) -> None:
    gen = Counting()
    out = music.make(tmp_path, music.Request("bed", BRIEF, 601_000), generator=lambda: gen)
    assert out.no_call is not None and "longest bed" in out.no_call
    assert gen.calls == 0 and files(tmp_path) == []


def test_a_length_under_the_api_minimum_makes_no_call(tmp_path: Path) -> None:
    out = music.make(tmp_path, music.Request("bed", BRIEF, 2_000), generator=lambda: Counting())
    assert out.no_call is not None and "shortest bed" in out.no_call


def test_generation_error_writes_nothing_and_falls_back(tmp_path: Path) -> None:
    out = music.make(tmp_path, REQUEST, generator=lambda: Failing())
    assert out.no_call is not None and "boom" in out.no_call
    assert files(tmp_path) == []


def test_a_wav_without_its_sidecar_is_not_overwritten(tmp_path: Path) -> None:
    wav = music.wav_path(tmp_path, "bed")
    wav.parent.mkdir(parents=True)
    wav.write_bytes(b"someone's own file")
    with pytest.raises(music.MusicError, match="--force"):
        music.make(tmp_path, REQUEST, generator=lambda: Counting())
    assert wav.read_bytes() == b"someone's own file"


def test_fixture_bed_is_cut_to_the_asked_length(tmp_path: Path) -> None:
    request = music.Request("bed", BRIEF, 3000)
    music.make(tmp_path, request, generator=lambda: FixtureGenerator(FIXTURES))
    wav = timing.read_wav(music.wav_path(tmp_path, "bed"))
    assert abs(wav.seconds - 3.0) < 1 / 24


def test_the_printed_entry_loads_as_an_asset(project: Path) -> None:
    out = music.make(project, REQUEST, generator=lambda: Counting())
    doc = yaml.safe_load((project / "assets.yaml").read_text(encoding="utf-8"))
    doc["music"] = [out.entry]
    (project / "mine.yaml").write_text(yaml.safe_dump(doc), encoding="utf-8")
    assert assets.load(project / "mine.yaml") is not None
    assert out.entry["audio"] == "generated/music/bed.wav" and out.entry["ai_generated"] is True


def run_cli(monkeypatch: pytest.MonkeyPatch, project: Path, gen: Any, *args: str) -> int:
    monkeypatch.setattr(generate, "default_generator", lambda folder: gen)
    return cli.main(
        [
            "music",
            "--plan",
            str(project / "plan.json"),
            "--assets",
            str(project / "assets.yaml"),
            *args,
        ]
    )


def test_cli_prints_the_entry_and_reuses(
    monkeypatch: pytest.MonkeyPatch, project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    gen = Counting()
    assert run_cli(monkeypatch, project, gen, "--brief", BRIEF) == 0
    entry = yaml.safe_load(capsys.readouterr().out)["music"][0]
    assert entry["id"] == "bed" and entry["ai_generated"] is True
    assert run_cli(monkeypatch, project, gen, "--brief", BRIEF) == 0
    assert gen.calls == 1 and "reused" in capsys.readouterr().err


def test_cli_api_failure_exits_zero_with_no_music(
    monkeypatch: pytest.MonkeyPatch, project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run_cli(monkeypatch, project, Failing(), "--brief", BRIEF) == 0
    captured = capsys.readouterr()
    assert "boom" in captured.err and "no music" in captured.err
    assert yaml.safe_load(captured.out)["music"][0]["id"] == "bed"
    assert not (project / "generated").exists()


def test_cli_a_wrong_command_line_still_exits_non_zero(
    monkeypatch: pytest.MonkeyPatch, project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run_cli(monkeypatch, project, Failing(), "--brief", BRIEF, "--id", "Bad Id") == 1
    assert "lower case" in capsys.readouterr().err


def with_a_cyrillic_sound(project: Path) -> None:
    """T24, Hivewood 025: a shot's sound is what is heard, not a sound id."""
    plan = json.loads((project / "plan.json").read_text(encoding="utf-8"))
    plan["shots"][0]["sound"] = "тріск полум'я"
    (project / "plan.json").write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")


def test_one_shots_sound_does_not_stop_the_bed(project: Path) -> None:
    with_a_cyrillic_sound(project)
    assert music.timeline_length_ms(project / "plan.json", project / "assets.yaml") == SAMPLE_MS


def test_cli_makes_the_bed_despite_a_sound_that_is_not_an_id(
    monkeypatch: pytest.MonkeyPatch, project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with_a_cyrillic_sound(project)
    gen = Counting()
    assert run_cli(monkeypatch, project, gen, "--brief", BRIEF) == 0
    assert gen.calls == 1
    assert "Traceback" not in capsys.readouterr().err
