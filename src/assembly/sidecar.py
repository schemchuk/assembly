"""The `gen/v1` sidecar (ADR 012): ``<name>.gen.json`` next to a generated WAV.

It holds where the file came from (source, model, prompt, parameters, account plan, date),
what it cost and its SHA-256. This module reads and checks it; the generation commands write
it (G03). Nothing here touches the network.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from functools import cache
from pathlib import Path

from jsonschema import Draft202012Validator

SCHEMA_DIR = Path(__file__).resolve().parents[2] / "schema"
SUFFIX = ".gen.json"


@cache
def validator() -> Draft202012Validator:
    schema = json.loads((SCHEMA_DIR / "gen.v1.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def path_for(audio: Path) -> Path:
    """Where the sidecar of ``audio`` lives: ``generated/sfx/hit.wav`` -> ``.../hit.gen.json``."""
    audio = Path(audio)
    return audio.with_name(audio.stem + SUFFIX)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def problems(where: str, audio: Path) -> Iterator[str]:
    """Problems of the sidecar of ``audio``, each led by ``where`` (the asset's name)."""
    side = path_for(audio)
    try:
        doc = json.loads(side.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        yield f"{where}: sidecar {side.name!r} cannot be read: {err}"
        return
    errors = sorted(validator().iter_errors(doc), key=lambda e: list(map(str, e.absolute_path)))
    for error in errors:
        field = ".".join(map(str, error.absolute_path))
        yield f"{where}: sidecar {side.name!r}: {field + ': ' if field else ''}{error.message}"
    if errors:
        return
    if doc["sha256"] != sha256_file(audio):
        yield f"{where}: sidecar {side.name!r} hash differs from {audio.name!r}"
