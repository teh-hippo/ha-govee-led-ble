"""Writer for uploaded effect bodies, framed as A3 uploads."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from ...protocol_imports import load_generated_class
from ...transport import fragment_a3
from ..frame import serialize

EffectBodies = load_generated_class("effect_bodies", "EffectBodies")
SharedValues = load_generated_class("shared_values", "SharedValues")

_SEGMENT, _CONTINUOUS, _RANDOM, _CUSTOM = (int(value) for value in SharedValues.SelectType)
_GRADIENT_GROUPS, _GROUPS = (
    int(SharedValues.ColourDistribution.gradient_groups),
    int(SharedValues.ColourDistribution.groups),
)


@dataclass(frozen=True)
class SpeedPage:
    """Catalogue speed options for one layer; each tuple holds one value per speed index."""

    page: int
    move_in: tuple[int, ...] = ()
    move_all: tuple[int, ...] = ()
    colour_speed: tuple[int, ...] = ()
    brightness: tuple[tuple[int, tuple[int, ...]], ...] = ()  # (block, values)


@dataclass(frozen=True)
class SceneGeometry:
    """Installed geometry a layered scene is fitted to; `v0` selects the older layer format."""

    physical_ic_count: int
    v0: bool


def _parse(struct_type: Any, body: bytes) -> Any:
    parsed = struct_type.from_bytes(body)
    parsed._read()
    return parsed


def _pick(options: tuple[int, ...], index: int) -> int:
    return options[max(0, min(len(options) - 1, index))]


def _apply_speed(layers: list[Any], pages: Sequence[SpeedPage], index: int) -> None:
    for page in pages:
        if not 0 <= page.page < len(layers):
            continue
        layer = layers[page.page]
        if page.move_in:
            layer.selected_area_movement.speed = _pick(page.move_in, index)
        if page.move_all:
            layer.overall_movement.speed = _pick(page.move_all, index)
        if page.colour_speed:
            layer.colour_speed = _pick(page.colour_speed, index)
        for block, values in page.brightness:
            if 0 <= block < len(layer.brightness_blocks) and values:
                layer.brightness_blocks[block].speed = _pick(values, index)


def _fit(layer: Any, geometry: SceneGeometry) -> None:
    """Clamp selections and movement to the installed ICs; v0 also folds unsupported options."""
    ic = geometry.physical_ic_count
    width = layer.applied_area >> 4 or 10
    area_ic = ic if width == 10 else ic // 10 * width
    kind = int(layer.select_type)
    if area_ic < (2 if kind == _SEGMENT else 1 if kind in (_CONTINUOUS, _RANDOM, _CUSTOM) else 0):
        layer.applied_area = 0xA0 | (layer.applied_area & 0x0F)
        area_ic = ic
    p1, p2 = layer.select_param_1, layer.select_param_2
    if kind in (_SEGMENT, _CONTINUOUS):
        quantity = min(p1 << 8 | p2, area_ic // 2 if kind == _SEGMENT else area_ic)
        p1, p2 = quantity >> 8, quantity & 0xFF
    elif kind == _RANDOM and p1 > min(area_ic, 25):
        p1, p2 = min(area_ic, 25), min(p2, area_ic, 25)
    elif kind == _CUSTOM:
        p1, p2 = min(p1, area_ic), min(p2, max(0, area_ic - 2))
        if geometry.v0:
            pieces = max(1, min(max(1, area_ic // 2), area_ic // p1)) if p1 else 1
            kind, p1, p2 = _SEGMENT, pieces >> 8, pieces & 0xFF
    layer.select_type, layer.select_param_1, layer.select_param_2 = SharedValues.SelectType(kind), p1, p2
    if geometry.v0:
        method = layer.direction_distribution & 0x0F
        layer.direction_distribution = (layer.direction_distribution & 0x70) | (
            _GROUPS if method == _GRADIENT_GROUPS else method
        )
        layer.layer_flags &= 0x0F
    for movement in (layer.selected_area_movement, layer.overall_movement):
        movement.interval = min(movement.interval, max(0, ic - 2))


def layered_scene(
    param: bytes, pages: Sequence[SpeedPage], speed_index: int | None, geometry: SceneGeometry | None
) -> list[bytes]:
    """Upload a type-2 catalogue scene with its speed and geometry applied."""
    root = _parse(EffectBodies.LayeredEffect, param)
    layers = [record.body for record in root.records]
    if speed_index is not None:
        _apply_speed(layers, pages, speed_index)
    if geometry is not None:
        for layer in layers:
            _fit(layer, geometry)
    return fragment_a3(2, serialize(root, len(param)))


def palette_scene(param: bytes) -> list[bytes]:
    """Upload a type-1 catalogue scene."""
    return fragment_a3(1, serialize(_parse(EffectBodies.PaletteScene, param), len(param)))


def music_body(body: bytes) -> list[bytes]:
    """Upload a music companion body."""
    return fragment_a3(0x41, serialize(_parse(EffectBodies.MusicBody, body), len(body)))
