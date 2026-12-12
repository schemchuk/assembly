"""The `assets/v1` loader (ADR 002): validate a project's assets YAML and resolve its files.

Every problem names the asset it belongs to, e.g. ``hero 'ann': no licence``. All problems
of a file are collected and raised together, so one run shows everything to fix. Nothing is
rendered and nothing is written.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cache
from pathlib import Path, PurePosixPath
from typing import Any

import yaml
from jsonschema import Draft202012Validator, ValidationError

from assembly import sidecar

SCHEMA_DIR = Path(__file__).resolve().parents[2] / "schema"
CONTRACT = re.compile(r"^assets/v(\d+)(?:\.\d+)?$")

# List key in the YAML -> how one of its assets is named in a problem.
KINDS = {
    "heroes": "hero",
    "scenes": "scene",
    "stills": "still",
    "clips": "clip",
    "voice": "voice line",
    "sounds": "sound",
    "music": "music",
}
# Fields holding a file path, per kind (scene layers are handled on their own).
FILE_FIELDS = {
    "heroes": ("svg",),
    "scenes": ("image",),
    "stills": ("image",),
    "clips": ("video",),
    "voice": ("audio",),
    "sounds": ("audio",),
    "music": ("audio",),
}
QUADRUPED_LEGS = 4  # a hero with this many `leg*` parts is four-legged (T18)
GENERATED = ("sounds", "music")  # kinds a generation command may make (ADR 012)
HERO_PARTS = (
    "legs",
    "arm-back",
    "body",
    "head",
    "eyes-open",
    "eyes-closed",
    "mouth-closed",
    "mouth-open",
    "mouth-wide",
    "arm-front",
)
# What a movement phase may hold besides turns of parts (assets/v1.5).
PHASE_WHOLE = ("lift", "sway", "turn")
# The part a turn goes around, when the rig names it by one of its shoulder / neck points.
FIXED_PIVOTS = {"head": "neck", "arm-front": "front", "arm-back": "back"}
SVG_ID = re.compile(r"""\bid\s*=\s*["']([^"']+)["']""")


class AssetsError(Exception):
    """The assets YAML is refused; ``problems`` holds one line per problem."""

    def __init__(self, source: Path, problems: list[str]) -> None:
        self.source = source
        self.problems = problems
        super().__init__(f"{source}: " + "; ".join(problems))


@dataclass(frozen=True)
class Assets:
    """A validated assets file. ``doc`` is the YAML as read; paths in it stay relative."""

    source: Path
    root: Path
    doc: dict[str, Any]

    def items(self, kind: str) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = self.doc.get(kind, [])
        return items

    def by_id(self, kind: str) -> dict[str, dict[str, Any]]:
        return {item["id"]: item for item in self.items(kind)}

    def resolve(self, rel: str) -> Path:
        """Absolute path of a file named in the YAML (already checked by the loader)."""
        return (self.source.parent / rel).resolve()


@cache
def validator() -> Draft202012Validator:
    schema = json.loads((SCHEMA_DIR / "assets.v1.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def load(source: Path, *, root: Path | None = None, check_files: bool = True) -> Assets:
    """Read and check an assets YAML.

    ``root`` is the project folder no path may leave (default: the YAML's folder).
    With ``check_files`` every named file must exist and hero SVGs must carry the part ids.
    Raises AssetsError naming each refused asset.
    """
    source = Path(source).resolve()
    root = (Path(root) if root else source.parent).resolve()
    try:
        doc = yaml.safe_load(source.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as err:
        raise AssetsError(source, [f"cannot read: {err}"]) from err
    if not isinstance(doc, dict):
        raise AssetsError(source, ["not a mapping"])
    contract = CONTRACT.match(str(doc.get("contract", "")))
    if not contract or contract.group(1) != "1":
        raise AssetsError(source, [f"unknown contract {doc.get('contract')!r}, expected assets/v1"])

    problems = [schema_problem(doc, err) for err in schema_errors(doc)]
    if not problems:
        problems = list(rule_problems(doc, source, root, check_files))
    if problems:
        raise AssetsError(source, problems)
    return Assets(source=source, root=root, doc=doc)


def schema_errors(doc: dict[str, Any]) -> list[ValidationError]:
    """Schema errors in document order. When the shared rights part of an asset fails, its
    fields also show up as "unevaluated"; that echo is dropped, the real error stays."""
    errors = sorted(validator().iter_errors(doc), key=lambda e: list(map(str, e.absolute_path)))
    real = {tuple(e.absolute_path) for e in errors if e.validator != "unevaluatedProperties"}
    return [
        e
        for e in errors
        if e.validator != "unevaluatedProperties" or tuple(e.absolute_path) not in real
    ]


def label(doc: dict[str, Any], kind: str, index: int) -> str:
    item = doc[kind][index]
    name = item.get("id") if isinstance(item, dict) else None
    return f"{KINDS[kind]} {name!r}" if name else f"{KINDS[kind]} #{index + 1}"


def schema_problem(doc: dict[str, Any], err: ValidationError) -> str:
    path = list(err.absolute_path)
    if len(path) >= 2 and path[0] in KINDS and isinstance(path[1], int):
        where, rest = label(doc, str(path[0]), path[1]), path[2:]
    elif len(path) >= 2 and path[0] == "acts" and isinstance(path[1], int):
        where, rest = f"act #{path[1] + 1}", path[2:]
    elif len(path) >= 2 and path[0] == "profiles":
        where, rest = f"profile {path[1]!r}", path[2:]
    else:
        where, rest = "assets", path
    if err.validator == "required" and not rest:
        missing = re.match(r"'([^']+)'", err.message)
        if missing and missing.group(1) == "licence":
            return f"{where}: no licence"
    field = ".".join(map(str, rest))
    return f"{where}: {field + ': ' if field else ''}{err.message}"


def rule_problems(
    doc: dict[str, Any], source: Path, root: Path, check_files: bool
) -> Iterator[str]:
    """Checks JSON Schema cannot express: rights, unique ids, paths, words, aspect."""
    for name, profile in doc["profiles"].items():
        aw, ah = map(int, profile["aspect"].split(":"))
        if profile["width"] * ah != profile["height"] * aw:
            yield (
                f"profile {name!r}: {profile['width']}x{profile['height']} "
                f"is not {profile['aspect']}"
            )
    for kind in KINDS:
        seen: set[str] = set()
        for index, item in enumerate(doc.get(kind, [])):
            where = label(doc, kind, index)
            if item["id"] in seen:
                yield f"{where}: duplicate id"
            seen.add(item["id"])
            if not item["commercial"]:
                yield f"{where}: licence {item['licence']!r} forbids commercial use"
            paths = [item[field] for field in FILE_FIELDS[kind]]
            paths += [layer["image"] for layer in item.get("layers", [])]
            paths += [view["svg"] for view in item.get("views", {}).values()]
            # A generated file may be absent: the render falls back (ADR 011), the check warns.
            wants_file = check_files and not (kind in GENERATED and claims_generated(item))
            for rel in paths:
                yield from path_problems(where, rel, source, root, wants_file)
            if kind == "heroes":
                yield from rig_problems(where, item)
                yield from view_problems(where, item, source, root, check_files)
            if kind == "heroes" and check_files:
                yield from hero_part_problems(where, item, source, root)
            if kind == "scenes":
                yield from layer_problems(where, item)
            if kind in GENERATED:
                yield from fallback_problems(where, doc, kind, item)
                if check_files:
                    yield from generated_problems(where, item, source, root)
            if kind == "music" and item.get("end_s", float("inf")) <= item.get("start_s", 0):
                yield f"{where}: end_s must be after start_s"
            if kind == "voice" and "words" in item:
                yield from word_problems(where, item["text"], item["words"])
    yield from act_problems(doc)


def act_problems(doc: dict[str, Any]) -> Iterator[str]:
    """assets/v1.5: an act names a hero of the project and a movement that hero lists."""
    heroes = {hero["id"]: hero for hero in doc.get("heroes", [])}
    for index, act in enumerate(doc.get("acts", [])):
        where = f"act #{index + 1}"
        hero = heroes.get(act["hero"])
        if hero is None:
            yield f"{where}: hero {act['hero']!r} not in the assets"
        elif act["move"] not in hero.get("moves", {}):
            yield f"{where}: hero {act['hero']!r} does not list movement {act['move']!r}"
        elif "from" in act and hero.get("facing") == "front":
            yield from act_view_problems(where, act, hero)


# Where a crossing hero stands: x and feet as shares of the frame (the engine's `stage.ts`).
SLOTS = {
    "background": (0.5, 0.72),
    "left": (0.27, 0.9),
    "center": (0.5, 0.9),
    "right": (0.73, 0.9),
    "foreground": (0.5, 1.04),
}


def view_of(start: str, end: str) -> str:
    """The view of a hero crossing from `start` to `end` (T20): sideways across the frame is
    `side`, toward the viewer `front`, away from the viewer `back` (the engine's `viewOf`)."""
    (x0, y0), (x1, y1) = SLOTS[start], SLOTS[end]
    if abs(x1 - x0) >= 0.05:
        return "side"
    return "back" if y1 < y0 else "front"


def act_view_problems(where: str, act: dict[str, Any], hero: dict[str, Any]) -> Iterator[str]:
    """A hero that faces the viewer needs the view its crossing shows, with the movement."""
    name = view_of(act["from"], act["to"])
    if name == "front":
        return
    view = hero.get("views", {}).get(name)
    way = f"{act['from']} to {act['to']}"
    if view is None:
        yield (
            f"{where}: hero {act['hero']!r} faces the viewer and has no {name!r} view, so "
            f"crossing {way} would slide it sideways"
        )
    elif act["move"] not in view.get("moves", {}):
        yield (
            f"{where}: the {name!r} view of hero {act['hero']!r} does not list "
            f"movement {act['move']!r}"
        )


def view_problems(
    where: str, hero: dict[str, Any], source: Path, root: Path, check_files: bool
) -> Iterator[str]:
    """assets/v1.5: a view has the hero's viewbox, and its own parts, points and movements are
    as sound as the hero's; its SVG lacks no part id."""
    if hero.get("views") and hero.get("facing") != "front":
        yield f"{where}: views need facing: front"
    for name, view in hero.get("views", {}).items():
        here = f"{where}: view {name!r}"
        if view["rig"]["viewbox"] != hero["rig"]["viewbox"]:
            yield f"{here}: rig.viewbox must equal the hero's {hero['rig']['viewbox']}"
        yield from rig_problems(here, view)
        if check_files:
            yield from hero_part_problems(here, view, source, root)


def path_problems(
    where: str, rel: str, source: Path, root: Path, check_files: bool
) -> Iterator[str]:
    if PurePosixPath(rel).is_absolute() or re.match(r"^[A-Za-z]:", rel) or "\\" in rel:
        yield f"{where}: path {rel!r} must be relative to the YAML, with / separators"
        return
    full = (source.parent / rel).resolve()
    if not full.is_relative_to(root):
        yield f"{where}: path {rel!r} leaves the project folder"
    elif check_files and not full.is_file():
        yield f"{where}: file {rel!r} not found"


def parts_of(hero: dict[str, Any]) -> tuple[str, ...]:
    """The part ids of a hero: its own list (assets/v1.5) or the five-pose list."""
    return tuple(hero.get("parts") or HERO_PARTS)


def hero_part_problems(where: str, hero: dict[str, Any], source: Path, root: Path) -> Iterator[str]:
    rel = hero["svg"]
    full = (source.parent / rel).resolve()
    if not full.is_relative_to(root) or not full.is_file():
        return  # already reported by path_problems
    ids = set(SVG_ID.findall(full.read_text(encoding="utf-8", errors="replace")))
    missing = [part for part in parts_of(hero) if part not in ids]
    if missing:
        yield f"{where}: SVG {rel!r} lacks part ids {', '.join(missing)}"


def rig_problems(where: str, hero: dict[str, Any]) -> Iterator[str]:
    """assets/v1.5: points belong to listed parts, and a movement turns only listed parts that
    have a pivot (the hero's neck, front or back point, or `points[part].pivot`)."""
    parts = set(parts_of(hero))
    rig = hero["rig"]
    points = rig.get("points", {})
    for part, joints in points.items():
        if part not in parts:
            yield f"{where}: rig.points names {part!r}, which is not a part of the hero"
        parent = joints.get("parent")
        if parent is not None and parent not in parts:
            yield f"{where}: rig.points.{part}.parent {parent!r} is not a part of the hero"
        elif (
            parent is not None
            and parent not in FIXED_PIVOTS
            and "pivot" not in points.get(parent, {})
        ):
            yield f"{where}: rig.points.{part}.parent {parent!r} has no pivot"
        own = joints.get("own")
        if own is not None:
            moves = hero.get("moves", {})
            if own not in moves:
                yield f"{where}: rig.points.{part}.own {own!r} is not a movement of the hero"
            else:
                if moves[own].get("loop") is False:
                    yield f"{where}: rig.points.{part}.own {own!r} must loop (loop: false)"
                if not any(part in phase for phase in moves[own]["phases"]):
                    yield f"{where}: rig.points.{part}.own {own!r} does not turn {part!r}"
            if "pivot" not in joints:
                yield f"{where}: rig.points.{part}.own needs rig.points.{part}.pivot"
    legs = [part for part in parts_of(hero) if part.startswith("leg")]
    walk = hero.get("moves", {}).get("walk")
    if walk is not None and not legs:
        # A hero without legs (T22) cannot walk: a flyer lists `fly` instead.
        yield f"{where}: move 'walk' needs a leg part; a hero without legs flies (move 'fly')"
    if len(legs) >= QUADRUPED_LEGS and walk is not None:
        # A four-legged hero (T18): its walk turns every leg, else a leg stands frozen.
        for leg in legs:
            if not any(leg in phase for phase in walk["phases"]):
                yield f"{where}: move 'walk' of a four-legged hero does not turn {leg!r}"
    for name, move in hero.get("moves", {}).items():
        if len(move["phases"]) > move["cycle"]:
            count = len(move["phases"])
            yield f"{where}: move {name!r}: {count} phases need a cycle of at least {count}"
        turned: list[str] = []
        for phase in move["phases"]:
            turned += [key for key in phase if key not in PHASE_WHOLE and key not in turned]
        for part in turned:
            if part not in parts:
                yield f"{where}: move {name!r} turns {part!r}, which is not a part of the hero"
            elif part in FIXED_PIVOTS:
                if FIXED_PIVOTS[part] not in rig:
                    need = FIXED_PIVOTS[part]
                    yield f"{where}: move {name!r} turns {part!r} but rig.{need} is missing"
            elif "pivot" not in points.get(part, {}):
                need = f"rig.points.{part}.pivot"
                yield f"{where}: move {name!r} turns {part!r} but {need} is missing"


def layer_problems(where: str, scene: dict[str, Any]) -> Iterator[str]:
    layers = scene.get("layers", [])
    given = [("depth" in layer) for layer in layers]
    if any(given) and not all(given):
        yield f"{where}: layers: give depth on every layer or on none"
    depths = [layer["depth"] for layer in layers if "depth" in layer]
    if depths != sorted(depths, reverse=True):
        yield f"{where}: layers: back to front means depth goes from far (1) to near (0)"


def word_problems(where: str, text: str, words: list[dict[str, Any]]) -> Iterator[str]:
    joined = " ".join(word["text"] for word in words)
    if joined != " ".join(text.split()):
        yield f"{where}: word timings do not spell the text verbatim"
    previous = 0.0
    for word in words:
        if word["end_s"] < word["start_s"] or word["start_s"] < previous:
            yield f"{where}: word {word['text']!r} at {word['start_s']}s is out of order"
            return
        previous = word["start_s"]


def fallback_problems(
    where: str, doc: dict[str, Any], kind: str, item: dict[str, Any]
) -> Iterator[str]:
    """A fallback names another sound of the project, never the asset itself."""
    name = item.get("fallback")
    if name is None:
        return
    if kind == "sounds" and name == item["id"]:
        yield f"{where}: fallback is the sound itself"
    elif name not in {sound["id"] for sound in doc.get("sounds", [])}:
        yield f"{where}: fallback {name!r} is not a sound of the project"


def claims_generated(item: dict[str, Any]) -> bool:
    """A sound or music entry says it is generated: it names ElevenLabs as its source or
    its file lies in a ``generated`` folder."""
    return (
        item["source"].strip().lower().startswith("elevenlabs")
        or "generated" in (PurePosixPath(item["audio"]).parts[:-1])
    )


def generated_problems(where: str, item: dict[str, Any], source: Path, root: Path) -> Iterator[str]:
    """ADR 012: a generated file has a sidecar that matches it, and says so in its entry.

    An entry is generated when its file has a sidecar, or when it says it comes from
    ElevenLabs or lies in a ``generated`` folder."""
    rel = item["audio"]
    full = (source.parent / rel).resolve()
    if not full.is_relative_to(root) or not full.is_file():
        return  # absent: the render falls back, the check warns
    has_sidecar = sidecar.path_for(full).is_file()
    claims = claims_generated(item)
    if not has_sidecar:
        if claims:
            yield f"{where}: generated file {rel!r} has no sidecar {sidecar.path_for(full).name!r}"
        return
    if not item["ai_generated"]:
        yield f"{where}: ai_generated is false but {rel!r} has a sidecar (generated file)"
    yield from sidecar.problems(where, full)
