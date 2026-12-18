"""`assembly sfx` (G04): one call per id, reuse without a call or a key, a changed request
refuses, a failure leaves nothing, and the made sound loads and reads like any asset."""

import shutil
from pathlib import Path
from typing import Any

import pytest
import yaml

from assembly import assets, cli, generate, sfx, sidecar, timing
from assembly.generate import FixtureGenerator, GenerationError, Generator, Made

FIXTURES = Path(__file__).parent / "fixtures" / "elevenlabs"
SAMPLES = Path(__file__).resolve().parents[1] / "samples"
KNOCK = sfx.Request("wooden-knock", "a soft wooden knock", 1.0)


class Counting:
    """Replays the recorded fixtures and counts the calls."""

    def __init__(self) -> None:
        self.inner = FixtureGenerator(FIXTURES)
        self.calls = 0

    def sound(self, prompt: str, *, duration_s: float | None, loop: bool) -> Made:
        self.calls += 1
        return self.inner.sound(prompt, duration_s=duration_s, loop=loop)

    def music(self, prompt: str, *, length_ms: int, instrumental: bool) -> Made:
        raise AssertionError("sfx never asks for music")


class Failing:
    def sound(self, prompt: str, *, duration_s: float | None, loop: bool) -> Made:
        raise GenerationError("ElevenLabs call failed: boom")

    def music(self, prompt: str, *, length_ms: int, instrumental: bool) -> Made:
        raise AssertionError


def files(root: Path) -> list[str]:
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())


def test_second_run_makes_no_call(tmp_path: Path) -> None:
    gen = Counting()
    first = sfx.make(tmp_path, KNOCK, generator=lambda: gen)
    second = sfx.make(tmp_path, KNOCK, generator=lambda: gen)
    assert gen.calls == 1
    assert (first.reused, second.reused) == (False, True)
    assert first.entry == second.entry


def test_reuse_needs_no_key(tmp_path: Path) -> None:
    sfx.make(tmp_path, KNOCK, generator=lambda: Counting())

    def no_key() -> Generator:
        raise AssertionError("a reused sound must not read the key")

    assert sfx.make(tmp_path, KNOCK, generator=no_key).reused


def test_changed_prompt_or_parameters_refuse_without_force(tmp_path: Path) -> None:
    gen = Counting()
    sfx.make(tmp_path, KNOCK, generator=lambda: gen)
    for other in (
        sfx.Request(KNOCK.id, "a heavy door slam", 1.0),
        sfx.Request(KNOCK.id, KNOCK.prompt, 2.0),
        sfx.Request(KNOCK.id, KNOCK.prompt, 1.0, loop=True),
    ):
        with pytest.raises(sfx.SfxError, match="--force"):
            sfx.make(tmp_path, other, generator=lambda: gen)
    assert gen.calls == 1


def test_force_makes_it_again(tmp_path: Path) -> None:
    gen = Counting()
    sfx.make(tmp_path, KNOCK, generator=lambda: gen)
    again = sfx.make(tmp_path, KNOCK, force=True, generator=lambda: gen)
    assert gen.calls == 2 and not again.reused


def test_wav_is_16_bit_pcm_the_timing_stage_reads(tmp_path: Path) -> None:
    sfx.make(tmp_path, KNOCK, generator=lambda: Counting())
    wav = sfx.wav_path(tmp_path, KNOCK.id)
    assert timing.read_wav(wav).samples is not None
    assert list(sidecar.problems("sound", wav)) == []


def test_generation_error_writes_nothing_and_falls_back(tmp_path: Path) -> None:
    out = sfx.make(tmp_path, KNOCK, generator=lambda: Failing())
    assert out.no_call is not None and "boom" in out.no_call and not out.reused
    assert files(tmp_path) == []


def test_failed_force_keeps_the_old_sound(tmp_path: Path) -> None:
    sfx.make(tmp_path, KNOCK, generator=lambda: Counting())
    before = files(tmp_path)
    assert sfx.make(tmp_path, KNOCK, force=True, generator=lambda: Failing()).no_call
    assert files(tmp_path) == before
    assert sfx.make(tmp_path, KNOCK, generator=lambda: Failing()).reused


def test_a_wav_without_its_sidecar_is_not_overwritten(tmp_path: Path) -> None:
    wav = sfx.wav_path(tmp_path, KNOCK.id)
    wav.parent.mkdir(parents=True)
    wav.write_bytes(b"someone's own file")
    with pytest.raises(sfx.SfxError, match="--force"):
        sfx.make(tmp_path, KNOCK, generator=lambda: Counting())
    assert wav.read_bytes() == b"someone's own file"


@pytest.mark.parametrize("bad", ["Door", "a b", "-x", "x_", ""])
def test_bad_ids_are_refused(tmp_path: Path, bad: str) -> None:
    with pytest.raises(sfx.SfxError):
        sfx.make(tmp_path, sfx.Request(bad, "p"), generator=lambda: Counting())


@pytest.mark.parametrize("duration", [0.1, 31.0])
def test_duration_outside_the_api_range_is_refused(tmp_path: Path, duration: float) -> None:
    with pytest.raises(sfx.SfxError, match="outside"):
        sfx.make(tmp_path, sfx.Request("x", "p", duration), generator=lambda: Counting())


def test_the_printed_entry_loads_as_an_asset(tmp_path: Path) -> None:
    shutil.copytree(SAMPLES, tmp_path / "project")
    root = tmp_path / "project"
    out = sfx.make(root, KNOCK, generator=lambda: Counting())
    doc = yaml.safe_load((root / "assets.yaml").read_text(encoding="utf-8"))
    doc["sounds"].append(out.entry)
    (root / "mine.yaml").write_text(yaml.safe_dump(doc), encoding="utf-8")
    loaded = assets.load(root / "mine.yaml")
    assert loaded is not None
    assert (
        out.entry["ai_generated"] is True and out.entry["audio"] == "generated/sfx/wooden-knock.wav"
    )


def test_sound_list_makes_each_missing_sound_once(tmp_path: Path) -> None:
    listing = tmp_path / "sounds.yaml"
    listing.write_text(
        yaml.safe_dump(
            {"sounds": [{"id": "wooden-knock", "prompt": "a soft wooden knock", "duration": 1}]}
        ),
        encoding="utf-8",
    )
    gen = Counting()
    for request in sfx.read_list(listing):
        sfx.make(tmp_path, request, generator=lambda: gen)
    for request in sfx.read_list(listing):
        sfx.make(tmp_path, request, generator=lambda: gen)
    assert gen.calls == 1


@pytest.mark.parametrize(
    "body",
    [
        "nothing: 1",
        "sounds: []",
        "sounds: [{id: a}]",
        "sounds: [{id: a, prompt: p}, {id: a, prompt: q}]",
        "sounds: [{id: a, prompt: p, duration: fast}]",
        "sounds: [{id: a, prompt: p, loop: maybe}]",
    ],
)
def test_bad_sound_lists_are_refused(tmp_path: Path, body: str) -> None:
    listing = tmp_path / "s.yaml"
    listing.write_text(body, encoding="utf-8")
    with pytest.raises(sfx.SfxError):
        sfx.read_list(listing)


def run_cli(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, gen: Any, *args: str) -> int:
    monkeypatch.setattr(generate, "default_generator", lambda folder: gen)
    return cli.main(["sfx", *args, "--assets", str(tmp_path)])


def test_cli_prints_the_entry_and_reuses(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    gen = Counting()
    args = ("wooden-knock", "--prompt", "a soft wooden knock", "--duration", "1")
    assert run_cli(monkeypatch, tmp_path, gen, *args) == 0
    out = capsys.readouterr().out
    entry = yaml.safe_load(out)["sounds"][0]
    assert entry["id"] == "wooden-knock" and entry["ai_generated"] is True
    assert run_cli(monkeypatch, tmp_path, gen, *args) == 0
    assert gen.calls == 1
    assert "reused" in capsys.readouterr().err


def test_cli_api_failure_exits_zero_with_the_fallback_and_writes_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = run_cli(monkeypatch, tmp_path, Failing(), "x", "--prompt", "p", "--fallback", "knock")
    captured = capsys.readouterr()
    assert code == 0
    assert "boom" in captured.err and "'knock'" in captured.err
    assert yaml.safe_load(captured.out)["sounds"][0]["fallback"] == "knock"
    assert files(tmp_path) == []


def test_cli_without_a_key_does_nothing_and_falls_back(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["sfx", "x", "--prompt", "p", "--assets", str(tmp_path)]) == 0
    captured = capsys.readouterr()
    assert "no " in captured.err and "leaves the sound out" in captured.err
    assert "fallback" not in yaml.safe_load(captured.out)["sounds"][0]
    assert files(tmp_path) == []


def test_cli_list_goes_on_after_a_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    listing = tmp_path / "list.yaml"
    listing.write_text(
        "sounds:\n  - {id: wooden-knock, prompt: a soft wooden knock, duration: 1}\n"
        "  - {id: unknown, prompt: never recorded}\n",
        encoding="utf-8",
    )
    code = run_cli(monkeypatch, tmp_path, Counting(), "--list", str(listing))
    captured = capsys.readouterr()
    assert code == 0
    found = yaml.safe_load(captured.out)["sounds"]
    assert [e["id"] for e in found] == ["wooden-knock", "unknown"]
    assert "unknown: not made" in captured.err
    assert sfx.wav_path(tmp_path, "wooden-knock").is_file()
    assert not sfx.wav_path(tmp_path, "unknown").exists()


def test_cli_asks_for_an_id_and_prompt(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["sfx", "x"]) == 1
    assert cli.main(["sfx", "x", "--prompt", "p", "--list", "f.yaml"]) == 1
