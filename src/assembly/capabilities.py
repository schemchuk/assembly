"""What an adapter can render (ADR 005). A plan asking for anything else fails the check.

The lists name `shotplan/v1` values. A value the director adds later is unsupported until an
adapter declares it, so a new camera move never renders as something else.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

# Plan field -> the capability list that covers it.
FIELDS = {"size": "sizes", "angle": "angles", "move": "moves", "transition": "transitions"}


@dataclass(frozen=True)
class Capabilities:
    """The plan values an adapter renders, per shot field."""

    adapter: str
    sizes: tuple[str, ...]
    angles: tuple[str, ...]
    moves: tuple[str, ...]
    transitions: tuple[str, ...]
    poses: tuple[str, ...]  # hero poses the engine draws (assets/v1 voice line `pose`)
    movements: tuple[str, ...]  # hero movements the engine interprets (assets/v1.5 `acts`)
    views: tuple[str, ...]  # hero views besides the front the engine draws (assets/v1.5, T20)
    rig_features: tuple[str, ...]  # what a rig may ask of the engine (assets/v1.5, T17)

    def supports(self, field: str, value: str) -> bool:
        allowed: tuple[str, ...] = getattr(self, FIELDS[field])
        return value in allowed

    def as_json(self) -> dict[str, Any]:
        return {
            key: list(value) if isinstance(value, tuple) else value
            for key, value in asdict(self).items()
        }


# Remotion 2D v1 (architecture part 5): no overhead, pov, crane or orbit.
REMOTION_2D = Capabilities(
    adapter="remotion-2d",
    sizes=(
        "extreme_wide",
        "wide",
        "full",
        "medium",
        "medium_close",
        "close",
        "extreme_close",
        "insert",
    ),
    angles=("eye", "high", "low", "dutch", "over_shoulder"),
    moves=(
        "static",
        "pan",
        "tilt",
        "push_in",
        "pull_out",
        "zoom",
        "truck",
        "dolly",
        "handheld",
        "whip_pan",
    ),
    transitions=("cut", "match_cut", "smash_cut", "jump_cut", "whip", "dissolve", "fade", "end"),
    poses=("idle", "talking", "point", "shrug", "laugh"),
    movements=(
        "walk",
        "wave",
        "sit",
        "carry",
        "look_around",
        "hands_on_hips",
        "head_shake",
        "fly",
    ),
    views=("side", "back"),
    rig_features=("held_part", "own_animation", "quadruped", "flying"),
)

# What a movement needs of a hero's parts to be drawn at all: some part of the hero whose id
# starts with one of these (a hero without legs cannot walk).
MOVEMENT_NEEDS = {
    "walk": ("leg",),
    "wave": ("arm",),
    "sit": ("leg",),
    "carry": ("arm",),
    "look_around": ("head",),
    "hands_on_hips": ("arm",),
    "head_shake": ("head",),
}

ADAPTERS = {REMOTION_2D.adapter: REMOTION_2D}
DEFAULT = REMOTION_2D
