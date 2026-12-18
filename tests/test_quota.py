"""T23: honest credits, a quota check before every call, a fallback instead of a failure.

The quota files are fixtures as the producer writes them (`eleven-quota/v1`); the API's
refusals come from a stand-in client raising what the SDK raises. Nothing reaches the
network or reads a key; the render runs only when the engine is installed.
"""

import json
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
import yaml
from elevenlabs.core.api_error import ApiError

from assembly import cli, engine, generate, lock, music, quota, sfx, sidecar
from assembly.generate import ElevenLabsGenerator, FixtureGenerator, Made
from conftest import write_quota
from test_generate import FakeClient

FIXTURES = Path(__file__).parent / "fixtures" / "elevenlabs"
SAMPLES = Path(__file__).resolve().parents[1] / "samples"
KNOCK = sfx.Request("wooden-knock", "a soft wooden knock", 1.0, fallback="knock")
BED = music.Request("bed", "calm folk bed, slow", 3000, fallback="knock")
NOW = datetime(2026, 12, 18, 18, 0, tzinfo=UTC)

needs_engine = pytest.mark.skipif(
    engine.not_ready() is not None, reason="engine not installed (assembly setup)"
)


class Counting:
    """Replays the recorded fixtures and counts the calls."""

    def __init__(self) -> None:
        self.inner = FixtureGenerator(FIXTURES)
        self.calls = 0

    def sound(self, prompt: str, *, duration_s: float | None, loop: bool) -> Made:
        self.calls += 1
        return self.inner.sound(prompt, duration_s=duration_s, loop=loop)

    def music(self, prompt: str, *, length_ms: int, instrumental: bool) -> Made:
        self.calls += 1
        return self.inner.music(prompt, length_ms=length_ms, instrumental=instrumental)


def files(root: Path) -> list[str]:
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())


def quota_for(tmp_path: Path, updated: datetime | None = None, **projects: dict[str, Any]) -> Path:
    """A quota file written now (or at ``updated``)."""
    return write_quota(tmp_path.parent / f"{tmp_path.name}-q.json", projects, updated=updated)


def ask_sound(folder: Path, quota_file: Path, gen: Counting) -> sfx.Outcome:
    return sfx.make(folder, KNOCK, generator=lambda: gen, quota_file=quota_file)


# --- the quota file ---


def test_enough_credits_make_the_call(tmp_path: Path) -> None:
    q = quota_for(tmp_path, hivewood={"root": str(tmp_path), "left": 500.0})
    allowance = quota.check(tmp_path / "episodes" / "e1", "sound", 1.0, quota_file=q)
    assert (allowance.project, allowance.cost, allowance.may_spend) == ("hivewood", 40.0, 500.0)
    gen = Counting()
    out = ask_sound(tmp_path, q, gen)
    assert out.no_call is None and gen.calls == 1
    assert sfx.wav_path(tmp_path, KNOCK.id).is_file()


def test_too_little_makes_no_call_and_falls_back(tmp_path: Path) -> None:
    q = quota_for(tmp_path, hivewood={"root": str(tmp_path), "left": 39.0})
    gen = Counting()
    out = ask_sound(tmp_path, q, gen)
    assert gen.calls == 0 and files(tmp_path) == []
    assert out.no_call is not None and "too few credits: hivewood may spend 39" in out.no_call
    assert out.entry["fallback"] == "knock"


def test_the_first_project_spends_the_reserve_the_other_never(tmp_path: Path) -> None:
    # Both used their whole quota; the first one's `left` holds the reserve.
    first, other = tmp_path / "history-en", tmp_path / "hivewood"
    projects: dict[str, dict[str, Any]] = {
        "history-en": {"root": str(first), "quota": 600, "used": 600, "left": 100, "first": True},
        "hivewood": {"root": str(other), "quota": 300, "used": 300, "left": 0},
    }
    q = write_quota(tmp_path.parent / f"{tmp_path.name}-q.json", projects)
    assert ask_sound(first, q, Counting()).no_call is None
    refused = ask_sound(other, q, Counting())
    assert refused.no_call is not None and "hivewood may spend 0" in refused.no_call


def test_calls_after_the_quota_file_count_against_it(tmp_path: Path) -> None:
    q = quota_for(tmp_path, NOW, hivewood={"root": str(tmp_path), "left": 60.0})
    side = tmp_path / "old" / "a.gen.json"
    side.parent.mkdir()
    side.write_text(json.dumps({"date": "2026-12-18T19:00:00+00:00", "credits": 30}), "utf-8")
    old = tmp_path / "old" / "b.gen.json"  # before `updated`: the producer counted it already
    old.write_text(json.dumps({"date": "2026-12-18T10:00:00+00:00", "credits": 999}), "utf-8")
    with pytest.raises(quota.NoCall, match="may spend 30"):
        quota.check(tmp_path, "sound", 1.0, quota_file=q, now=NOW)


def test_a_missing_quota_file_makes_no_call(tmp_path: Path) -> None:
    gen = Counting()
    out = ask_sound(tmp_path, tmp_path / "nowhere.json", gen)
    assert gen.calls == 0 and out.no_call is not None and "no quota file" in out.no_call


def test_a_stale_quota_file_makes_no_call(tmp_path: Path) -> None:
    q = quota_for(tmp_path, NOW, hivewood={"root": str(tmp_path), "left": 1e6})
    with pytest.raises(quota.NoCall, match="25 h old"):
        quota.check(tmp_path, "sound", 1.0, quota_file=q, now=NOW + timedelta(hours=25))
    assert quota.check(tmp_path, "sound", 1.0, quota_file=q, now=NOW + timedelta(hours=23))


@pytest.mark.parametrize("value", [None, "lots", True])
def test_an_unreadable_account_left_makes_no_call(tmp_path: Path, value: Any) -> None:
    q = write_quota(
        tmp_path.parent / f"{tmp_path.name}-q.json",
        {"hivewood": {"root": str(tmp_path), "left": 1e6}},
        account_left=value,
    )
    with pytest.raises(quota.NoCall, match="account_left"):
        quota.check(tmp_path, "sound", 1.0, quota_file=q)


def test_the_account_running_out_limits_every_project(tmp_path: Path) -> None:
    q = write_quota(
        tmp_path.parent / f"{tmp_path.name}-q.json",
        {"hivewood": {"root": str(tmp_path), "left": 1e6}},
        account_left=10.0,
    )
    with pytest.raises(quota.NoCall, match="may spend 10"):
        quota.check(tmp_path, "sound", 1.0, quota_file=q)


def test_an_unknown_folder_makes_no_call(tmp_path: Path) -> None:
    q = quota_for(tmp_path, hivewood={"root": str(tmp_path / "hivewood"), "left": 1e6})
    gen = Counting()
    out = ask_sound(tmp_path / "elsewhere", q, gen)
    assert gen.calls == 0 and out.no_call is not None and "no project" in out.no_call


def test_the_deepest_root_wins(tmp_path: Path) -> None:
    q = quota_for(
        tmp_path,
        outer={"root": str(tmp_path), "left": 0},
        inner={"root": str(tmp_path / "inner"), "left": 1e6},
    )
    assert quota.check(tmp_path / "inner" / "x", "sound", 1.0, quota_file=q).project == "inner"


def test_music_is_checked_too(tmp_path: Path) -> None:
    q = quota_for(tmp_path, hivewood={"root": str(tmp_path), "left": 1.0})
    gen = Counting()
    out = music.make(tmp_path, BED, generator=lambda: gen, quota_file=q)
    assert gen.calls == 0 and out.no_call is not None and "too few credits" in out.no_call
    assert out.entry["fallback"] == "knock" and files(tmp_path) == []


# --- every API refusal ends in the fallback ---


class Refusing(FakeClient):
    def __init__(self, error: Exception) -> None:
        super().__init__()
        self.error = error

    def convert(self, **kwargs: Any) -> Any:
        raise self.error

    def compose(self, **kwargs: Any) -> Any:
        raise self.error


REFUSALS = {
    "401": ApiError(status_code=401, body={"detail": {"status": "invalid_api_key"}}),
    "402": ApiError(status_code=402, body={"detail": {"status": "payment_required"}}),
    "429": ApiError(status_code=429, body={"detail": {"status": "too_many_concurrent_requests"}}),
    "quota_exceeded": ApiError(status_code=401, body={"detail": {"status": "quota_exceeded"}}),
    "network": httpx.ConnectError("connection refused"),
}


@pytest.mark.parametrize("name", list(REFUSALS))
def test_every_api_refusal_ends_in_the_fallback(tmp_path: Path, name: str) -> None:
    gen = ElevenLabsGenerator("k-0123456789", Refusing(REFUSALS[name]))
    out = sfx.make(tmp_path, KNOCK, generator=lambda: gen)
    assert out.no_call is not None and "ElevenLabs call failed" in out.no_call
    assert "k-0123456789" not in out.no_call
    assert out.entry["fallback"] == "knock" and files(tmp_path) == []
    bed = music.make(tmp_path, BED, generator=lambda: gen)
    assert bed.no_call is not None and bed.entry["fallback"] == "knock"


def test_cli_exits_zero_on_a_refusal_and_prints_the_fallback(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    gen = ElevenLabsGenerator("k", Refusing(REFUSALS["quota_exceeded"]))
    monkeypatch.setattr(generate, "default_generator", lambda folder: gen)
    code = cli.main(["sfx", "thud", "--prompt", "a thud", "--fallback", "knock",
                     "--assets", str(tmp_path)])  # fmt: skip
    captured = capsys.readouterr()
    assert code == 0
    assert "quota_exceeded" in captured.err and "fallback 'knock'" in captured.err
    assert yaml.safe_load(captured.out)["sounds"][0]["fallback"] == "knock"


def test_cli_still_refuses_a_wrong_command_line(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["sfx", "Not An Id", "--prompt", "p", "--fallback", "knock"]) == 1
    assert cli.main(["sfx", "x", "--prompt", "p", "--fallback", "x"]) == 1


# --- honest credits ---


class Lagging(FakeClient):
    """The counter moves only on the n-th reading after the call (never: 0)."""

    def __init__(self, moves_on: int) -> None:
        super().__init__()
        self.moves_on, self.readings, self.pending = moves_on, 0, 0

    def subscription(self) -> Any:
        if self.pending:
            self.readings += 1
            if self.readings == self.moves_on:
                self.used += self.pending
                self.pending = 0
        return SimpleNamespace(character_count=self.used, tier="starter")

    def convert(self, **kwargs: Any) -> Any:
        self.pending = 37
        return iter([self.audio])


class Clock:
    def __init__(self) -> None:
        self.now = 0.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


def test_a_lagging_counter_is_read_until_it_moves(tmp_path: Path) -> None:
    clock = Clock()
    gen = ElevenLabsGenerator("k", Lagging(4), sleep=clock.sleep, clock=clock)
    made = gen.sound("a soft thud", duration_s=1.0, loop=False)
    assert (made.credits, made.credits_measured) == (37, True)
    assert len(clock.slept) == 3 and clock.now <= generate.COUNTER_WAIT_S


def test_a_counter_that_never_moves_gives_a_marked_estimate(tmp_path: Path) -> None:
    clock = Clock()
    gen = ElevenLabsGenerator("k", Lagging(0), sleep=clock.sleep, clock=clock)
    out = sfx.make(tmp_path, sfx.Request("thud", "a soft thud", 1.0), generator=lambda: gen)
    assert out.no_call is None
    assert clock.now >= generate.COUNTER_WAIT_S and clock.now < generate.COUNTER_WAIT_S + 10
    doc = json.loads(sidecar.path_for(sfx.wav_path(tmp_path, "thud")).read_text("utf-8"))
    assert doc["contract"] == "gen/v1.1" and doc["credits_measured"] is False
    # The tone is 0.3 s at the default 40 credits a second.
    assert doc["credits"] == pytest.approx(12.0, abs=2)
    assert list(sidecar.problems("thud", sfx.wav_path(tmp_path, "thud"))) == []


def test_the_estimate_uses_the_rate_measured_on_the_same_kind(tmp_path: Path) -> None:
    measured = tmp_path / "generated" / "sfx" / "m.gen.json"
    measured.parent.mkdir(parents=True)
    measured.write_text(json.dumps({
        "kind": "sound", "credits": 100, "credits_measured": True,
        "parameters": {"duration_s": 2.0, "loop": False},
    }), "utf-8")  # fmt: skip
    guessed = tmp_path / "generated" / "sfx" / "g.gen.json"
    guessed.write_text(json.dumps({
        "kind": "sound", "credits": 1, "credits_measured": False,
        "parameters": {"duration_s": 1.0, "loop": False},
    }), "utf-8")  # fmt: skip
    assert quota.rate(tmp_path, "sound") == 50.0
    assert quota.rate(tmp_path, "music") == quota.DEFAULT_RATE["music"]
    assert quota.estimate(tmp_path, "sound", None) == 50.0 * quota.AUTO_SOUND_S


def test_a_measured_call_writes_its_counted_credits(tmp_path: Path) -> None:
    gen = ElevenLabsGenerator("k", FakeClient())
    sfx.make(tmp_path, sfx.Request("thud", "a soft thud", 1.0), generator=lambda: gen)
    doc = json.loads(sidecar.path_for(sfx.wav_path(tmp_path, "thud")).read_text("utf-8"))
    assert (doc["credits"], doc["credits_measured"]) == (40, True)


def test_gen_v1_sidecars_still_load_and_v1_1_needs_the_mark() -> None:
    base = {
        "id": "a", "kind": "sound", "source": "elevenlabs", "model": "m", "prompt": "p",
        "parameters": {}, "plan": "starter", "date": "2026-12-18T10:00:00+00:00",
        "credits": 1, "sha256": "0" * 64, "licence": "l", "commercial": True,
        "ai_generated": True,
    }  # fmt: skip
    check = sidecar.validator()
    assert check.is_valid({**base, "contract": "gen/v1"})
    assert not check.is_valid({**base, "contract": "gen/v1", "credits_measured": True})
    assert not check.is_valid({**base, "contract": "gen/v1.1"})
    assert check.is_valid({**base, "contract": "gen/v1.1", "credits_measured": False})


# --- the render of a plan with the asset that was not made ---


@needs_engine
def test_a_refused_sound_and_bed_still_render_with_their_fallbacks(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv(lock.STATE_ENV, str(tmp_path / "state"))
    root = tmp_path / "project"
    shutil.copytree(SAMPLES, root)
    path = root / "assets.yaml"
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    doc["contract"] = max(doc["contract"], "assets/v1.4")
    # The consumer's own entries name the fallbacks; the commands read them from here.
    doc["sounds"].append({**sfx.entry_for(sfx.Request("thud", "p"), "l"), "fallback": "knock"})
    doc["music"] = [{**music.entry_for(music.Request("bed", "b", 3000), "l"), "fallback": "knock"}]
    path.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
    plan = json.loads((root / "plan.json").read_text(encoding="utf-8"))
    plan["shots"][0]["sound"] = "thud"
    (root / "plan.json").write_text(json.dumps(plan), encoding="utf-8")

    q = quota_for(tmp_path, hivewood={"root": str(root), "left": 0.0})
    monkeypatch.setenv(quota.PATH_ENV, str(q))

    def no_call(folder: Path) -> Any:
        raise AssertionError("no credits: no call, no key")

    monkeypatch.setattr(generate, "default_generator", no_call)
    assert cli.main(["sfx", "thud", "--prompt", "a thud", "--assets", str(root)]) == 0
    sound = yaml.safe_load(capsys.readouterr().out)["sounds"][0]
    plan_arg, assets_arg = str(root / "plan.json"), str(path)
    assert cli.main(["music", "--plan", plan_arg, "--assets", assets_arg, "--brief", "b"]) == 0
    bed = yaml.safe_load(capsys.readouterr().out)["music"][0]
    assert (sound["fallback"], bed["fallback"]) == ("knock", "knock")
    assert not (root / "generated").exists()

    doc["sounds"][-1], doc["music"] = sound, [bed]
    path.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
    out = root / "out" / "reel.mp4"
    assert cli.main(["render", plan_arg, assets_arg, "-o", str(out), "--json"]) == 0
    found = json.loads(capsys.readouterr().out)
    assert found["status"] == "ok" and out.is_file()
    assert [(f["kind"], f["id"], f["fallback"]) for f in found["fallbacks"]] == [
        ("sound", "thud", "knock"),
        ("music", "bed", "knock"),
    ]
