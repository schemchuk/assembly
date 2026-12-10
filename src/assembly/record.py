"""The `render/v1` record (ADR 003): ``<video>.render.json`` next to the output, written at the
end of every run, good or failed. This module builds its parts, validates, writes and reads
it; the render itself (T10) fills it in.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
from collections.abc import Iterable
from datetime import UTC, datetime
from functools import cache
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator

from assembly.assets import KINDS, Assets

SCHEMA_DIR = Path(__file__).resolve().parents[2] / "schema"
CONTRACT = "render/v1.2"
MAJOR = re.compile(r"^render/v(\d+)(?:\.\d+)?$")
SUFFIX = ".render.json"
# assets/v1 list key -> record kind ("voice line" reads well in a problem, "voice" in data).
RECORD_KIND = {kind: name.split()[0] for kind, name in KINDS.items()}
# The fields of one run, its time and its machine: two renders of the same plan and assets
# agree on every other field, the output hash included (spec AC 2).
RUN_FIELDS = ("render_id", "started_at", "finished_at", "wall_minutes", "machine")


class RecordError(Exception):
    """A record is refused; ``problems`` holds one line per problem."""

    def __init__(self, source: str, problems: list[str]) -> None:
        self.source = source
        self.problems = problems
        super().__init__(f"{source}: " + "; ".join(problems))


@cache
def validator() -> Draft202012Validator:
    schema = json.loads((SCHEMA_DIR / "render.v1.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def record_path(video: Path) -> Path:
    """Where the record of ``video`` lives: ``reel.mp4`` -> ``reel.mp4.render.json``."""
    video = Path(video)
    return video if video.name.endswith(SUFFIX) else video.with_name(video.name + SUFFIX)


def sha256_files(paths: Iterable[Path]) -> str:
    """SHA-256 over the bytes of the files, in the order given."""
    digest = hashlib.sha256()
    for path in paths:
        with Path(path).open("rb") as handle:
            for chunk in iter(lambda: handle.read(1 << 20), b""):
                digest.update(chunk)
    return digest.hexdigest()


def stable(record: dict[str, Any]) -> dict[str, Any]:
    """The record without its run fields: what the same inputs always render to."""
    return {key: value for key, value in record.items() if key not in RUN_FIELDS}


def new_render_id(now: datetime | None = None) -> str:
    stamp = (now or datetime.now(UTC)).strftime("%Y%m%dT%H%M%SZ")
    return f"r-{stamp}-{secrets.token_hex(3)}"


def plan_ref(plan: Path) -> tuple[dict[str, Any], str | None]:
    """The record's ``plan`` part (id copied from the plan, hash of its file) and the
    plan's contract. Reading only: the plan is checked in T04."""
    plan = Path(plan)
    doc = yaml.safe_load(plan.read_text(encoding="utf-8"))  # JSON is YAML
    if not isinstance(doc, dict) or not isinstance(doc.get("id"), str):
        raise RecordError(str(plan), ["plan has no id"])
    contract = doc.get("contract")
    return {"id": doc["id"], "hash": sha256_files([plan])}, (
        contract if isinstance(contract, str) else None
    )


def asset_entries(assets: Assets) -> list[dict[str, Any]]:
    """Every asset of a loaded assets file with its file hash and rights.

    Assembly uses only assets that passed the loader, so ``commercial`` is always true here;
    it is still recorded, as the producer reads it from the record."""
    entries = []
    for kind, record_kind in RECORD_KIND.items():
        for item in assets.items(kind):
            files = [item[field] for field in ("svg", "image", "video", "audio") if field in item]
            files += [layer["image"] for layer in item.get("layers", [])]
            if not all(assets.resolve(rel).is_file() for rel in files):
                continue  # a generated file nobody made: the record's `fallbacks` names it
            entries.append(
                {
                    "kind": record_kind,
                    "id": item["id"],
                    "hash": sha256_files(assets.resolve(rel) for rel in files),
                    "source": item["source"],
                    "licence": item["licence"],
                    "commercial": item["commercial"],
                    "ai_generated": item["ai_generated"],
                    "third_party": item["licence"].strip().lower() != "own",
                }
            )
    return entries


def act_entries(assets: Assets) -> list[dict[str, Any]]:
    """Every movement the assets make a hero play (assets/v1.5 ``acts``), with the crossing
    (``from``, ``to``) when it has one, in the assets' order."""
    keys = ("hero", "move", "shot", "from", "to")
    return [{key: act[key] for key in keys if key in act} for act in assets.items("acts")]


def problems(record: Any) -> list[str]:
    if not isinstance(record, dict):
        return ["not a JSON object"]
    major = MAJOR.match(str(record.get("contract", "")))
    if not major or major.group(1) != "1":
        return [f"unknown contract {record.get('contract')!r}, expected render/v1"]
    errors = sorted(validator().iter_errors(record), key=lambda e: list(map(str, e.path)))
    found = [f"{'.'.join(map(str, e.path)) or 'record'}: {e.message}" for e in errors]
    if found:
        return found
    try:
        start = datetime.fromisoformat(record["started_at"])
        end = datetime.fromisoformat(record["finished_at"])
    except ValueError as err:
        return [f"time: {err}"]
    if start.tzinfo is None or end.tzinfo is None:
        return ["time: started_at and finished_at need a time zone"]
    if end < start:
        return ["time: finished_at is before started_at"]
    return []


def validate(record: Any, source: str = "record") -> None:
    found = problems(record)
    if found:
        raise RecordError(source, found)


def write(record: dict[str, Any], video: Path) -> Path:
    """Validate and write the record of ``video`` next to it; returns the record's path.
    The file is replaced in one step, so a reader never sees half a record."""
    target = record_path(video)
    validate(record, str(target))
    temp = target.with_name(f".{target.name}.{os.getpid()}.tmp")
    temp.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temp, target)
    return target


def read(path: Path) -> dict[str, Any]:
    """Read and validate a record, given the video or the record file itself."""
    target = record_path(path)
    try:
        record = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        raise RecordError(str(target), [f"cannot read: {err}"]) from err
    validate(record, str(target))
    result: dict[str, Any] = record
    return result


def describe(record: dict[str, Any]) -> str:
    """The record for people: what was rendered, how it went, what it is made of."""
    out = record["output"]
    lines = [
        f"{out['file']}: {record['status']}"
        + (", release blocked" if record["release_blocked"] else ""),
        f"project {record['project']}, plan {record['plan']['id']}, render {record['render_id']}",
        f"engine {record['engine']['name']} {record['engine']['version']}, "
        f"assembly {record['assembly_version']}",
    ]
    if out["width"] and out["height"]:
        lines.append(
            f"{out['duration_s']} s, {out['aspect']}, {out['width']}x{out['height']}, "
            f"{out['fps']} fps"
        )
    lines.append(
        f"{record['started_at']} on {record['machine']}, {record['wall_minutes']} min, "
        f"{record['cost_eur']} EUR"
    )
    for shot in record["retimed"]:
        lines.append(f"retimed {shot['shot_id']}: {shot['planned_s']} s -> {shot['real_s']} s")
    for fail in record["failures"]:
        shot = f" shot {fail['shot_id']}" if fail["shot_id"] else ""
        lines.append(f"failed at {fail['stage']}{shot}: {fail['reason']}")
    for asset in record["assets"]:
        flags = (("AI", asset["ai_generated"]), ("third-party", asset["third_party"]))
        marks = [mark for mark, on in flags if on]
        if marks:
            lines.append(
                f"{' '.join(marks)} {asset['kind']} {asset['id']}: {asset['licence']}, "
                f"{asset['source']}"
            )
    return "\n".join(lines)
