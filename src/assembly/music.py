"""`assembly music` (G05): make the music bed of one video once, keep it by its id, print its entry.

The bed is as long as the plan's timeline (``assembly.timing.build``), so the render never
loops or cuts it. It lives at ``<assets folder>/generated/music/<id>.wav`` with its
``.gen.json`` sidecar (ADR 012). An id whose files exist and match the request is reused with
no call and no key read; a changed request needs ``force``. The consumer's ``assets.yaml`` is
never edited: the entry to add is printed.

A call is made only within the folder's quota (``assembly.quota``, T23). No quota, a length
the API cannot make or any refusal of the API is never a failure: nothing is made, the
outcome says why, and the entry carries the bed's ``fallback`` (a sound, or no music).
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from assembly import assets as assets_mod
from assembly import generate, quota, sidecar, timing
from assembly import plan as plan_mod
from assembly.generate import GenerationError, Generator

ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
FOLDER = Path("generated") / "music"
DEFAULT_ID = "bed"
MIN_LENGTH_MS, MAX_LENGTH_MS = 3_000, 600_000  # the API's range (vendored skill music)


class MusicError(Exception):
    """The request is refused or failed; nothing was written."""


@dataclass(frozen=True)
class Request:
    id: str
    brief: str
    length_ms: int
    instrumental: bool = True
    fallback: str | None = None  # a sound played in its place; not asked of the API

    @property
    def parameters(self) -> dict[str, Any]:
        return {"length_ms": self.length_ms, "instrumental": self.instrumental}


@dataclass(frozen=True)
class Outcome:
    request: Request
    reused: bool
    entry: dict[str, Any]
    no_call: str | None = None  # why nothing was made: the fallback plays in its place


def timeline_length_ms(plan_path: Path, assets_path: Path, director: Path | None = None) -> int:
    """The timeline's total length in milliseconds, rounded up to a whole millisecond.

    A shot's sound does not change the length, so a sound the assets lack is no reason to
    refuse the bed (T24): the render's check names it.
    """
    try:
        found_plan = plan_mod.load(plan_path, director=director)
        found_assets = assets_mod.load(assets_path)
        line = timing.build(found_plan, found_assets, director=director, sounds_required=False)
    except plan_mod.PlanError as err:
        raise MusicError("; ".join(f"{err.source}: {p}" for p in err.problems)) from None
    except assets_mod.AssetsError as err:
        raise MusicError("; ".join(f"{err.source}: {p}" for p in err.problems)) from None
    except timing.TimingError as err:
        raise MusicError("; ".join(err.problems)) from None
    return int(-(-line["frames"] * 1000 // line["fps"]))


def validate(request: Request) -> None:
    """A wrong command line: the only refusal that is an error."""
    if not ID.match(request.id):
        raise MusicError(f"{request.id!r}: an id is lower case words joined by '-' (a-z, 0-9)")
    if not request.brief.strip():
        raise MusicError("the brief is empty")


def length_problem(request: Request) -> str | None:
    """Why the API cannot make a bed this long, or None."""
    n = request.length_ms
    if n > MAX_LENGTH_MS:
        return (
            f"the video is {n / 1000:g} s; the longest bed the API makes is "
            f"{MAX_LENGTH_MS // 1000} s (looping a bed comes later)"
        )
    if n < MIN_LENGTH_MS:
        return (
            f"the video is {n / 1000:g} s; the shortest bed the API makes is "
            f"{MIN_LENGTH_MS // 1000} s"
        )
    return None


def wav_path(assets_dir: Path, music_id: str) -> Path:
    return Path(assets_dir) / FOLDER / f"{music_id}.wav"


def entry_for(request: Request, licence: str) -> dict[str, Any]:
    """The ``music:`` entry to add, path relative to the assets folder."""
    entry: dict[str, Any] = {
        "id": request.id,
        "audio": (FOLDER / f"{request.id}.wav").as_posix(),
        "source": "ElevenLabs music (generated)",
        "licence": licence,
        "commercial": True,
        "ai_generated": True,
    }
    if request.fallback:
        entry["fallback"] = request.fallback
    return entry


def existing(assets_dir: Path, request: Request) -> dict[str, Any] | None:
    """The sidecar of the bed if it is already made; None: nothing there. A file that is
    there but whose sidecar is missing or broken is an error, never silently replaced."""
    wav = wav_path(assets_dir, request.id)
    side = sidecar.path_for(wav)
    if not wav.exists() and not side.exists():
        return None
    problems = list(sidecar.problems(f"music {request.id!r}", wav)) if wav.exists() else []
    if not wav.exists() or problems:
        why = problems[0] if problems else f"{wav.name} is missing"
        raise MusicError(f"{why}; use --force to make it again")
    return json.loads(side.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def make(
    assets_dir: Path,
    request: Request,
    *,
    force: bool = False,
    generator: Callable[[], Generator] | None = None,
    quota_file: Path | None = None,
) -> Outcome:
    """Make the bed, or reuse it. ``generator`` is built only when a call is needed and the
    quota allows it. Raises ``MusicError`` only for a wrong request."""
    validate(request)
    assets_dir = Path(assets_dir)
    found = None if force else existing(assets_dir, request)
    if found is not None:
        if found["prompt"] != request.brief or found["parameters"] != request.parameters:
            raise MusicError(
                f"{request.id!r} was made from another request "
                f"(brief {found['prompt']!r}, {found['parameters']}); use --force to replace it"
            )
        return Outcome(request, True, entry_for(request, found["licence"]))
    pending = entry_for(request, generate.PENDING_LICENCE)
    problem = length_problem(request)
    if problem:
        return Outcome(request, False, pending, problem)
    try:
        allowance = quota.check(
            assets_dir, "music", request.length_ms / 1000, quota_file=quota_file
        )
    except quota.NoCall as err:
        return Outcome(request, False, pending, str(err))
    try:
        make_generator = generator or (lambda: generate.default_generator(assets_dir))
        made = make_generator().music(
            request.brief, length_ms=request.length_ms, instrumental=request.instrumental
        )
        generate.save(
            made,
            kind="music",
            asset_id=request.id,
            prompt=request.brief,
            wav_path=wav_path(assets_dir, request.id),
            fit_s=request.length_ms / 1000,
            rate=quota.rate(allowance.root, "music"),
        )
    except GenerationError as err:
        return Outcome(request, False, pending, str(err))
    return Outcome(request, False, entry_for(request, made.licence))
