"""The sized single-effect palette body carried under native upload subtype 0x58."""

from collections.abc import Sequence
from typing import Any

from .. import load_generated_class
from ..converters import Rgb
from ..frame import rgb_node, serialize

Sized = load_generated_class("sized_palette_diy", "SizedPaletteDiy")


type SizedVariant = int
type SizedDirection = int

SIZED_VARIANT_MAX = max(Sized.Effect)
SIZED_SPEED_MIN = 1
SIZED_SPEED_MAX = 100
SIZED_SPEED_DEFAULT = 50
SIZED_PALETTE_MAX = 8


def sized_directions(variant: SizedVariant) -> tuple[str, ...]:
    body = Sized()
    body.variant = Sized.Effect(variant)
    return tuple(item.name for item in Sized.Movement) if body.has_direction else ()


def sized_body(
    variant: SizedVariant, speed: int, palette: Sequence[Rgb], *, direction: SizedDirection | None = None
) -> bytes:
    root = Sized()
    root.variant, root.speed = Sized.Effect(variant), speed
    if root.has_direction != (direction is not None):
        raise ValueError("this effect must supply direction only when its body includes it")
    root.direction = Sized.Movement(direction) if direction is not None else None
    _palette(root, palette)
    root.len_body = root.body_size
    return serialize(root, root.encoded_size)


def _palette(root: Any, palette: Sequence[Rgb]) -> None:
    root.num_colours = len(palette)
    root.colours = [rgb_node(root, rgb) for rgb in palette]
