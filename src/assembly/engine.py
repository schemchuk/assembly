"""The Remotion 2D engine (ADR 001): staging, the render subprocess, setup.

The engine is the Remotion project in ``engines/remotion/``, driven as a subprocess with a
props file. It sees the project's assets only through a staging dir in the system temp dir,
outside both repos, holding read-only copies of the files this timeline uses (Remotion's
static server refuses symlinks); the dir is removed after the render. The video is written
inside the staging dir by `render.mjs` (same timeline, same bytes) and only moved to the
output when it is whole.

Nothing reaches the network at render time: the engine's scripts run under Node directly
(no npx, no npm update check) and its headless browser was fetched by ``assembly setup``.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import signal
import stat
import subprocess
import tempfile
import time
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from assembly.assets import Assets

ENGINE_DIR = Path(__file__).resolve().parents[2] / "engines" / "remotion"
NAME = "remotion-2d"
COMPOSITION = "Reel"
# Inputs of the engine besides `src/`: a dependency bump changes the picture too.
ENGINE_FILES = (
    "package.json",
    "package-lock.json",
    "remotion.config.ts",
    "tsconfig.json",
    "render.mjs",
)
SETUP_TIMEOUT_S = 15 * 60
KILL_GRACE_S = 3.0
LOG_TAIL = 15  # lines of the engine's output kept in a failure reason
# No update notifiers or telemetry from npm or the tools under it.
QUIET_ENV = {
    "NO_UPDATE_NOTIFIER": "1",
    "npm_config_update_notifier": "false",
    "npm_config_fund": "false",
    "npm_config_audit": "false",
}


class EngineError(Exception):
    """The engine failed; the message says how, with the tail of its output."""


class EngineTimeout(EngineError):
    """The engine ran past its timeout and was killed with its child processes."""


def remotion_bin(engine_dir: Path = ENGINE_DIR) -> Path:
    return engine_dir / "node_modules" / ".bin" / "remotion"


def not_ready(engine_dir: Path = ENGINE_DIR) -> str | None:
    """Why the engine cannot render yet, or None."""
    if not remotion_bin(engine_dir).exists():
        return f"{engine_dir}: engine not installed, run `assembly setup`"
    return None


def version(engine_dir: Path = ENGINE_DIR) -> str:
    """The Remotion version the lockfile pins."""
    lock = json.loads((engine_dir / "package-lock.json").read_text(encoding="utf-8"))
    found: str = lock["packages"]["node_modules/remotion"]["version"]
    return found


def source_files(engine_dir: Path = ENGINE_DIR) -> list[Path]:
    files = [engine_dir / name for name in ENGINE_FILES]
    files += sorted(p for p in (engine_dir / "src").rglob("*") if p.is_file())
    return files


def engine_hash(engine_dir: Path = ENGINE_DIR) -> str:
    """SHA-256 over the engine's sources and lockfile, each with its relative name."""
    digest = hashlib.sha256()
    for path in source_files(engine_dir):
        digest.update(path.relative_to(engine_dir).as_posix().encode() + b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def timeline_files(timeline: dict[str, Any], assets: Assets) -> list[str]:
    """Every asset file the engine may read for this timeline, relative to the assets YAML."""
    files: list[str] = []
    scenes = [timeline.get("scene")] + [shot.get("scene") for shot in timeline["shots"]]
    for scene in scenes:
        if scene:
            files.append(scene["image"])
            files += [layer["image"] for layer in scene.get("layers", [])]
    heroes = assets.by_id("heroes")
    for shot in timeline["shots"]:
        for m in shot["frame"]:
            if m["who"] in heroes:
                files.append(heroes[m["who"]]["svg"])
                files += [v["svg"] for v in heroes[m["who"]].get("views", {}).values()]
        files += [line["audio"] for line in shot["lines"]]
    files += [cue["audio"] for cue in timeline["audio"]]
    if "music" in timeline:
        files.append(timeline["music"]["audio"])
    return list(dict.fromkeys(files))


@dataclass(frozen=True)
class Staging:
    root: Path

    @property
    def public(self) -> Path:
        return self.root / "public"

    @property
    def props(self) -> Path:
        return self.root / "props.json"

    @property
    def video(self) -> Path:
        return self.root / "video.mp4"

    @property
    def audio(self) -> Path:
        return self.root / "audio.wav"

    @property
    def job(self) -> Path:
        return self.root / "render.json"

    @property
    def log(self) -> Path:
        return self.root / "engine.log"


def _set_tree_mode(root: Path, writable: bool) -> None:
    """Make the dirs under ``root`` read-only, or writable again to remove them."""
    if not root.exists():
        return
    for path in [root, *root.rglob("*")]:
        if path.is_dir():
            mode = stat.S_IRWXU if writable else stat.S_IRUSR | stat.S_IXUSR
            path.chmod(mode)


@contextmanager
def staged(timeline: dict[str, Any], assets: Assets) -> Iterator[Staging]:
    """A staging dir for one render, removed afterwards whatever happens.

    ``public/`` mirrors the asset paths with read-only copies of the project's files (the
    project is only read); the props, the engine log and the video sit next to it.
    """
    staging = Staging(Path(tempfile.mkdtemp(prefix="assembly-stage-")))
    try:
        staging.public.mkdir()
        for rel in timeline_files(timeline, assets):
            copy = staging.public / rel
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(assets.resolve(rel), copy)
            copy.chmod(stat.S_IRUSR)
        _set_tree_mode(staging.public, writable=False)
        text = json.dumps(timeline, ensure_ascii=False, indent=2) + "\n"
        staging.props.write_text(text, encoding="utf-8")
        yield staging
    finally:
        _set_tree_mode(staging.public, writable=True)
        shutil.rmtree(staging.root, ignore_errors=True)


def render_command(staging: Staging, engine_dir: Path = ENGINE_DIR) -> list[str]:
    """The engine's render: `render.mjs` with a job naming the staged files. It renders the
    audio to WAV and streams PNG frames into ffmpeg with fixed settings, so the same
    timeline gives the same bytes (architecture part 10)."""
    job = {
        "props": str(staging.props),
        "public": str(staging.public),
        "audio": str(staging.audio),
        "out": str(staging.video),
    }
    staging.job.write_text(json.dumps(job), encoding="utf-8")
    return ["node", str(engine_dir / "render.mjs"), str(staging.job)]


def descendants(pid: int) -> list[int]:
    """All processes below ``pid`` (Linux /proc), children first found first."""
    children: dict[int, list[int]] = {}
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            fields = (entry / "stat").read_text().rsplit(")", 1)[1].split()
        except (OSError, IndexError):
            continue
        children.setdefault(int(fields[1]), []).append(int(entry.name))
    found: list[int] = []
    todo = [pid]
    while todo:
        for child in children.get(todo.pop(), []):
            found.append(child)
            todo.append(child)
    return found


def _signal_all(pids: Iterable[int], sig: signal.Signals) -> None:
    for pid in pids:
        try:
            os.kill(pid, sig)
        except ProcessLookupError:
            pass


def kill_tree(proc: subprocess.Popen[bytes]) -> None:
    """Stop the process, its group and every descendant: TERM, a short grace, then KILL.

    The tree is read before the first signal, so children that lose their parent are
    still found."""
    tree = [proc.pid, *descendants(proc.pid)]
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    _signal_all(tree, signal.SIGTERM)
    try:
        proc.wait(timeout=KILL_GRACE_S)
    except subprocess.TimeoutExpired:
        pass
    tree += [pid for pid in descendants(proc.pid) if pid not in tree]
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    _signal_all(tree, signal.SIGKILL)
    proc.wait()


def tail(path: Path, lines: int = LOG_TAIL) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return "\n".join(text.strip().splitlines()[-lines:])


def run(command: list[str], *, cwd: Path, log: Path, timeout: float) -> None:
    """Run a command in its own process group; kill the whole tree on timeout."""
    env = {**os.environ, **QUIET_ENV}
    started = time.monotonic()
    with log.open("ab") as out:
        proc = subprocess.Popen(
            command,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        try:
            code = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            kill_tree(proc)
            raise EngineTimeout(
                f"{Path(command[0]).name} ran past its {timeout:g} s timeout and was killed "
                f"after {time.monotonic() - started:.1f} s"
            ) from None
        except BaseException:
            kill_tree(proc)  # interrupted (Ctrl-C, a stage timer): leave nothing running
            raise
    if code != 0:
        raise EngineError(f"{Path(command[0]).name} exited {code}: {tail(log)}")


def render(staging: Staging, timeout: float, engine_dir: Path = ENGINE_DIR) -> Path:
    """Render the staged timeline into the staging dir; returns the video."""
    problem = not_ready(engine_dir)
    if problem:
        raise EngineError(problem)
    run(render_command(staging, engine_dir), cwd=engine_dir, log=staging.log, timeout=timeout)
    if not staging.video.is_file():
        raise EngineError(f"the engine wrote no video: {tail(staging.log)}")
    return staging.video


def stills(
    staging: Staging,
    frames: dict[str, int],
    out: Path,
    timeout: float,
    engine_dir: Path = ENGINE_DIR,
) -> dict[str, Path]:
    """Render still frames of the staged timeline to ``out/<name>.png`` (golden frames):
    one bundle and one browser for all of them. Returns the PNG of each name."""
    problem = not_ready(engine_dir)
    if problem:
        raise EngineError(problem)
    out.mkdir(parents=True, exist_ok=True)
    job = staging.root / "stills.json"
    spec = {"props": str(staging.props), "public": str(staging.public), "out": str(out)}
    job.write_text(json.dumps({**spec, "frames": frames}), encoding="utf-8")
    command = ["node", str(engine_dir / "stills.mjs"), str(job)]
    run(command, cwd=engine_dir, log=staging.log, timeout=timeout)
    pngs = {name: out / f"{name}.png" for name in frames}
    missing = [name for name, png in pngs.items() if not png.is_file()]
    if missing:
        raise EngineError(f"no still for {', '.join(missing)}: {tail(staging.log)}")
    return pngs


def setup(engine_dir: Path = ENGINE_DIR, timeout: float = SETUP_TIMEOUT_S) -> None:
    """Install the engine from its pinned lockfile and fetch its headless browser."""
    log = Path(tempfile.mkstemp(prefix="assembly-setup-", suffix=".log")[1])
    try:
        deadline = time.monotonic() + timeout
        run(["npm", "ci"], cwd=engine_dir, log=log, timeout=timeout)
        left = max(1.0, deadline - time.monotonic())
        run(
            [str(remotion_bin(engine_dir)), "browser", "ensure"],
            cwd=engine_dir,
            log=log,
            timeout=left,
        )
    finally:
        log.unlink(missing_ok=True)
