"""ElevenLabs by quota (T23, producer T49): before `assembly sfx` / `assembly music` makes a
call, the consumer's folder must have credits left in the producer's quota file.

The producer (`producer eleven`, every 6 hours) writes ``eleven-quota/v1`` to
``~/.local/share/producer/elevenlabs-quota.json``: ``updated``, ``account_left`` and per project
``root``, ``quota``, ``used``, ``left`` (the first project's ``left`` already holds the reserve).
The folder is matched to a project by ``root``; what it may spend now is its ``left`` minus the
credits of its sidecars dated after ``updated`` (calls the producer has not counted yet).

A refusal is never a failure: the caller writes the asset's fallback instead. Nothing here
touches the network.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from assembly import sidecar

CONTRACT = "eleven-quota/v1"
PATH_ENV = "ASSEMBLY_ELEVEN_QUOTA"
DEFAULT_PATH = Path.home() / ".local" / "share" / "producer" / "elevenlabs-quota.json"
MAX_AGE = timedelta(hours=24)
# Credits per second of audio until a call of that kind has been measured (gen/v1.1
# `credits_measured: true`): ElevenLabs' rate for sound effects, a guess for music.
DEFAULT_RATE = {"sound": 40.0, "music": 20.0}
AUTO_SOUND_S = 5.0  # a sound with no duration: the API picks one; budget this much
SKIP_DIRS = {".git", "node_modules", ".venv", "__pycache__", "target"}


class NoCall(Exception):
    """No call may be made; the message says why, for the fallback line."""


@dataclass(frozen=True)
class Allowance:
    project: str
    root: Path
    cost: float  # what this call is expected to use
    may_spend: float  # the project's left minus its calls since the quota file


def path() -> Path:
    found = os.environ.get(PATH_ENV)
    return Path(found) if found else DEFAULT_PATH


def seconds_of(kind: str, parameters: dict[str, Any]) -> float | None:
    """The length a request asks for, in seconds; None for a sound of the API's own length."""
    if kind == "music":
        return float(parameters["length_ms"]) / 1000
    duration = parameters.get("duration_s")
    return None if duration is None else float(duration)


def sidecars(root: Path) -> Iterator[dict[str, Any]]:
    """Every readable ``*.gen.json`` under ``root``, skipping tool folders."""
    for top, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
        for name in names:
            if not name.endswith(sidecar.SUFFIX):
                continue
            try:
                doc = json.loads((Path(top) / name).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(doc, dict):
                yield doc


def _date(value: Any) -> datetime | None:
    try:
        moment = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def rate(root: Path, kind: str) -> float:
    """Credits per second for ``kind``, measured from the calls under ``root`` whose credits
    were read from the counter; the default rate when there are none."""
    credits = seconds = 0.0
    for doc in sidecars(root):
        if doc.get("kind") != kind or doc.get("credits_measured") is not True:
            continue
        try:
            length = seconds_of(kind, doc.get("parameters") or {})
        except (KeyError, TypeError, ValueError):
            continue
        if length is None or length <= 0:
            continue
        credits += float(doc.get("credits") or 0)
        seconds += float(length)
    return credits / seconds if seconds and credits else DEFAULT_RATE[kind]


def estimate(root: Path, kind: str, seconds: float | None) -> float:
    """What a call of ``kind`` and length is expected to use, in credits."""
    length = AUTO_SOUND_S if seconds is None else seconds
    return round(rate(root, kind) * length, 1)


def spent_since(root: Path, moment: datetime) -> float:
    """Credits of the sidecars under ``root`` dated after ``moment``."""
    total = 0.0
    for doc in sidecars(root):
        date = _date(doc.get("date"))
        credits = doc.get("credits")
        if date is not None and date > moment and isinstance(credits, int | float):
            total += float(credits)
    return total


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value)


def check(
    folder: Path,
    kind: str,
    seconds: float | None,
    *,
    quota_file: Path | None = None,
    now: datetime | None = None,
) -> Allowance:
    """The allowance for one call from ``folder``, or ``NoCall`` saying why there is none."""
    source = quota_file or path()
    try:
        doc = json.loads(Path(source).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise NoCall(
            f"no quota file {source} (the producer's `producer eleven` writes it)"
        ) from None
    except (OSError, ValueError) as err:
        raise NoCall(f"the quota file {source} cannot be read: {err}") from None
    if not isinstance(doc, dict) or doc.get("contract") != CONTRACT:
        raise NoCall(f"the quota file {source} is not {CONTRACT}")
    updated = _date(doc.get("updated"))
    if updated is None:
        raise NoCall(f"the quota file {source} has no readable `updated`")
    age = (now or datetime.now(UTC)) - updated
    if age > MAX_AGE:
        raise NoCall(f"the quota file is {age.total_seconds() / 3600:.0f} h old (over 24 h)")
    account_left = _number(doc.get("account_left"))
    if account_left is None:
        raise NoCall("the quota file has no readable `account_left`")

    here = Path(folder).resolve()
    best: tuple[str, Path, dict[str, Any]] | None = None
    projects = doc.get("projects")
    for name, item in projects.items() if isinstance(projects, dict) else []:
        if not isinstance(item, dict) or not isinstance(item.get("root"), str):
            continue
        root = Path(item["root"]).expanduser().resolve()
        if (here == root or root in here.parents) and (
            best is None or len(root.parts) > len(best[1].parts)
        ):
            best = (str(name), root, item)
    if best is None:
        raise NoCall(f"no project in the quota file has the folder {here}")
    name, root, item = best
    left = _number(item.get("left"))
    if left is None:
        raise NoCall(f"the quota file has no readable `left` for {name}")

    cost = estimate(root, kind, seconds)
    may = min(left, account_left) - spent_since(root, updated)
    if may < cost:
        raise NoCall(
            f"too few credits: {name} may spend {max(may, 0):.0f} now, "
            f"this {kind} needs about {cost:.0f}"
        )
    return Allowance(name, root, cost, may)
