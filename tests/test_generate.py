"""Generation core (G03): fixtures replay, WAV and sidecar come out valid, no key means no
action, the key never shows, and nothing in a test reaches the network."""

import json
import subprocess
import wave
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from assembly import generate, sidecar
from assembly.generate import (
    ElevenLabsGenerator,
    FixtureGenerator,
    GenerationError,
    Made,
    RecordingGenerator,
)
from conftest import NetworkBlocked

PROBE = "probe-value-0123456789"


def tone_mp3() -> bytes:
    """A short real mp3, made with the same ffmpeg the code under test uses."""
    out = subprocess.run(
        [*generate.ffmpeg_command(), "-v", "error", "-f", "lavfi", "-i", "sine=d=0.3",
         "-f", "mp3", "-"],
        capture_output=True, check=True,
    )  # fmt: skip
    return out.stdout


class FakeClient:
    """Stands in for the SDK client: counts credits like the subscription does."""

    def __init__(self, fail_with: str | None = None) -> None:
        self.used = 100
        self.fail_with = fail_with
        self.audio = tone_mp3()
        self.user = SimpleNamespace(subscription=SimpleNamespace(get=self.subscription))
        self.text_to_sound_effects = SimpleNamespace(convert=self.convert)
        self.music = SimpleNamespace(compose=self.compose)
        self.calls: list[dict[str, Any]] = []

    def subscription(self) -> Any:
        return SimpleNamespace(character_count=self.used, tier="starter")

    def convert(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if self.fail_with:
            raise RuntimeError(self.fail_with)
        self.used += 40
        return iter([self.audio[:100], self.audio[100:]])

    def compose(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        self.used += 600
        return iter([self.audio])


def test_sound_call_uses_the_models_and_counts_credits() -> None:
    client = FakeClient()
    made = ElevenLabsGenerator(PROBE, client).sound("a soft thud", duration_s=1.0, loop=False)
    assert client.calls == [
        {
            "text": "a soft thud",
            "model_id": "eleven_text_to_sound_v3",
            "output_format": "mp3_44100_128",
            "loop": False,
            "duration_seconds": 1.0,
        }
    ]
    assert (made.credits, made.plan, made.model) == (40, "starter", "eleven_text_to_sound_v3")
    assert made.licence == "ElevenLabs starter plan terms (commercial use)"
    assert made.parameters == {"duration_s": 1.0, "loop": False}


def test_music_call_is_instrumental_and_names_its_length() -> None:
    client = FakeClient()
    made = ElevenLabsGenerator(PROBE, client).music("calm folk", length_ms=20000, instrumental=True)
    assert client.calls[0]["force_instrumental"] is True
    assert client.calls[0]["music_length_ms"] == 20000
    assert client.calls[0]["model_id"] == "music_v2_5"
    assert made.credits == 600


def test_free_plan_is_refused() -> None:
    with pytest.raises(GenerationError, match="free plan"):
        generate.licence_for("free")


def test_fixtures_replay_into_a_valid_wav_and_sidecar(tmp_path: Path) -> None:
    fixtures = tmp_path / "fixtures"
    recorder = RecordingGenerator(ElevenLabsGenerator(PROBE, FakeClient()), fixtures)
    recorder.sound("a soft thud", duration_s=1.0, loop=False)
    replay = FixtureGenerator(fixtures).sound("a soft thud", duration_s=1.0, loop=False)

    wav = tmp_path / "generated" / "sfx" / "thud.wav"
    side = generate.save(replay, kind="sound", asset_id="thud", prompt="a soft thud", wav_path=wav)

    with wave.open(str(wav)) as handle:
        assert handle.getsampwidth() == 2 and handle.getnframes() > 0
    assert side == tmp_path / "generated" / "sfx" / "thud.gen.json"
    assert list(sidecar.problems("sound 'thud'", wav)) == []
    doc = json.loads(side.read_text(encoding="utf-8"))
    assert (doc["source"], doc["credits"], doc["ai_generated"], doc["commercial"]) == (
        "elevenlabs", 40, True, True,
    )  # fmt: skip
    assert doc["sha256"] == sidecar.sha256_file(wav)
    assert doc["parameters"] == {"duration_s": 1.0, "loop": False}


def test_a_request_never_recorded_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(GenerationError, match="no recorded fixture"):
        FixtureGenerator(tmp_path).sound("never asked", duration_s=None, loop=False)


def test_raw_pcm_is_wrapped_as_16_bit_wav(tmp_path: Path) -> None:
    made = Made(b"\x00\x01" * 2205, "pcm_22050", "m", 0, "starter", "l")
    wav = tmp_path / "pcm.wav"
    generate.save(made, kind="sound", asset_id="pcm", prompt="p", wav_path=wav)
    with wave.open(str(wav)) as handle:
        assert (handle.getsampwidth(), handle.getframerate(), handle.getnframes()) == (
            2,
            22050,
            2205,
        )


def test_undecodable_audio_writes_nothing(tmp_path: Path) -> None:
    made = Made(b"not audio at all", "mp3_44100_128", "m", 0, "starter", "l")
    with pytest.raises(GenerationError, match="could not decode"):
        generate.save(
            made, kind="sound", asset_id="x", prompt="p", wav_path=tmp_path / "g" / "x.wav"
        )
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == []


def test_no_env_file_means_a_clear_error_and_nothing_done(tmp_path: Path) -> None:
    with pytest.raises(GenerationError, match=r"no .*\.env.*nothing was done"):
        generate.read_key(tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_env_without_the_key_is_an_error(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text("OTHER=1\nELEVENLABS_API_KEY=\n", encoding="utf-8")
    with pytest.raises(GenerationError, match="has no ELEVENLABS_API_KEY"):
        generate.read_key(tmp_path)


def test_key_comes_from_env_file_only(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ELEVENLABS_API_KEY", "from-the-process-environment")
    (tmp_path / ".env").write_text(
        f"A=1\nexport ELEVENLABS_API_KEY = '{PROBE}'\n", encoding="utf-8"
    )
    assert generate.read_key(tmp_path) == PROBE
    (tmp_path / ".env").write_text("A=1\n", encoding="utf-8")
    with pytest.raises(GenerationError):
        generate.read_key(tmp_path)


def test_key_never_appears_in_an_error(tmp_path: Path) -> None:
    client = FakeClient(fail_with=f"401 for key {PROBE} on xi-api-key: {PROBE}")
    with pytest.raises(GenerationError) as exc:
        ElevenLabsGenerator(PROBE, client).sound("x", duration_s=None, loop=False)
    assert PROBE not in str(exc.value) and PROBE not in repr(exc.value)
    assert exc.value.__cause__ is None and exc.value.__suppress_context__


def test_key_never_appears_in_written_files(tmp_path: Path) -> None:
    made = ElevenLabsGenerator(PROBE, FakeClient()).sound("x", duration_s=0.5, loop=True)
    generate.save(made, kind="sound", asset_id="x", prompt="x", wav_path=tmp_path / "x.wav")
    for path in tmp_path.rglob("*"):
        assert PROBE.encode() not in path.read_bytes()


def test_the_real_client_cannot_reach_the_network_in_a_test() -> None:
    with pytest.raises(NetworkBlocked):
        ElevenLabsGenerator(PROBE).sound("x", duration_s=None, loop=False)


def test_sidecar_writer_refuses_a_wrong_hash(tmp_path: Path) -> None:
    wav = tmp_path / "a.wav"
    wav.write_bytes(b"RIFF")
    doc = {
        "contract": "gen/v1", "id": "a", "kind": "sound", "source": "elevenlabs", "model": "m",
        "prompt": "p", "parameters": {}, "plan": "starter", "date": "2026-12-10T10:00:00+00:00",
        "credits": 1, "sha256": "0" * 64, "licence": "l", "commercial": True,
        "ai_generated": True,
    }  # fmt: skip
    with pytest.raises(ValueError, match="differs from the audio file"):
        sidecar.write(wav, doc)
    assert not sidecar.path_for(wav).exists()


REAL = Path(__file__).resolve().parent / "fixtures" / "elevenlabs"


@pytest.mark.parametrize(
    ("kind", "prompt", "params", "model"),
    [
        (
            "sound",
            "a soft wooden knock",
            {"duration_s": 1.0, "loop": False},
            "eleven_text_to_sound_v3",
        ),
        (
            "sound",
            "gentle wind in leaves",
            {"duration_s": 2.0, "loop": True},
            "eleven_text_to_sound_v3",
        ),
        ("music", "calm folk bed, slow", {"length_ms": 3000, "instrumental": True}, "music_v2_5"),
    ],
)
def test_recorded_real_answers_become_valid_wav_and_sidecar(
    tmp_path: Path, kind: str, prompt: str, params: dict[str, Any], model: str
) -> None:
    replay = FixtureGenerator(REAL)
    made = replay.sound(prompt, **params) if kind == "sound" else replay.music(prompt, **params)
    assert (made.model, made.plan) == (model, "starter")
    wav = tmp_path / "out.wav"
    generate.save(made, kind=kind, asset_id="out", prompt=prompt, wav_path=wav)
    with wave.open(str(wav)) as handle:
        assert handle.getsampwidth() == 2 and handle.getnframes() > 0
    assert list(sidecar.problems(kind, wav)) == []


def test_the_key_is_in_no_fixture() -> None:
    env = Path(__file__).resolve().parent.parent / ".env"
    if not env.is_file():
        pytest.skip("no local .env to compare with")
    key = generate.read_key(env.parent)
    for path in REAL.iterdir():
        assert key.encode() not in path.read_bytes(), path.name
