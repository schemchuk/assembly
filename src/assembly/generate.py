"""Generation core (ADR 011, 012): make a sound or a music bed, keep it as a WAV with its
sidecar. Only the generation commands use this; a render never does.

``Generator`` is the seam: ``ElevenLabsGenerator`` calls the API, ``FixtureGenerator`` replays
recorded answers (tests and CI never touch the network). The API key is read only from the
consumer's ``.env`` and never leaves this module: not into an exception, a sidecar or a log.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import wave
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

import yaml

from assembly import engine, sidecar

KEY_NAME = "ELEVENLABS_API_KEY"
SOUND_MODEL = "eleven_text_to_sound_v3"
MUSIC_MODEL = "music_v2_5"
# mp3 works on every paid plan; raw PCM is a higher plan's format. Either becomes 16-bit WAV.
FORMAT = "mp3_44100_128"
FFMPEG_TIMEOUT_S = 120
# The subscription counter lags behind a call: read it again until it moves, this long.
COUNTER_WAIT_S = 120.0
COUNTER_POLL_S = 5.0
CONTRACT = "gen/v1.1"
# The licence of an entry printed for a file not made (the fallback plays in its place).
PENDING_LICENCE = "ElevenLabs paid plan terms (commercial use)"


class GenerationError(Exception):
    """Generation failed or could not start; nothing was written."""


@dataclass(frozen=True)
class Made:
    """What one generation call returned, before it is turned into a WAV."""

    audio: bytes
    fmt: str  # the API's output format, e.g. mp3_44100_128 or pcm_44100
    model: str
    credits: float
    plan: str  # the account's plan when it was made
    licence: str
    parameters: dict[str, Any] = field(default_factory=dict)
    credits_measured: bool = False  # read from the account's counter, not estimated


class Generator(Protocol):
    def sound(self, prompt: str, *, duration_s: float | None, loop: bool) -> Made: ...

    def music(self, prompt: str, *, length_ms: int, instrumental: bool) -> Made: ...


def read_key(folder: Path) -> str:
    """The key from ``<folder>/.env`` (``ELEVENLABS_API_KEY=...``). The process environment
    is not read: a render's environment never carries it."""
    env = Path(folder) / ".env"
    try:
        lines = env.read_text(encoding="utf-8").splitlines()
    except OSError:
        raise GenerationError(f"no {env}: put {KEY_NAME}=... there, nothing was done") from None
    for line in lines:
        match = re.match(rf"^\s*(?:export\s+)?{KEY_NAME}\s*=\s*(.*?)\s*$", line)
        if match:
            key = match.group(1).strip("'\"")
            if key:
                return key
    raise GenerationError(f"{env} has no {KEY_NAME}, nothing was done")


def licence_for(tier: str) -> str:
    """Licence text from the account's plan. A free plan has no commercial use: refused."""
    if tier.strip().lower() in ("", "free"):
        raise GenerationError("the ElevenLabs free plan has no commercial licence; nothing made")
    return f"ElevenLabs {tier} plan terms (commercial use)"


class ElevenLabsGenerator:
    """The ElevenLabs API through the ``elevenlabs`` SDK. ``client``, ``sleep`` and ``clock``
    are for tests."""

    def __init__(
        self,
        key: str,
        client: Any = None,
        *,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._key = key
        self._sleep, self._clock = sleep, clock
        if client is None:
            from elevenlabs import ElevenLabs

            client = ElevenLabs(api_key=key)
        self._client = client

    def _scrub(self, text: str) -> str:
        return text.replace(self._key, "***")

    def _run(self, call: Any) -> tuple[bytes, float, bool, str]:
        """Run ``call``; return its bytes, the credits it used, whether they were measured
        and the account's plan. Credits are the rise of the subscription's counter; it lags,
        so it is read again for up to ``COUNTER_WAIT_S``. A counter that never moves gives
        0.0, unmeasured: the caller writes an estimate."""
        try:
            before = self._client.user.subscription.get()
            data = b"".join(call())
        except GenerationError:
            raise
        except Exception as err:
            raise GenerationError(
                self._scrub(f"ElevenLabs call failed: {type(err).__name__}: {err}")
            ) from None
        if not data:
            raise GenerationError("ElevenLabs returned no audio")
        start, tier = self._clock(), str(before.tier)
        while True:
            try:
                after = self._client.user.subscription.get()
            except Exception:  # the audio is here: a lost reading only loses the measure
                break
            tier = str(after.tier)
            rise = float(after.character_count) - float(before.character_count)
            if rise > 0:
                return data, rise, True, tier
            if self._clock() - start >= COUNTER_WAIT_S:
                break
            self._sleep(COUNTER_POLL_S)
        return data, 0.0, False, tier

    def sound(self, prompt: str, *, duration_s: float | None, loop: bool) -> Made:
        extra: dict[str, Any] = {} if duration_s is None else {"duration_seconds": duration_s}
        data, credits, measured, tier = self._run(
            lambda: self._client.text_to_sound_effects.convert(
                text=prompt, model_id=SOUND_MODEL, output_format=FORMAT, loop=loop, **extra
            )
        )
        return Made(
            data,
            FORMAT,
            SOUND_MODEL,
            credits,
            tier,
            licence_for(tier),
            {"duration_s": duration_s, "loop": loop},
            measured,
        )

    def music(self, prompt: str, *, length_ms: int, instrumental: bool) -> Made:
        data, credits, measured, tier = self._run(
            lambda: self._client.music.compose(
                prompt=prompt,
                music_length_ms=length_ms,
                model_id=MUSIC_MODEL,
                force_instrumental=instrumental,
                output_format=FORMAT,
            )
        )
        return Made(
            data,
            FORMAT,
            MUSIC_MODEL,
            credits,
            tier,
            licence_for(tier),
            {"length_ms": length_ms, "instrumental": instrumental},
            measured,
        )


def fixture_key(kind: str, prompt: str, parameters: dict[str, Any]) -> str:
    """Name of a recorded answer: a hash of what was asked."""
    asked = json.dumps([kind, prompt, parameters], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(asked.encode("utf-8")).hexdigest()[:16]


class FixtureGenerator:
    """Replays answers recorded by ``RecordingGenerator``; a request never recorded is an error."""

    def __init__(self, folder: Path) -> None:
        self._folder = Path(folder)

    def _replay(self, kind: str, prompt: str, parameters: dict[str, Any]) -> Made:
        name = fixture_key(kind, prompt, parameters)
        meta_file = self._folder / f"{name}.json"
        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
            audio = (self._folder / meta["audio"]).read_bytes()
        except (OSError, ValueError, KeyError):
            raise GenerationError(f"no recorded fixture {name} for {kind} {prompt!r}") from None
        return Made(
            audio,
            meta["fmt"],
            meta["model"],
            meta["credits"],
            meta["plan"],
            meta["licence"],
            parameters,
            bool(meta.get("credits_measured", False)),
        )

    def sound(self, prompt: str, *, duration_s: float | None, loop: bool) -> Made:
        return self._replay("sound", prompt, {"duration_s": duration_s, "loop": loop})

    def music(self, prompt: str, *, length_ms: int, instrumental: bool) -> Made:
        return self._replay("music", prompt, {"length_ms": length_ms, "instrumental": instrumental})


class RecordingGenerator:
    """Wraps a real generator and saves each answer for ``FixtureGenerator`` (made by hand,
    once, with the key; the prompts are generic and the audio short)."""

    def __init__(self, inner: Generator, folder: Path) -> None:
        self._inner = inner
        self._folder = Path(folder)

    def _save(self, kind: str, prompt: str, made: Made) -> Made:
        name = fixture_key(kind, prompt, made.parameters)
        self._folder.mkdir(parents=True, exist_ok=True)
        audio = f"{name}.{made.fmt.split('_')[0]}"
        (self._folder / audio).write_bytes(made.audio)
        meta = {
            "kind": kind,
            "prompt": prompt,
            "audio": audio,
            "fmt": made.fmt,
            "model": made.model,
            "credits": made.credits,
            "credits_measured": made.credits_measured,
            "plan": made.plan,
            "licence": made.licence,
            "parameters": made.parameters,
        }
        (self._folder / f"{name}.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        return made

    def sound(self, prompt: str, *, duration_s: float | None, loop: bool) -> Made:
        return self._save(
            "sound", prompt, self._inner.sound(prompt, duration_s=duration_s, loop=loop)
        )

    def music(self, prompt: str, *, length_ms: int, instrumental: bool) -> Made:
        made = self._inner.music(prompt, length_ms=length_ms, instrumental=instrumental)
        return self._save("music", prompt, made)


def ffmpeg_command() -> list[str]:
    """The ffmpeg Remotion bundles once `assembly setup` ran, else one on the PATH."""
    bundled = engine.remotion_bin()
    if bundled.is_file():
        return [str(bundled), "ffmpeg"]
    found = shutil.which("ffmpeg")
    if found:
        return [found]
    raise GenerationError("no ffmpeg: run `assembly setup`, or install ffmpeg")


def to_wav(made: Made) -> bytes:
    """The audio as 16-bit PCM WAV (the timing stage's rule): raw PCM is wrapped, anything
    else is decoded by ffmpeg at its own sample rate."""
    if made.fmt.startswith("pcm_"):
        rate = int(made.fmt.split("_")[1])
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.wav"
            with wave.open(str(out), "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(rate)
                wav.writeframes(made.audio)
            return out.read_bytes()
    with tempfile.TemporaryDirectory() as tmp:
        src, out = Path(tmp) / "in.audio", Path(tmp) / "out.wav"
        src.write_bytes(made.audio)
        cmd = [
            *ffmpeg_command(),
            "-v",
            "error",
            "-y",
            "-i",
            str(src),
            "-map_metadata",
            "-1",
            "-fflags",
            "+bitexact",
            "-acodec",
            "pcm_s16le",
            str(out),
        ]
        try:
            run = subprocess.run(
                cmd, capture_output=True, text=True, timeout=FFMPEG_TIMEOUT_S, check=False
            )
        except (OSError, subprocess.TimeoutExpired) as err:
            raise GenerationError(f"ffmpeg did not run: {type(err).__name__}") from None
        if run.returncode != 0 or not out.is_file():
            raise GenerationError(f"ffmpeg could not decode the audio: {run.stderr.strip()[:300]}")
        return out.read_bytes()


def trim_wav(data: bytes, seconds: float) -> bytes:
    """The WAV cut to ``seconds`` when it is longer (an mp3 decode adds a few ms of padding);
    a shorter one is returned as it is."""
    with wave.open(io.BytesIO(data)) as src:
        keep = round(seconds * src.getframerate())
        if src.getnframes() <= keep:
            return data
        params, body = src.getparams(), src.readframes(keep)
    out = io.BytesIO()
    with wave.open(out, "wb") as dst:
        dst.setparams(params)
        dst.writeframes(body)
    return out.getvalue()


def save(
    made: Made,
    *,
    kind: str,
    asset_id: str,
    prompt: str,
    wav_path: Path,
    now: datetime | None = None,
    fit_s: float | None = None,
    rate: float | None = None,
) -> Path:
    """Write the WAV and its sidecar at ``wav_path``; on any failure neither is left behind.
    ``kind`` is ``sound`` or ``music``; ``fit_s`` cuts a longer file to that length. Credits
    the counter did not measure are estimated as ``rate`` (credits per second) times the
    WAV's length and marked ``credits_measured: false``. Returns the sidecar's path."""
    wav_path = Path(wav_path)
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    data = to_wav(made)
    if fit_s is not None:
        data = trim_wav(data, fit_s)
    with wave.open(io.BytesIO(data)) as check:  # also proves it is readable PCM
        if check.getsampwidth() != 2:
            raise GenerationError("the WAV is not 16-bit PCM")
        seconds = check.getnframes() / check.getframerate()
    credits = made.credits
    if not made.credits_measured and rate is not None:
        credits = round(rate * seconds, 1)
    temp = wav_path.with_name(f".{wav_path.name}.{os.getpid()}.tmp")
    try:
        temp.write_bytes(data)
        os.replace(temp, wav_path)
        doc = {
            "contract": CONTRACT,
            "id": asset_id,
            "kind": kind,
            "source": "elevenlabs",
            "model": made.model,
            "prompt": prompt,
            "parameters": made.parameters,
            "plan": made.plan,
            "date": (now or datetime.now(UTC)).isoformat(timespec="seconds"),
            "credits": credits,
            "credits_measured": made.credits_measured,
            "sha256": sidecar.sha256_file(wav_path),
            "licence": made.licence,
            "commercial": True,
            "ai_generated": True,
        }
        return sidecar.write(wav_path, doc)
    except BaseException:
        temp.unlink(missing_ok=True)
        wav_path.unlink(missing_ok=True)
        raise


def default_generator(folder: Path) -> Generator:
    """The real ElevenLabs generator, its key from ``<folder>/.env`` (read only now, when a
    call is about to be made)."""
    return ElevenLabsGenerator(read_key(folder))


def declared_fallback(assets_yaml: Path, kind: str, asset_id: str) -> str | None:
    """The ``fallback`` the consumer's assets YAML gives the ``kind`` (``sounds`` or
    ``music``) entry ``asset_id``; None when the file, the entry or the field is not there."""
    try:
        doc = yaml.safe_load(Path(assets_yaml).read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return None
    items = doc.get(kind) if isinstance(doc, dict) else None
    for item in items if isinstance(items, list) else []:
        if isinstance(item, dict) and item.get("id") == asset_id:
            found = item.get("fallback")
            return found if isinstance(found, str) else None
    return None
