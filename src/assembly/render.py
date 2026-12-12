"""`assembly render`: plan + assets -> video + its render record (ADR 003, 007).

Stages, each bounded by a timeout: validate (plan and assets), check (plan x assets x
adapter), timing (voice drives the cuts), then under the machine's render lock: stage (the
staging dir), render (the engine) and hash (output and record). Whatever happens, the run
ends with a record next to the output; a failure names its stage, the shot when there is
one, and blocks the release.

Assembly writes only the output video and its record (spec AC 7). The video appears in one
step when it is whole; a failed run leaves no new video.

An error nobody planned for (a bug) still ends in a record: the failure names the stage
it broke in and the error, and the run exits non-zero like any other failure.
"""

from __future__ import annotations

import os
import re
import shutil
import signal
import socket
import threading
import time
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager, suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from types import FrameType
from typing import Any

import yaml

from assembly import __version__, engine, lock, mix, timing
from assembly import assets as assets_mod
from assembly import plan as plan_mod
from assembly import record as record_mod
from assembly.capabilities import DEFAULT, Capabilities
from assembly.check import check

# Seconds per in-process stage (architecture part 9); the render scales with length.
STAGE_TIMEOUTS = {"validate": 60.0, "check": 60.0, "timing": 120.0, "stage": 60.0, "hash": 300.0}
RENDER_S_PER_VIDEO_S = 3.0  # 3 min per minute of video ...
RENDER_MIN_S = 300.0  # ... and at least 5 min
SHOT = re.compile(r"^shot '([^']+)': ")
REASON_MAX = 2000  # render/v1 failures[].reason
ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")  # render/v1 id


def render_timeout(seconds: float) -> float:
    return max(RENDER_MIN_S, RENDER_S_PER_VIDEO_S * seconds)


class StageTimeout(Exception):
    pass


class Failed(Exception):
    """A stage failed; ``reasons`` holds one problem per line, maybe naming a shot."""

    def __init__(self, stage: str, reasons: list[str]) -> None:
        self.stage = stage
        self.reasons = reasons
        super().__init__(f"{stage}: " + "; ".join(reasons))


@contextmanager
def bounded(stage: str, seconds: float) -> Iterator[None]:
    """Fail the stage when the block runs past ``seconds`` (SIGALRM, main thread only)."""
    if threading.current_thread() is not threading.main_thread():
        yield
        return

    def expire(signum: int, frame: FrameType | None) -> None:
        raise StageTimeout()

    previous = signal.signal(signal.SIGALRM, expire)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    except StageTimeout:
        raise Failed(stage, [f"ran past its {seconds:g} s timeout"]) from None
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def failure(stage: str, reason: str) -> dict[str, Any]:
    found = SHOT.match(reason)
    text = reason[found.end() :] if found else reason
    if len(text) > REASON_MAX:  # keep the end: an engine's last lines say what broke
        text = "..." + text[-(REASON_MAX - 3) :]
    return {
        "stage": stage,
        "shot_id": found.group(1) if found else None,
        "reason": text,
        "retries": 0,  # a deterministic render is not retried (v1)
    }


@dataclass
class Run:
    """What one run has learned so far; the record is built from it at the end."""

    plan_path: Path
    assets_path: Path
    out: Path
    started: datetime = field(default_factory=lambda: datetime.now(UTC))
    clock: float = field(default_factory=time.monotonic)
    render_id: str = field(default_factory=record_mod.new_render_id)
    plan_ref: dict[str, Any] = field(default_factory=lambda: {"id": None, "hash": None})
    contracts: dict[str, str] = field(default_factory=lambda: {"render": record_mod.CONTRACT})
    project: str = "unknown"
    plan_doc: dict[str, Any] | None = None
    assets: list[dict[str, Any]] = field(default_factory=list)
    acts: list[dict[str, Any]] = field(default_factory=list)
    engine: dict[str, Any] = field(
        default_factory=lambda: {"name": engine.NAME, "version": "unknown", "hash": None}
    )
    timeline: dict[str, Any] | None = None
    output_hash: str | None = None
    stage: str = "validate"  # the stage running now: where an unplanned error is reported
    failures: list[dict[str, Any]] = field(default_factory=list)
    mixed: mix.Mixed = field(default_factory=mix.Mixed)

    def enter(self, stage: str) -> str:
        self.stage = stage
        return stage

    def read_inputs(self) -> None:
        """What can be known of the inputs even if they are invalid, for the record."""
        try:
            self.plan_ref, contract = record_mod.plan_ref(self.plan_path)
            if contract and plan_mod.CONTRACT.match(contract):
                self.contracts["shotplan"] = contract
        except (OSError, yaml.YAMLError, record_mod.RecordError):
            pass
        try:
            doc = yaml.safe_load(self.assets_path.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError):
            return
        if isinstance(doc, dict):
            if isinstance(doc.get("contract"), str) and assets_mod.CONTRACT.match(doc["contract"]):
                self.contracts["assets"] = doc["contract"]
            project = doc.get("project")
            if isinstance(project, str) and ID.match(project):
                self.project = project

    def output(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "file": self.out.name,
            "hash": self.output_hash,
            "duration_s": None,
            "aspect": None,
            "width": None,
            "height": None,
            "fps": None,
        }
        if self.timeline:
            out.update({key: self.timeline[key] for key in ("aspect", "width", "height", "fps")})
            out["duration_s"] = self.timeline["seconds"]
        elif self.plan_doc:
            out["duration_s"] = self.plan_doc.get("length_s")
            out["aspect"] = (self.plan_doc.get("format") or {}).get("aspect")
        return out

    def record(self) -> dict[str, Any]:
        finished = datetime.now(UTC)
        return {
            "contract": record_mod.CONTRACT,
            "render_id": self.render_id,
            "status": "failed" if self.failures else "ok",
            "project": self.project,
            "plan": self.plan_ref,
            "contracts": self.contracts,
            "assets": self.assets,
            "acts": self.acts,
            "engine": self.engine,
            "assembly_version": __version__,
            "output": self.output(),
            "retimed": self.timeline["retimed"] if self.timeline else [],
            "started_at": self.started.isoformat(timespec="seconds"),
            "finished_at": finished.isoformat(timespec="seconds"),
            "wall_minutes": round((time.monotonic() - self.clock) / 60, 2),
            "machine": socket.gethostname() or "unknown",
            "cost_eur": 0,
            "generated": self.mixed.generated,
            "fallbacks": self.mixed.fallbacks,
            "cost_credits": self.mixed.credits,
            "failures": self.failures,
            "release_blocked": bool(self.failures),
        }


def pick_scene(found: assets_mod.Assets, name: str | None) -> dict[str, Any] | None:
    """The scene of the render: the named one, else the first of the assets.

    A shot without a ``place`` (shotplan/v1.3) is drawn on it; a shot with one is drawn on
    the scene of that id (T21, ``dress``)."""
    scenes = found.items("scenes")
    if name is None:
        return scenes[0] if scenes else None
    for scene in scenes:
        if scene["id"] == name:
            return scene
    raise Failed("validate", [f"scene {name!r} not in the assets"])


def scene_of(scene: dict[str, Any] | None) -> dict[str, Any] | None:
    """The scene as the engine draws it: with layers, each one with its depth (0 at the
    camera, 1 at the horizon); layers that give none step equally from far (first) to near."""
    if scene is None:
        return None
    out: dict[str, Any] = {key: scene[key] for key in ("id", "image") if key in scene}
    layers = scene.get("layers", [])
    if layers:
        last = len(layers) - 1
        out["layers"] = [
            {"image": layer["image"], "depth": layer.get("depth", (last - i) / last if last else 0)}
            for i, layer in enumerate(layers)
        ]
    return out


def dress(
    line: dict[str, Any], found: assets_mod.Assets, scene: dict[str, Any] | None
) -> dict[str, Any]:
    """The timeline plus what the engine draws it with: the scene and the heroes in frame
    (SVG path, rig, poses). Paths stay relative to the assets YAML."""
    heroes = found.by_id("heroes")
    scenes = found.by_id("scenes")
    drawn = {
        m["who"] for shot in line["shots"] for m in shot["frame"] if m["where"] != "off_screen"
    }
    return {
        **line,
        "shots": [
            with_place(with_acts(shot, found, line["fps"]), scenes) for shot in line["shots"]
        ],
        "scene": scene_of(scene),
        "heroes": {
            who: {
                key: heroes[who][key]
                for key in ("svg", "rig", "poses", "parts", "moves", "facing", "views")
                if key in heroes[who]
            }
            for who in sorted(drawn)
            if who in heroes
        },
    }


def with_place(shot: dict[str, Any], scenes: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """The shot with the scene of its ``place`` (T21); the engine draws it in place of the
    timeline's scene. A shot without a place is returned as it is. ``check`` names a place
    with no scene before this runs."""
    if "place" not in shot:
        return shot
    return {**shot, "scene": scene_of(scenes[shot["place"]])}


def with_acts(shot: dict[str, Any], found: assets_mod.Assets, fps: int) -> dict[str, Any]:
    """The shot with the movements its heroes play (assets/v1.5 acts), in absolute frames,
    clipped to the shot. A shot without acts is returned as it is."""
    acts = []
    for act in found.items("acts"):
        if act["shot"] != shot["id"]:
            continue
        start = shot["start"] + round(act.get("at", 0) * fps)
        end = shot["start"] + shot["frames"]
        if "length" in act:
            end = min(end, start + max(1, round(act["length"] * fps)))
        if start < end:
            acts.append(
                {"who": act["hero"], "move": act["move"], "start": start, "frames": end - start}
                | {key: act[key] for key in ("from", "to") if key in act}
            )
    return {**shot, "acts": acts} if acts else shot


def publish(video: Path, out: Path) -> None:
    """Put the finished video at ``out`` in one step (copy beside it, then rename)."""
    temp = out.with_name(f".{out.name}.{os.getpid()}.tmp")
    try:
        shutil.copyfile(video, temp)
        os.replace(temp, out)
    finally:
        temp.unlink(missing_ok=True)


def stages(
    state: Run,
    *,
    profile: str | None,
    scene: str | None,
    wait: float,
    director: Path | None,
    timeout: float | None,
    caps: Capabilities,
) -> None:
    with bounded(state.enter("validate"), STAGE_TIMEOUTS["validate"]):
        problems: list[str] = []
        found_plan = found_assets = None
        try:
            found_plan = plan_mod.load(state.plan_path, director=director)
            state.plan_doc = found_plan.doc
        except plan_mod.PlanError as err:
            problems += err.problems
        try:
            found_assets = assets_mod.load(state.assets_path)
        except assets_mod.AssetsError as err:
            problems += [f"{err.source.name}: {p}" for p in err.problems]
        if problems:
            raise Failed("validate", problems)
        assert found_plan is not None and found_assets is not None
        chosen = pick_scene(found_assets, scene)
        state.assets = record_mod.asset_entries(found_assets)
        state.acts = record_mod.act_entries(found_assets)
        state.engine["version"] = engine.version()
        state.engine["hash"] = engine.engine_hash()

    with bounded(state.enter("check"), STAGE_TIMEOUTS["check"]):
        problems = check(found_plan, found_assets, caps)
        if problems:
            raise Failed("check", problems)

    with bounded(state.enter("timing"), STAGE_TIMEOUTS["timing"]):
        try:
            line = timing.build(found_plan, found_assets, profile=profile, director=director)
        except timing.TimingError as err:
            raise Failed("timing", err.problems) from None
        state.timeline = line = dress(line, found_assets, chosen)
        state.mixed = mix.apply(line, found_assets)

    with ExitStack() as stack:
        state.enter("lock")
        try:
            stack.enter_context(lock.render_lock(wait))
        except lock.Busy as err:
            raise Failed("lock", [str(err)]) from None
        with bounded(state.enter("stage"), STAGE_TIMEOUTS["stage"]):
            try:
                staging = stack.enter_context(engine.staged(line, found_assets))
            except OSError as err:
                raise Failed("stage", [str(err)]) from None
        state.enter("render")
        try:
            video = engine.render(staging, timeout or render_timeout(line["seconds"]))
        except engine.EngineError as err:
            raise Failed("render", [str(err)]) from None
        with bounded(state.enter("hash"), STAGE_TIMEOUTS["hash"]):
            try:
                state.out.parent.mkdir(parents=True, exist_ok=True)
                publish(video, state.out)
                state.output_hash = record_mod.sha256_files([state.out])
            except OSError as err:
                with suppress(OSError):  # a failed run leaves no new video
                    state.out.unlink(missing_ok=True)
                raise Failed("hash", [str(err)]) from None


def run(
    plan_path: Path,
    assets_path: Path,
    out: Path,
    *,
    profile: str | None = None,
    scene: str | None = None,
    wait: float = 0,
    director: Path | None = None,
    timeout: float | None = None,
    caps: Capabilities = DEFAULT,
) -> dict[str, Any]:
    """Render once and write the record next to ``out``; returns the record."""
    state = Run(Path(plan_path), Path(assets_path), Path(out))
    state.read_inputs()
    try:
        stages(
            state,
            profile=profile,
            scene=scene,
            wait=wait,
            director=director,
            timeout=timeout,
            caps=caps,
        )
    except Failed as err:
        state.failures = [failure(err.stage, reason) for reason in err.reasons]
    except Exception as err:  # a bug: still a record, still a blocked release
        state.failures = [failure(state.stage, f"unexpected {type(err).__name__}: {err}")]
    state.out.parent.mkdir(parents=True, exist_ok=True)
    found = state.record()
    record_mod.write(found, state.out)
    return found
