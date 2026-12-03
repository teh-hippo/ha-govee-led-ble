"""Writer for uploaded effect bodies, framed as A3 uploads."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from ...protocol_imports import load_generated_class
from ...transport import fragment_a3
from ..converters import Rgb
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


def _child(struct_type: Any, parent: Any) -> Any:
    return struct_type(None, parent, parent._root)


def _rgb(parent: Any, rgb: Rgb) -> Any:
    colour = _child(SharedValues.Rgb, parent)
    colour.red, colour.green, colour.blue = rgb
    return colour


@dataclass(frozen=True)
class Movement:
    packed: int
    interval: int
    speed: int


@dataclass(frozen=True)
class Layer:
    """One layer of a layered effect, in wire order; packed bytes are packed by the caller."""

    applied_area: int
    select_type: int
    select_params: tuple[int, int]
    layer_flags: int
    brightness: tuple[tuple[int, int, int, int, int, int], ...]  # scope start, end, order, speed, retentions
    direction_distribution: int
    colour_speed: int
    colour_retention: int
    palette: tuple[Rgb, ...]
    movements: tuple[Movement, Movement]  # selected area, overall
    priority: int
    excess: bytes


def layered_effect(layers: Sequence[Layer], geometry: SceneGeometry | None) -> list[bytes]:
    """Upload authored layers (subtype 2), fitted to the installed geometry like a catalogue scene."""
    root = EffectBodies.LayeredEffect()
    root.num_records = len(layers)
    root.records = []
    for layer in layers:
        record = _child(EffectBodies.LayerRecord, root)
        body = record.body = _child(SharedValues.EffectLayer, record)
        body.applied_area, body.select_type = layer.applied_area, SharedValues.SelectType(layer.select_type)
        body.select_param_1, body.select_param_2 = layer.select_params
        body.layer_flags = layer.layer_flags
        body.num_brightness_blocks = len(layer.brightness)
        body.brightness_blocks = []
        for start, end, order, speed, brightest, darkest in layer.brightness:
            block = _child(SharedValues.BrightnessBlock, body)
            block.scope_start, block.scope_end, block.order = start, end, SharedValues.BrightnessOrder(order)
            block.speed, block.brightest_retention, block.darkest_retention = speed, brightest, darkest
            body.brightness_blocks.append(block)
        body.direction_distribution = layer.direction_distribution
        body.colour_speed, body.colour_retention = layer.colour_speed, layer.colour_retention
        body.num_palette = len(layer.palette)
        body.palette = [_rgb(body, colour) for colour in layer.palette]
        for name, movement in zip(("selected_area_movement", "overall_movement"), layer.movements, strict=True):
            node = _child(SharedValues.Movement, body)
            node.packed, node.interval, node.speed = movement.packed, movement.interval, movement.speed
            setattr(body, name, node)
        body.priority, body.excess = layer.priority, layer.excess
        record.len_body = 17 + 6 * len(layer.brightness) + 3 * len(layer.palette) + len(layer.excess)
        root.records.append(record)
    root.padding = []
    param = serialize(root, 1 + sum(1 + record.len_body for record in root.records))
    return layered_scene(param, (), None, geometry)


def paint_diy(
    effect: int, speed: int, brightness: int, background: Rgb, groups: Sequence[tuple[Rgb, Sequence[int]]]
) -> list[bytes]:
    """Upload a painted DIY body (subtype 3): groups of zero-based segments sharing one fill."""
    root = EffectBodies.PaintDiy()
    root.effect, root.speed, root.brightness = EffectBodies.PaintEffect(effect), speed, brightness
    root.background = _rgb(root, background)
    root.num_groups = len(groups)
    root.groups = []
    for fill, segments in groups:
        group = _child(EffectBodies.PaintGroup, root)
        group.num_segment_indices, group.fill, group.segment_indices = len(segments), _rgb(group, fill), list(segments)
        root.groups.append(group)
    root.padding = []
    return fragment_a3(3, serialize(root, 7 + sum(4 + len(segments) for _fill, segments in groups)))


def palette_diy(pairs: Sequence[tuple[int, int]], speed: int, palette: Sequence[Rgb], *, combined: bool) -> list[bytes]:
    """Upload a palette DIY body (subtype 4): one family and variant, or a combination (family 0xff)."""
    root = EffectBodies.PaletteDiy()
    root.family = 0xFF if combined else pairs[0][0]
    body = root.body = _child(EffectBodies.CombinedDiy if combined else EffectBodies.SingleDiy, root)
    body.variant, body.speed = 0 if combined else pairs[0][1], speed
    body.len_palette = 3 * len(palette)
    body.palette = _child(EffectBodies.DiyPalette, body)
    body.palette.colours = [_rgb(body.palette, colour) for colour in palette]
    if combined:
        body.seqlen = 2 * len(pairs)
        body.pairs = []
        for family, variant in pairs:
            pair = _child(EffectBodies.FamilyVariant, body)
            pair.family, pair.variant = family, variant
            body.pairs.append(pair)
    body.padding = []
    return fragment_a3(4, serialize(root, 4 + 3 * len(palette) + (1 + 2 * len(pairs) if combined else 0)))


def palette_scene(param: bytes) -> list[bytes]:
    """Upload a type-1 catalogue scene."""
    return fragment_a3(1, serialize(_parse(EffectBodies.PaletteScene, param), len(param)))


def music_body(body: bytes) -> list[bytes]:
    """Upload a music companion body."""
    return fragment_a3(0x41, serialize(_parse(EffectBodies.MusicBody, body), len(body)))
