"""Plan intake: read a `shotplan/v1` with the schema from the director's live clone.

The schema is the director's and is never copied here (architecture part 2). Assembly pins
the major: a plan of another major is refused by name before any other check.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

MAJOR = "1"
CONTRACT = re.compile(r"^shotplan/v(\d+)(?:\.\d+)?$")
DIRECTOR_ENV = "ASSEMBLY_DIRECTOR"
DEFAULT_DIRECTOR = Path.home() / ".local" / "share" / "director"


class PlanError(Exception):
    """The plan is refused; ``problems`` holds one line per problem."""

    def __init__(self, source: Path, problems: list[str]) -> None:
        self.source = source
        self.problems = problems
        super().__init__(f"{source}: " + "; ".join(problems))


@dataclass(frozen=True)
class Plan:
    """A plan that passed the director's schema. ``doc`` is the JSON as read."""

    source: Path
    doc: dict[str, Any]

    @property
    def id(self) -> str:
        plan_id: str = self.doc["id"]
        return plan_id

    @property
    def shots(self) -> list[dict[str, Any]]:
        shots: list[dict[str, Any]] = self.doc["shots"]
        return shots


def director_root(director: Path | None = None) -> Path:
    """The director's clone: the argument, else $ASSEMBLY_DIRECTOR, else the live clone."""
    if director:
        return Path(director).expanduser()
    env = os.environ.get(DIRECTOR_ENV)
    return Path(env).expanduser() if env else DEFAULT_DIRECTOR


def schema_path(director: Path | None = None) -> Path:
    return director_root(director) / "schema" / f"shotplan.v{MAJOR}.json"


@cache
def _validator(path: Path) -> Draft202012Validator:
    schema = json.loads(path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def validator(director: Path | None = None) -> Draft202012Validator:
    path = schema_path(director).resolve()
    if not path.is_file():
        raise FileNotFoundError(
            f"shotplan/v{MAJOR} schema not found at {path}; "
            f"clone the director there or set {DIRECTOR_ENV}"
        )
    return _validator(path)


def load(source: Path, *, director: Path | None = None) -> Plan:
    """Read a plan and validate it against the director's schema. Raises PlanError."""
    source = Path(source).resolve()
    try:
        doc = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        raise PlanError(source, [f"cannot read: {err}"]) from err
    if not isinstance(doc, dict):
        raise PlanError(source, ["not a JSON object"])
    contract = CONTRACT.match(str(doc.get("contract", "")))
    if not contract or contract.group(1) != MAJOR:
        raise PlanError(
            source, [f"unknown contract {doc.get('contract')!r}, expected shotplan/v{MAJOR}"]
        )
    try:
        check = validator(director)
    except (OSError, ValueError) as err:
        raise PlanError(source, [str(err)]) from err
    errors = sorted(check.iter_errors(doc), key=lambda e: list(map(str, e.absolute_path)))
    if errors:
        raise PlanError(
            source, [schema_problem(doc, err.absolute_path, err.message) for err in errors]
        )
    return Plan(source=source, doc=doc)


def schema_problem(doc: dict[str, Any], path: Any, message: str) -> str:
    parts = list(path)
    if len(parts) >= 2 and parts[0] == "shots" and isinstance(parts[1], int):
        shot = doc["shots"][parts[1]]
        name = shot.get("id") if isinstance(shot, dict) else None
        where = f"shot {name!r}" if name else f"shot #{parts[1] + 1}"
        parts = parts[2:]
    else:
        where = "plan"
    field = ".".join(map(str, parts))
    return f"{where}: {field + ': ' if field else ''}{message}"
