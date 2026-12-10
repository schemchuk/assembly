"""G06: the music bed, its ducking, and the fallbacks of generated sounds at render time.

The envelope is a pure function of the timeline and is tested without the engine. The
renders use a copy of `samples/` whose voice and sound files are digital silence, so the
output's audio is the bed alone and its level can be measured; they run only when the engine
is installed. Nothing here reaches the network or needs a key (spec AC 11, 14, 16).
"""

import hashlib
import json
import math
import shutil
import struct
import subprocess
import wave
from pathlib import Path
from typing import Any

import pytest
import yaml

from assembly import assets as assets_mod
from assembly import engine, lock, mix, record, timing
from assembly import plan as plan_mod
from assembly.cli import main

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
RATE = 48000
FPS = 30

needs_engine = pytest.mark.skipif(
    engine.not_ready() is not None, reason="engine not installed (assembly setup)"
)

GEN_RIGHTS = {
    "source": "elevenlabs",
    "licence": "ElevenLabs Starter terms",
    "commercial": True,
    "ai_generated": True,
}


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(lock.STATE_ENV, str(tmp_path / "state"))
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)  # a render never needs the key


# --- the envelope: a pure function of the timeline ---


def db(gain: float) -> float:
    return 20 * math.log10(gain)


def test_envelope_ducks_under_a_line_and_recovers_between() -> None:
    gains = mix.envelope(
        fps=FPS, start=0, frames=300, windows=[(100, 160)], gain_db=-18, duck_db=-10, fade_s=0
    )
    assert db(gains[20]) == pytest.approx(-18, abs=0.01)  # open: the bed's own level
    assert db(gains[130]) == pytest.approx(-28, abs=0.01)  # a further duck_db under the line
    assert db(gains[100]) == pytest.approx(-28, abs=0.01)  # fully down as the line starts
    assert db(gains[290]) == pytest.approx(-18, abs=0.01)  # back after the release
    # attack: down over 0.15 s before the line; release: up over 0.5 s after it
    assert -28 < db(gains[96]) < -18
    assert -28 < db(gains[170]) < -18
    assert db(gains[167]) == pytest.approx(-23, abs=0.5)  # about half-way through the release


def test_envelope_fades_the_ends_and_is_repeatable() -> None:
    args: dict[str, Any] = {"fps": FPS, "start": 0, "frames": 90, "windows": []}
    gains = mix.envelope(**args, fade_s=0.5)
    assert gains[0] == 0.0 and gains[-1] == pytest.approx(db_to_gain(-18) / 15, rel=0.01)
    assert gains[15] == pytest.approx(db_to_gain(-18), rel=0.01)
    assert gains == mix.envelope(**args, fade_s=0.5)
    assert all(g == round(g, 5) for g in gains)


def db_to_gain(value: float) -> float:
    return 10 ** (value / 20)


def test_overlapping_windows_never_duck_deeper_than_duck_db() -> None:
    gains = mix.envelope(
        fps=FPS, start=0, frames=200, windows=[(50, 90), (80, 120)], duck_db=-10, fade_s=0
    )
    assert min(gains) == pytest.approx(db_to_gain(-28), rel=1e-4)


# --- a project with a bed ---


def silence(path: Path, seconds: float) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"\0\0" * round(seconds * RATE))


def tone(path: Path, seconds: float) -> None:
    frames = (
        struct.pack("<h", round(12000 * math.sin(2 * math.pi * 220 * n / RATE)))
        for n in range(round(seconds * RATE))
    )
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(frames))


def write_generated(root: Path, rel: str, kind: str, name: str, credits: float) -> None:
    wav = root / f"{rel}.wav"
    side = {
        "contract": "gen/v1",
        "id": name,
        "kind": kind,
        "source": "elevenlabs",
        "model": "test-model",
        "prompt": f"a {name}",
        "parameters": {},
        "plan": "starter",
        "date": "2026-12-10T10:00:00+00:00",
        "credits": credits,
        "sha256": hashlib.sha256(wav.read_bytes()).hexdigest(),
        "licence": "ElevenLabs Starter terms",
        "commercial": True,
        "ai_generated": True,
    }
    (root / f"{rel}.gen.json").write_text(json.dumps(side), encoding="utf-8")


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """The sample, silent, with a generated bed `bed`, a generated sound `thud` (falls back to
    `knock`), `thud` asked for by shot s1 and the bed falling back to `knock` too."""
    root = tmp_path / "project"
    shutil.copytree(SAMPLES, root)
    for wav in [*(root / "voice").glob("*.wav"), root / "sounds" / "knock.wav"]:
        silence(wav, 0.9)
    (root / "generated" / "music").mkdir(parents=True)
    (root / "generated" / "sfx").mkdir(parents=True)
    tone(root / "generated" / "music" / "bed.wav", 9.0)
    silence(root / "generated" / "sfx" / "thud.wav", 0.5)
    write_generated(root, "generated/music/bed", "music", "bed", 120)
    write_generated(root, "generated/sfx/thud", "sound", "thud", 15.5)

    path = root / "assets.yaml"
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    doc["contract"] = "assets/v1.4"
    doc["sounds"].append(
        {"id": "thud", "audio": "generated/sfx/thud.wav", "fallback": "knock", **GEN_RIGHTS}
    )
    doc["music"] = [
        {
            "id": "bed",
            "audio": "generated/music/bed.wav",
            "gain_db": -12,
            "duck_db": -12,
            "fade_s": 0.5,
            "fallback": "knock",
            **GEN_RIGHTS,
        }
    ]
    path.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")

    plan = json.loads((root / "plan.json").read_text(encoding="utf-8"))
    plan["shots"][0]["sound"] = "thud"
    (root / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    return root


def render(project: Path, capsys: pytest.CaptureFixture[str]) -> tuple[dict[str, Any], Path]:
    out = project / "out" / "reel.mp4"
    code = main(
        [
            "render",
            str(project / "plan.json"),
            str(project / "assets.yaml"),
            "-o",
            str(out),
            "--json",
        ]
    )
    found = json.loads(capsys.readouterr().out)
    assert code == 0, found["failures"]
    return found, out


def durations(video: Path) -> dict[str, float]:
    out = subprocess.run(
        [str(engine.remotion_bin()), "ffprobe", "-v", "error", "-show_entries",
         "stream=codec_type,duration", "-of", "json", str(video)],
        check=True, capture_output=True, text=True,
    ).stdout  # fmt: skip
    return {s["codec_type"]: float(s["duration"]) for s in json.loads(out)["streams"]}


def samples_of(video: Path) -> list[int]:
    """The video's audio as mono 16-bit samples (the bundled ffmpeg has the WAV muxer only)."""
    wav = video.with_suffix(".decoded.wav")
    subprocess.run(
        [str(engine.remotion_bin()), "ffmpeg", "-v", "error", "-y", "-i", str(video), "-map",
         "0:a", "-ac", "1", "-ar", str(RATE), "-c:a", "pcm_s16le", str(wav)],
        check=True, capture_output=True,
    )  # fmt: skip
    return list(timing.read_wav(wav).samples)


def level_db(samples: list[int], start_s: float, end_s: float) -> float:
    part = samples[round(start_s * RATE) : round(end_s * RATE)]
    return 20 * math.log10(math.sqrt(sum(x * x for x in part) / len(part)))


@needs_engine
def test_render_with_a_bed(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    first, out = render(project, capsys)
    video = out.read_bytes()

    # T10 holds with a bed: the same plan and assets, the same bytes and record.
    second, out = render(project, capsys)
    assert out.read_bytes() == video
    assert record.stable(second) == record.stable(first)

    # The audio is as long as the video.
    lengths = durations(out)
    assert lengths["audio"] == pytest.approx(lengths["video"], abs=0.05)

    # The bed is quieter under a voice line than between lines, by about duck_db.
    found_plan = plan_mod.load(project / "plan.json")
    line = timing.build(found_plan, assets_mod.load(project / "assets.yaml"))
    windows = [(s / FPS, e / FPS) for s, e in mix.voice_windows(line)]
    (start, end), (gap_start, gap_end) = windows[1], (0.6, 1.2)  # s3's line; s1, before any
    audio = samples_of(out)
    under = level_db(audio, start + 0.2, end - 0.1)
    between = level_db(audio, gap_start, gap_end)
    assert between - under == pytest.approx(12, abs=1.5)

    # The record lists the generated files used, with their credits.
    assert first["fallbacks"] == []
    assert [(g["kind"], g["id"]) for g in first["generated"]] == [
        ("sound", "thud"),
        ("music", "bed"),
    ]
    assert first["cost_credits"] == 135.5
    assert first["contract"] == "render/v1.2" and first["cost_eur"] == 0
    assert {a["kind"] for a in first["generated"]} <= {"sound", "music"}
    assert all(g["sha256"] and g["plan"] == "starter" and g["model"] for g in first["generated"])


@needs_engine
def test_missing_generated_files_fall_back_and_the_render_succeeds(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    for rel in ("generated/music/bed", "generated/sfx/thud"):
        (project / f"{rel}.wav").unlink()
        (project / f"{rel}.gen.json").unlink()
    found, out = render(project, capsys)
    assert out.is_file() and found["status"] == "ok" and found["release_blocked"] is False
    assert found["fallbacks"] == [
        {
            "kind": "sound",
            "id": "thud",
            "fallback": "knock",
            "reason": "file 'generated/sfx/thud.wav' not found",
        },
        {
            "kind": "music",
            "id": "bed",
            "fallback": "knock",
            "reason": "file 'generated/music/bed.wav' not found",
        },
    ]
    assert found["generated"] == [] and found["cost_credits"] == 0
    assert record.read(out) == found
    lengths = durations(out)
    assert lengths["audio"] == pytest.approx(lengths["video"], abs=0.05)


@needs_engine
def test_missing_generated_files_without_fallback_mean_no_sound_and_no_music(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = project / "assets.yaml"
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    del doc["music"][0]["fallback"]
    del doc["sounds"][1]["fallback"]
    path.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
    for rel in ("generated/music/bed", "generated/sfx/thud"):
        (project / f"{rel}.wav").unlink()
    found, out = render(project, capsys)
    assert [(f["id"], f["fallback"]) for f in found["fallbacks"]] == [("thud", None), ("bed", None)]
    assert found["status"] == "ok" and out.is_file()


def test_apply_names_the_fallback_chain_and_keeps_shots_in_step(project: Path) -> None:
    found_plan = plan_mod.load(project / "plan.json")
    found_assets = assets_mod.load(project / "assets.yaml")
    line = timing.build(found_plan, found_assets)
    (project / "generated/sfx/thud.wav").unlink()
    line["frames"], first = line["frames"], line["shots"][0]
    assert first["sound"]["id"] == "thud"
    mixed = mix.apply(line, found_assets)
    assert first["sound"] == {"id": "knock", "audio": "sounds/knock.wav", "start": 0}
    assert [c["id"] for c in line["audio"] if c["kind"] == "sound"] == ["knock"]
    assert [f["id"] for f in mixed.fallbacks] == ["thud"]
    assert [g["id"] for g in mixed.generated] == ["bed"] and mixed.credits == 120
    assert (
        line["music"]["frames"] == line["frames"] and len(line["music"]["gains"]) == line["frames"]
    )


def test_check_warns_about_missing_generated_files_and_still_passes(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (project / "generated/sfx/thud.wav").unlink()
    (project / "generated/music/bed.wav").unlink()
    code = main(["check", str(project / "plan.json"), str(project / "assets.yaml")])
    seen = capsys.readouterr()
    assert code == 0 and seen.out.startswith("ok: plan")
    assert (
        "warning: shot 's1': sound 'thud': file 'generated/sfx/thud.wav' not found; "
        "the render plays 'knock' instead"
    ) in seen.err
    assert (
        "warning: music 'bed': file 'generated/music/bed.wav' not found; the render plays 'knock'"
        in seen.err
    )


def test_a_missing_ordinary_file_is_still_refused(project: Path) -> None:
    (project / "sounds/knock.wav").unlink()
    with pytest.raises(assets_mod.AssetsError, match="file 'sounds/knock.wav' not found"):
        assets_mod.load(project / "assets.yaml")
