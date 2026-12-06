"""Writer for uploaded effect bodies, framed as A3 uploads."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .. import load_generated_class
from ..converters import Rgb
from ..frame import SharedValues, child, parse, parse_child, rgb_node, serialize
from ..transport import fragment_a1, fragment_a3

EffectBodies = load_generated_class("effect_bodies", "EffectBodies")
Selectors = load_generated_class("selectors", "Selectors")
Subtype = EffectBodies.UploadSubtype

FULL_WIDTH_TENTHS = 10  # an applied area this wide covers the whole strip
A1_DIY_SLOT = 0xFE  # sent before every A1 palette DIY body (a1_upload_body.unknown_slot)
_SEGMENT_MIN_ICS = 2  # a segment selection needs this many ICs per segment
_SPARE_ICS = 2  # a custom gap or a movement interval spans every IC but these
_RANDOM_MAX = 25  # most ICs a random selection lights
_QUANTITY_BYTES = 2  # segment and continuous selections carry a big-endian quantity in their two parameters

# Serialised sizes, needed before writing; each counts the schema fields named beside it.
_RGB = 3
_PAIR = 2  # family_variant
_BLOCK = 6  # brightness_block
_LAYER_FIXED = 17  # effect_layer without its brightness blocks, palette and excess
_PAINT_HEAD = 3 + _RGB + 1  # effect, speed, brightness, background, num_groups
_PAINT_GROUP_HEAD = 1 + _RGB  # num_segment_indices, fill
_DIY_HEAD = 4  # family, variant, speed, len_palette
_MUSIC_HEAD = 2  # mode, num_palette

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
    """Installed geometry a layered scene is fitted to, and whether the lamp takes full scene layer options."""

    physical_ic_count: int
    full_layer_options: bool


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


def _area_ics(layer: Any, ic: int) -> int:
    width = layer.applied_area.width_tenths or FULL_WIDTH_TENTHS
    return ic if width == FULL_WIDTH_TENTHS else ic // FULL_WIDTH_TENTHS * width


def _fit(layer: Any, ic: int) -> None:
    """Clamp selections and movement to the installed ICs."""
    area_ic = _area_ics(layer, ic)
    kind = int(layer.select_type)
    if area_ic < (_SEGMENT_MIN_ICS if kind == _SEGMENT else 1 if kind in (_CONTINUOUS, _RANDOM, _CUSTOM) else 0):
        layer.applied_area.width_tenths = FULL_WIDTH_TENTHS
        area_ic = ic
    p1, p2 = layer.select_param_1, layer.select_param_2
    if kind in (_SEGMENT, _CONTINUOUS):
        quantity = int.from_bytes((p1, p2), "big")
        quantity = min(quantity, area_ic // _SEGMENT_MIN_ICS if kind == _SEGMENT else area_ic)
        p1, p2 = quantity.to_bytes(_QUANTITY_BYTES, "big")
    elif kind == _RANDOM and p1 > min(area_ic, _RANDOM_MAX):
        p1, p2 = min(area_ic, _RANDOM_MAX), min(p2, area_ic, _RANDOM_MAX)
    elif kind == _CUSTOM:
        p1, p2 = min(p1, area_ic), min(p2, max(0, area_ic - _SPARE_ICS))
    layer.select_type, layer.select_param_1, layer.select_param_2 = SharedValues.SelectType(kind), p1, p2
    for movement in (layer.selected_area_movement, layer.overall_movement):
        movement.interval = min(movement.interval, max(0, ic - _SPARE_ICS))


def _older_layer_options(layer: Any, ic: int) -> None:
    """Fold options a lamp without full scene layer options lacks into ones it has."""
    if int(layer.select_type) == _CUSTOM:
        area_ic, chosen = _area_ics(layer, ic), layer.select_param_1
        pieces = max(1, min(max(1, area_ic // _SEGMENT_MIN_ICS), area_ic // chosen)) if chosen else 1
        layer.select_type = SharedValues.SelectType(_SEGMENT)
        layer.select_param_1, layer.select_param_2 = pieces.to_bytes(_QUANTITY_BYTES, "big")
    distribution = layer.distribution
    distribution.backwards = False
    if distribution.method == _GRADIENT_GROUPS:
        distribution.method = _GROUPS
    layer.layer_flags.brightness_algorithm = 0


def layered_scene(
    param: bytes, pages: Sequence[SpeedPage], speed_index: int | None, geometry: SceneGeometry | None
) -> list[bytes]:
    """Upload a type-2 catalogue scene with its speed and geometry applied."""
    root = parse(EffectBodies.LayeredEffect, param)
    layers = [record.body for record in root.records]
    if speed_index is not None:
        _apply_speed(layers, pages, speed_index)
    if geometry is not None:
        for layer in layers:
            _fit(layer, geometry.physical_ic_count)
            if not geometry.full_layer_options:
                _older_layer_options(layer, geometry.physical_ic_count)
    return fragment_a3(Subtype.layered_effect, serialize(root, len(param)))


@dataclass(frozen=True)
class Movement:
    flags: int  # a packed movement_flags byte
    interval: int
    speed: int


@dataclass(frozen=True)
class Layer:
    """One layer of a layered effect, in wire order; one-byte structs arrive packed (`frame.pack`)."""

    applied_area: int
    select_type: int
    select_params: tuple[int, int]
    layer_flags: int
    brightness: tuple[tuple[int, int, int, int, int, int], ...]  # scope start, end, order, speed, retentions
    distribution: int
    colour_speed: int
    colour_retention: int
    palette: tuple[Rgb, ...]
    movements: tuple[Movement, Movement]  # selected area, overall
    priority: int
    excess: bytes


def layered_effect(layers: Sequence[Layer], geometry: SceneGeometry | None) -> list[bytes]:
    """Upload authored layers, fitted to the installed geometry like a catalogue scene."""
    root = EffectBodies.LayeredEffect()
    root.num_records = len(layers)
    root.records = []
    for layer in layers:
        record = child(EffectBodies.LayerRecord, root)
        body = record.body = child(SharedValues.EffectLayer, record)
        body.applied_area = parse_child(SharedValues.AppliedArea, body, bytes((layer.applied_area,)))
        body.select_type = SharedValues.SelectType(layer.select_type)
        body.select_param_1, body.select_param_2 = layer.select_params
        body.layer_flags = parse_child(SharedValues.LayerFlags, body, bytes((layer.layer_flags,)))
        body.num_brightness_blocks = len(layer.brightness)
        body.brightness_blocks = []
        for start, end, order, speed, brightest, darkest in layer.brightness:
            block = child(SharedValues.BrightnessBlock, body)
            block.scope_start, block.scope_end, block.order = start, end, SharedValues.BrightnessOrder(order)
            block.speed, block.brightest_retention, block.darkest_retention = speed, brightest, darkest
            body.brightness_blocks.append(block)
        body.distribution = parse_child(SharedValues.Distribution, body, bytes((layer.distribution,)))
        body.colour_speed, body.colour_retention = layer.colour_speed, layer.colour_retention
        body.num_palette = len(layer.palette)
        body.palette = [rgb_node(body, colour) for colour in layer.palette]
        for name, movement in zip(("selected_area_movement", "overall_movement"), layer.movements, strict=True):
            node = child(SharedValues.Movement, body)
            node.flags = parse_child(SharedValues.MovementFlags, node, bytes((movement.flags,)))
            node.interval, node.speed = movement.interval, movement.speed
            setattr(body, name, node)
        body.priority, body.excess = layer.priority, layer.excess
        record.len_body = _LAYER_FIXED + _BLOCK * len(layer.brightness) + _RGB * len(layer.palette) + len(layer.excess)
        root.records.append(record)
    root.padding = []
    param = serialize(root, 1 + sum(1 + record.len_body for record in root.records))  # num_records, len_body each
    return layered_scene(param, (), None, geometry)


def paint_diy(
    effect: int, speed: int, brightness: int, background: Rgb, groups: Sequence[tuple[Rgb, Sequence[int]]]
) -> list[bytes]:
    """Upload a painted DIY body: groups of zero-based segments sharing one fill."""
    root = EffectBodies.PaintDiy()
    root.effect, root.speed, root.brightness = EffectBodies.PaintEffect(effect), speed, brightness
    root.background = rgb_node(root, background)
    root.num_groups = len(groups)
    root.groups = []
    for fill, segments in groups:
        group = child(EffectBodies.PaintGroup, root)
        group.num_segment_indices, group.fill, group.segment_indices = (
            len(segments),
            rgb_node(group, fill),
            list(segments),
        )
        root.groups.append(group)
    root.padding = []
    size = _PAINT_HEAD + sum(_PAINT_GROUP_HEAD + len(segments) for _fill, segments in groups)
    return fragment_a3(Subtype.paint_diy, serialize(root, size))


def palette_diy(pairs: Sequence[tuple[int, int]], speed: int, palette: Sequence[Rgb], *, combined: bool) -> list[bytes]:
    """Upload a palette DIY body: one family and variant, or a combination of them."""
    return fragment_a3(Subtype.palette_diy, palette_diy_body(pairs, speed, palette, combined=combined))


def palette_diy_a1(
    pairs: Sequence[tuple[int, int]], speed: int, palette: Sequence[Rgb], *, combined: bool
) -> list[bytes]:
    """Upload a palette DIY body in A1 frames; this writer carries one family and variant only."""
    if combined:
        raise ValueError("this writer takes one palette DIY effect at a time")
    return fragment_a1(bytes([A1_DIY_SLOT]) + palette_diy_body(pairs, speed, palette, combined=False))


def palette_diy_body(pairs: Sequence[tuple[int, int]], speed: int, palette: Sequence[Rgb], *, combined: bool) -> bytes:
    root = EffectBodies.PaletteDiy()
    root.family = EffectBodies.DiyFamily.combined if combined else pairs[0][0]
    body = root.body = child(EffectBodies.CombinedDiy if combined else EffectBodies.SingleDiy, root)
    body.variant, body.speed = 0 if combined else pairs[0][1], speed
    body.len_palette = _RGB * len(palette)
    body.palette = child(EffectBodies.DiyPalette, body)
    body.palette.colours = [rgb_node(body.palette, colour) for colour in palette]
    if combined:
        body.seqlen = _PAIR * len(pairs)
        body.pairs = []
        for family, variant in pairs:
            pair = child(EffectBodies.FamilyVariant, body)
            pair.family, pair.variant = family, variant
            body.pairs.append(pair)
    body.padding = []
    size = _DIY_HEAD + body.len_palette + (1 + body.seqlen if combined else 0)  # seqlen, pairs
    return serialize(root, size)


def palette_scene(param: bytes) -> list[bytes]:
    """Upload a type-1 catalogue scene."""
    return fragment_a3(Subtype.palette_scene, serialize(parse(EffectBodies.PaletteScene, param), len(param)))


def music_body(code: int, palette: Sequence[Rgb], settings: Mapping[str, int | Rgb]) -> list[bytes]:
    """Upload a music mode's preset: its palette, then its settings by the names the schema gives them."""
    root = EffectBodies.MusicBody()
    root.mode = Selectors.MusicMode(code)
    root.num_palette = len(palette)
    root.palette = [rgb_node(root, colour) for colour in palette]
    tail = root.tail = child(getattr(EffectBodies, f"{root.mode.name.title().replace('_', '')}Tail"), root)
    for name, value in settings.items():
        setattr(tail, name, rgb_node(tail, value) if isinstance(value, tuple) else value)
    root.padding = []
    size = _MUSIC_HEAD + _RGB * len(palette) + sum(_RGB if isinstance(v, tuple) else 1 for v in settings.values())
    return fragment_a3(Subtype.music_body, serialize(root, size))
