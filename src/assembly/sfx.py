"""`assembly sfx` (G04): make a sound effect once, keep it by its id, print its entry.

A sound lives at ``<assets folder>/generated/sfx/<id>.wav`` with its ``.gen.json`` sidecar
(ADR 012). An id whose files exist and match the request is reused with no call and no key
read; a changed request needs ``force``. The consumer's ``assets.yaml`` is never edited: the
entry to add is printed.

A call is made only within the folder's quota (``assembly.quota``, T23). No quota or any
refusal of the API is never a failure: nothing is made, the outcome says why, and the entry
carries the sound's ``fallback`` so the render plays that one in its place.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from assembly import generate, quota, sidecar
from assembly.generate import GenerationError, Generator

ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")  # the plan's sound text, lower case, `-`
FOLDER = Path("generated") / "sfx"
MIN_DURATION_S, MAX_DURATION_S = 0.5, 30.0  # the API's range (vendored skill sound-effects)


class SfxError(Exception):
    """The request is refused or failed; nothing was written."""


@dataclass(frozen=True)
class Request:
    id: str
    prompt: str
    duration_s: float | None = None
    loop: bool = False
    fallback: str | None = None  # plays in its place; not part of what is asked of the API

    @property
    def parameters(self) -> dict[str, Any]:
        return {"duration_s": self.duration_s, "loop": self.loop}


@dataclass(frozen=True)
class Outcome:
    request: Request
    reused: bool
    entry: dict[str, Any]
    no_call: str | None = None  # why nothing was made: the fallback plays in its place


def validate(request: Request) -> None:
    if not ID.match(request.id):
        raise SfxError(f"{request.id!r}: an id is lower case words joined by '-' (a-z, 0-9)")
    if not request.prompt.strip():
        raise SfxError(f"{request.id!r}: the prompt is empty")
    d = request.duration_s
    if d is not None and not MIN_DURATION_S <= d <= MAX_DURATION_S:
        raise SfxError(
            f"{request.id!r}: duration {d} s is outside {MIN_DURATION_S}-{MAX_DURATION_S} s"
        )
    if request.fallback == request.id:
        raise SfxError(f"{request.id!r}: the fallback is the sound itself")


def wav_path(assets: Path, sound_id: str) -> Path:
    return Path(assets) / FOLDER / f"{sound_id}.wav"


def entry_for(request: Request, licence: str, fallback: str | None = None) -> dict[str, Any]:
    """The ``sounds:`` entry to add, path relative to the assets folder."""
    entry: dict[str, Any] = {
        "id": request.id,
        "audio": (FOLDER / f"{request.id}.wav").as_posix(),
        "source": "ElevenLabs sound effects (generated)",
        "licence": licence,
        "commercial": True,
        "ai_generated": True,
    }
    if fallback:
        entry["fallback"] = fallback
    return entry


def existing(assets: Path, request: Request) -> dict[str, Any] | None:
    """The sidecar of the sound if it is already made. None: nothing there. A file that is
    there but whose sidecar is missing or broken is an error, never silently replaced."""
    wav = wav_path(assets, request.id)
    side = sidecar.path_for(wav)
    if not wav.exists() and not side.exists():
        return None
    problems = list(sidecar.problems(f"sound {request.id!r}", wav)) if wav.exists() else []
    if not wav.exists() or problems:
        why = problems[0] if problems else f"{wav.name} is missing"
        raise SfxError(f"{why}; use --force to make it again")
    return json.loads(side.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def make(
    assets: Path,
    request: Request,
    *,
    force: bool = False,
    generator: Callable[[], Generator] | None = None,
    quota_file: Path | None = None,
) -> Outcome:
    """Make the sound, or reuse it. ``generator`` is built only when a call is needed and
    the quota allows it; the request's ``fallback`` is the sound the entry names to play in
    its place.
    Raises ``SfxError`` only for a wrong request."""
    validate(request)
    fallback = request.fallback
    assets = Path(assets)
    found = None if force else existing(assets, request)
    if found is not None:
        if found["prompt"] != request.prompt or found["parameters"] != request.parameters:
            raise SfxError(
                f"{request.id!r} was made from another request "
                f"(prompt {found['prompt']!r}, {found['parameters']}); use --force to replace it"
            )
        return Outcome(request, True, entry_for(request, found["licence"], fallback))
    pending = entry_for(request, generate.PENDING_LICENCE, fallback)
    try:
        allowance = quota.check(assets, "sound", request.duration_s, quota_file=quota_file)
    except quota.NoCall as err:
        return Outcome(request, False, pending, str(err))
    try:
        make_generator = generator or (lambda: generate.default_generator(assets))
        made = make_generator().sound(
            request.prompt, duration_s=request.duration_s, loop=request.loop
        )
        generate.save(
            made,
            kind="sound",
            asset_id=request.id,
            prompt=request.prompt,
            wav_path=wav_path(assets, request.id),
            rate=quota.rate(allowance.root, "sound"),
        )
    except GenerationError as err:
        return Outcome(request, False, pending, str(err))
    return Outcome(request, False, entry_for(request, made.licence, fallback))


def read_list(path: Path) -> list[Request]:
    """A consumer's sound list: ``sounds:`` of ``{id, prompt, duration?, loop?, fallback?}``."""
    try:
        doc = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as err:
        raise SfxError(f"cannot read the sound list {path}: {err}") from None
    items = doc.get("sounds") if isinstance(doc, dict) else None
    if not isinstance(items, list) or not items:
        raise SfxError(f"{path}: expected a non-empty `sounds:` list")
    requests: list[Request] = []
    seen: set[str] = set()
    for index, item in enumerate(items, 1):
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            raise SfxError(f"{path}: sound {index} has no id")
        prompt, duration, loop = item.get("prompt"), item.get("duration"), item.get("loop", False)
        fallback = item.get("fallback")
        if fallback is not None and not isinstance(fallback, str):
            raise SfxError(f"{path}: sound {item['id']!r}: fallback must be a sound id")
        if not isinstance(prompt, str):
            raise SfxError(f"{path}: sound {item['id']!r} has no prompt")
        if duration is not None and (
            isinstance(duration, bool) or not isinstance(duration, int | float)
        ):
            raise SfxError(f"{path}: sound {item['id']!r}: duration must be a number")
        if not isinstance(loop, bool):
            raise SfxError(f"{path}: sound {item['id']!r}: loop must be true or false")
        if item["id"] in seen:
            raise SfxError(f"{path}: duplicate id {item['id']!r}")
        seen.add(item["id"])
        requests.append(
            Request(
                item["id"], prompt, None if duration is None else float(duration), loop, fallback
            )
        )
    return requests
