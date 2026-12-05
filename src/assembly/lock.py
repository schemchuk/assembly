"""One render per machine (ADR 007): an OS file lock, no service to run.

The lock is ``render.lock`` in assembly's state dir (``$ASSEMBLY_STATE``, else
``$XDG_STATE_HOME/assembly``, else ``~/.local/state/assembly``). A second render waits up to
``wait`` seconds (0: refuse at once) and then fails as busy, so a project's daily cycle
decides what to do. The OS drops the lock when the holder exits, even when it is killed.
"""

from __future__ import annotations

import fcntl
import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

STATE_ENV = "ASSEMBLY_STATE"
POLL_S = 0.2


class Busy(Exception):
    """Another render holds the lock."""


def state_dir() -> Path:
    env = os.environ.get(STATE_ENV)
    if env:
        return Path(env).expanduser()
    xdg = os.environ.get("XDG_STATE_HOME")
    base = Path(xdg).expanduser() if xdg else Path.home() / ".local" / "state"
    return base / "assembly"


def lock_path() -> Path:
    return state_dir() / "render.lock"


@contextmanager
def render_lock(wait: float = 0) -> Iterator[Path]:
    """Hold the machine's render lock for the block. Raises Busy after ``wait`` seconds."""
    path = lock_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + max(0.0, wait)
    with path.open("a+") as handle:
        while True:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise Busy(
                        f"another render holds {path}"
                        + (f" (waited {wait:g} s)" if wait > 0 else "")
                    ) from None
                time.sleep(POLL_S)
        try:
            handle.seek(0)
            handle.truncate()
            handle.write(f"{os.getpid()}\n")  # who holds it, for people
            handle.flush()
            yield path
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)
