"""The two single-effect palette bodies carried under native upload subtype 0x58."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from .. import load_generated_class
from ..converters import Rgb
from ..frame import child, rgb_node, serialize

Direct = load_generated_class("direct_palette_diy", "DirectPaletteDiy")
Sized = load_generated_class("sized_palette_diy", "SizedPaletteDiy")


@dataclass(frozen=True)
class Retrace:
    quantity: int


@dataclass(frozen=True)
class Spray:
    style: int
    injections: int
    interval: int


@dataclass(frozen=True)
class Streamer:
    direction: int
    reverse: bool


@dataclass(frozen=True)
class Glimmer:
    density: int


@dataclass(frozen=True)
class StarFlash:
    density: int
    background: Rgb


@dataclass(frozen=True)
class PileUp:
    direction: int
    return_flag: bool


type DirectParameters = Retrace | Spray | Streamer | Glimmer | StarFlash | PileUp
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


def direct_body(speed: int, palette: Sequence[Rgb], parameters: DirectParameters) -> bytes:
    root = Direct()
    root.speed = speed
    match parameters:
        case Retrace(quantity):
            root.variant = Direct.Effect.retrace
            node = child(Direct.Retrace, root)
            node.quantity = quantity
        case Spray(style, injections, interval):
            root.variant = Direct.Effect.spray
            node = child(Direct.Spray, root)
            node.style, node.injections, node.interval = style, injections, interval
        case Streamer(direction, reverse):
            root.variant = Direct.Effect.streamer
            node = child(Direct.Streamer, root)
            node.direction, node.reverse = direction, int(reverse)
        case Glimmer(density):
            root.variant = Direct.Effect.glimmer
            node = child(Direct.Glimmer, root)
            node.density = density
        case StarFlash(density, background):
            root.variant = Direct.Effect.star_flash
            node = child(Direct.StarFlash, root)
            node.density, node.background = density, rgb_node(node, background)
        case PileUp(direction, return_flag):
            root.variant = Direct.Effect.pile_up
            node = child(Direct.PileUp, root)
            node.direction, node.return_flag = direction, int(return_flag)
    root.parameters = node
    _palette(root, palette)
    return serialize(root, root.size_without_parameters + node.encoded_size)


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
