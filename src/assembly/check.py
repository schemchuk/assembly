"""`assembly check`: plan x assets x adapter capabilities, before any frame is drawn.

Every problem names the shot id and the field, e.g. ``shot 's3': move: 'orbit' is not
rendered by remotion-2d``. All problems are collected, so one run shows everything to fix.

Matching rules:
- ``frame[].who`` is a hero id, except where the hero is ``off_screen`` (heard, not drawn).
- ``line_ids[]`` are voice line ids. A line's speaker in frame takes the line's ``pose``
  (default ``talking``): the hero must list it and the adapter must draw it.
- ``sound`` is the director's short description of what is heard; the project names the
  sound by it: lower case, every run of other characters a ``-`` ("plate scrape" ->
  ``plate-scrape``). A text that gives no such id (e.g. not Latin) or an id the assets do
  not hold is refused by name, with the ids the assets have (T24).
- ``format.aspect`` needs a profile of that aspect in the assets.
- ``place`` (shotplan/v1.3) is a scene id: the shot is drawn on that scene.
- ``transition: end`` closes the reel, so only the last shot may carry it: a shot after it
  could only be shown by ignoring the plan.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

from assembly import mix
from assembly.assets import Assets, parts_of
from assembly.capabilities import FIELDS, MOVEMENT_NEEDS, Capabilities
from assembly.plan import Plan

DEFAULT_POSE = "talking"  # a speaker's pose when the line names none


def line_pose(line: dict[str, Any]) -> str:
    pose: str = line.get("pose", DEFAULT_POSE)
    return pose


def sound_id(text: str) -> str:
    """The sound id a plan's ``sound`` text asks for."""
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


SHOWN_IDS = 5  # how many of the assets' sound ids a refusal names


def sound_problem(where: str, text: str, sounds: dict[str, Any]) -> str | None:
    """Why a shot's ``sound`` text names no sound of the assets, else None (T24)."""
    wanted = sound_id(text)
    if wanted in sounds:
        return None
    ids = sorted(sounds)
    have = ", ".join(ids[:SHOWN_IDS]) + (", ..." if len(ids) > SHOWN_IDS else "")
    have = f"the assets have: {have}" if ids else "the assets have no sounds"
    if not wanted:
        said = "is not a sound id"
    else:
        said = f"names sound {wanted!r}, not in the assets"
    return (
        f"{where}: sound: {text!r} {said}; the plan must use the project's sound ids "
        f"(director `sounds`); {have}"
    )


def check(plan: Plan, assets: Assets, capabilities: Capabilities) -> list[str]:
    """Every reason the plan cannot be rendered with these assets and this adapter."""
    return list(_problems(plan, assets, capabilities))


def warnings(plan: Plan, assets: Assets) -> list[str]:
    """What will be missing or replaced at render time, though the render will succeed: a
    generated sound or bed whose file is not there yet (ADR 011). Not a failure."""
    found: list[str] = []
    sounds = assets.by_id("sounds")
    seen: set[str] = set()
    for shot in plan.shots:
        if "sound" not in shot or (wanted := sound_id(shot["sound"])) not in sounds:
            continue
        if wanted in seen:
            continue
        seen.add(wanted)
        item, reason = mix.playable(assets, wanted)
        if reason is not None:
            found.append(
                f"shot {shot['id']!r}: sound {wanted!r}: {reason}; "
                + (f"the render plays {item['id']!r} instead" if item else "the render skips it")
            )
    beds = assets.items("music")
    bed = beds[0] if beds else None
    if bed is not None and not assets.resolve(bed["audio"]).is_file():
        item, _ = mix.playable(assets, bed["fallback"]) if "fallback" in bed else (None, None)
        found.append(
            f"music {bed['id']!r}: file {bed['audio']!r} not found; the render "
            + (f"plays {item['id']!r} instead" if item else "has no music")
        )
    return found


def _problems(plan: Plan, assets: Assets, caps: Capabilities) -> Iterator[str]:
    aspect = plan.doc["format"]["aspect"]
    if not any(p["aspect"] == aspect for p in assets.doc["profiles"].values()):
        yield f"plan: format.aspect: no profile of aspect {aspect} in the assets"
    heroes = assets.by_id("heroes")
    lines = assets.by_id("voice")
    sounds = assets.by_id("sounds")
    scenes = assets.by_id("scenes")
    last = len(plan.shots) - 1
    yield from _act_problems(plan, assets, caps)
    for number, shot in enumerate(plan.shots):
        where = f"shot {shot['id']!r}"
        if "place" in shot and shot["place"] not in scenes:
            yield f"{where}: place: no scene {shot['place']!r} in the assets"
        if shot.get("transition") == "end" and number != last:
            yield f"{where}: transition: 'end' only closes the last shot"
        for field in FIELDS:
            value = shot.get(field)
            if value is not None and not caps.supports(field, value):
                yield f"{where}: {field}: {value!r} is not rendered by {caps.adapter}"
        for index, member in enumerate(shot["frame"]):
            if member["where"] != "off_screen" and member["who"] not in heroes:
                yield f"{where}: frame[{index}].who: hero {member['who']!r} not in the assets"
        for index, line_id in enumerate(shot.get("line_ids", [])):
            if line_id not in lines:
                yield f"{where}: line_ids[{index}]: line {line_id!r} not in the assets"
                continue
            yield from _pose_problems(
                f"{where}: line_ids[{index}]", lines[line_id], shot, heroes, caps
            )
        if "sound" in shot:
            problem = sound_problem(where, shot["sound"], sounds)
            if problem is not None:
                yield problem


def _pose_problems(
    where: str,
    line: dict[str, Any],
    shot: dict[str, Any],
    heroes: dict[str, dict[str, Any]],
    caps: Capabilities,
) -> Iterator[str]:
    """The speaker, when drawn in this shot, must have the line's pose and the adapter too."""
    drawn = {m["who"] for m in shot["frame"] if m["where"] != "off_screen"}
    who = line.get("who")
    if who not in drawn or who not in heroes:
        return
    pose = line_pose(line)
    if pose not in caps.poses:
        yield f"{where}: pose {pose!r} of line {line['id']!r} is not drawn by {caps.adapter}"
    elif pose not in heroes[who]["poses"]:
        yield f"{where}: hero {who!r} has no pose {pose!r} (line {line['id']!r})"


def _act_problems(plan: Plan, assets: Assets, caps: Capabilities) -> Iterator[str]:
    """assets/v1.5 acts: the shot exists and shows the hero, the adapter interprets the
    movement, and the hero has the parts that movement turns (a hero without legs cannot
    walk). The hero listing the movement is the loader's rule."""
    shots = {shot["id"]: shot for shot in plan.shots}
    heroes = assets.by_id("heroes")
    for index, act in enumerate(assets.items("acts")):
        where = f"act #{index + 1}"
        who, move = act["hero"], act["move"]
        shot = shots.get(act["shot"])
        if shot is None:
            yield f"{where}: shot {act['shot']!r} not in the plan"
        elif not any(m["who"] == who and m["where"] != "off_screen" for m in shot["frame"]):
            yield f"{where}: hero {who!r} is not drawn in shot {act['shot']!r}"
        if move not in caps.movements:
            yield f"{where}: movement {move!r} is not rendered by {caps.adapter}"
            continue
        needs = MOVEMENT_NEEDS.get(move, ())
        parts = parts_of(heroes[who])
        if needs and not any(part.startswith(needs) for part in parts):
            yield f"{where}: hero {who!r} has no {' or '.join(needs)} part to {move} with"
