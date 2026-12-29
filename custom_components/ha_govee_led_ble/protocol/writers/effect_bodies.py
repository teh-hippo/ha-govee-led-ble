"""Writer for uploaded effect bodies, framed as A3 uploads."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .. import load_generated_class
from ..converters import Rgb
from ..frame import SharedValues, child, parse, parse_child, parse_exact, rgb_node, serialize
from ..transport import Upload, fragment_byte_indexed, fragment_counted

EffectBodies = load_generated_class("effect_bodies", "EffectBodies")
Selectors = load_generated_class("selectors", "Selectors")
Subtype = EffectBodies.UploadSubtype


FULL_WIDTH_TENTHS = 10  # an applied area this wide covers the whole strip
FIXED_DIY_DESTINATION = EffectBodies.DiyDestination.fixed

# Serialised sizes, needed before writing; each counts the schema fields named beside it.
_RGB = 3
_PAIR = 2  # family_style
_PAINT_HEAD = 3 + _RGB + 1  # effect, speed, brightness, background, num_groups
_PAINT_GROUP_HEAD = 1 + _RGB  # num_segment_indices, fill
_DIY_HEAD = 4  # family, style, speed, len_palette

SelectType = SharedValues.SelectType


@dataclass(frozen=True)
class QuantitySelection:
    quantity: int
    continuous: bool = False


@dataclass(frozen=True)
class RandomSelection:
    maximum: int
    minimum: int


@dataclass(frozen=True)
class CustomSelection:
    piece_ics: int
    gap_ics: int


type LayerSelection = QuantitySelection | RandomSelection | CustomSelection


def selection_node(selection: LayerSelection, parent: Any = None) -> Any:
    node = SharedValues.LayerSelection() if parent is None else child(SharedValues.LayerSelection, parent)
    if isinstance(selection, QuantitySelection):
        node.select_type = SelectType.select_ic_continuously if selection.continuous else SelectType.segment
        node.parameters = child(SharedValues.QuantitySelection, node)
        node.parameters.quantity = selection.quantity
    elif isinstance(selection, RandomSelection):
        node.select_type = SelectType.select_ic_randomly
        node.parameters = child(SharedValues.RandomSelection, node)
        node.parameters.maximum, node.parameters.minimum = selection.maximum, selection.minimum
    else:
        node.select_type = SelectType.customize_segment
        node.parameters = child(SharedValues.CustomSelection, node)
        node.parameters.piece_ics, node.parameters.gap_ics = selection.piece_ics, selection.gap_ics
    return node


def read_selection(data: bytes) -> LayerSelection:
    node = parse_exact(SharedValues.LayerSelection, data)
    params = node.parameters
    if isinstance(params, SharedValues.QuantitySelection):
        return QuantitySelection(params.quantity, node.select_type == SelectType.select_ic_continuously)
    if isinstance(params, SharedValues.RandomSelection):
        return RandomSelection(params.maximum, params.minimum)
    if isinstance(params, SharedValues.CustomSelection):
        return CustomSelection(params.piece_ics, params.gap_ics)
    raise ValueError("unknown layer selection")


@dataclass(frozen=True)
class SpeedPage:
    """Catalogue speed options for one layer; each tuple holds one value per speed index."""

    page: int
    move_in: tuple[int, ...] = ()
    move_all: tuple[int, ...] = ()
    colour_speed: tuple[int, ...] = ()
    brightness: tuple[tuple[int, tuple[int, ...]], ...] = ()  # (block, values)
    ripple_move: tuple[int, ...] = ()
    ripple_colour: tuple[int, ...] = ()


@dataclass(frozen=True, kw_only=True)
class LayerFit:
    """How far a lamp's authored layers reach on the ICs it has installed."""

    most_random: int  # most ICs a random selection lights
    lights_per_segment: int  # a segment selection needs this many ICs per segment
    spare_lights: int  # a custom gap or a movement interval spans every IC but these


@dataclass(frozen=True)
class SceneGeometry:
    """Installed geometry an authored layered effect is fitted to, and the lamp's rules for fitting it."""

    physical_ic_count: int
    fit: LayerFit


def apply_speed(layers: list[Any], pages: Sequence[SpeedPage], index: int) -> None:
    """Each value a speed option lists replaces the layer's; a list without that option leaves it."""
    for page in pages:
        if not 0 <= page.page < len(layers):
            continue
        layer = layers[page.page]
        if index < len(page.move_in):
            layer.selected_area_movement.speed = page.move_in[index]
        if index < len(page.move_all):
            layer.overall_movement.speed = page.move_all[index]
        if index < len(page.colour_speed):
            layer.colour_speed = page.colour_speed[index]
        for block, values in page.brightness:
            if 0 <= block < len(layer.brightness_blocks) and index < len(values):
                layer.brightness_blocks[block].speed = values[index]


def _area_ics(layer: Any, ic: int) -> int:
    width = layer.applied_area.width_tenths or FULL_WIDTH_TENTHS
    return ic if width == FULL_WIDTH_TENTHS else ic // FULL_WIDTH_TENTHS * width


def _fit(layer: Any, ic: int, fit: LayerFit) -> None:
    """Clamp selections and movement to the installed ICs."""
    area_ic = max(0, _area_ics(layer, ic))
    params = layer.selection.parameters
    if isinstance(params, SharedValues.QuantitySelection):
        limit = area_ic // fit.lights_per_segment if layer.selection.select_type == SelectType.segment else area_ic
        params.quantity = min(params.quantity, limit)
    elif isinstance(params, SharedValues.RandomSelection) and params.maximum > min(area_ic, fit.most_random):
        params.maximum = min(area_ic, fit.most_random)
        params.minimum = min(params.minimum, params.maximum)
    elif isinstance(params, SharedValues.CustomSelection):
        params.piece_ics = min(params.piece_ics, area_ic)
        params.gap_ics = min(params.gap_ics, max(0, area_ic - fit.spare_lights))
    for movement in (layer.selected_area_movement, layer.overall_movement):
        movement.interval = min(movement.interval, max(0, area_ic - fit.spare_lights))


def layered_scene(
    param: bytes, pages: Sequence[SpeedPage], speed_index: int | None, *, compose: bool = False
) -> Upload:
    """Compose carries its upload subtype as the catalogue body's first byte."""
    if compose:
        container = parse(EffectBodies.ComposeScene, param)
        root, size, subtype = container.body, len(container._raw_body), Subtype.compose_scene
    else:
        root, size, subtype = parse(EffectBodies.LayeredEffect, param), len(param), Subtype.layered_effect
    if speed_index is not None:
        apply_speed([record.body for record in root.records], pages, speed_index)
    return Upload(subtype, serialize(root, size))


def graffiti_scene(param: bytes) -> Upload:
    root = parse(EffectBodies.GraffitiScene, param)
    return Upload(Subtype.graffiti_scene, serialize(root.body, len(root._raw_body)))


@dataclass(frozen=True)
class Movement:
    flags: int  # a packed movement_flags byte
    interval: int
    speed: int


@dataclass(frozen=True)
class Layer:
    """One layer of a layered effect, in wire order; one-byte structs arrive packed (`frame.pack`)."""

    applied_area: int
    selection: LayerSelection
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
    """Upload authored layers, fitted to the installed geometry."""
    return fragment_byte_indexed(Subtype.layered_effect, layered_effect_body(layers, geometry))


def layered_effect_body(layers: Sequence[Layer], geometry: SceneGeometry | None) -> bytes:
    """Serialise authored layers without the upload envelope."""
    root = EffectBodies.LayeredEffect()
    root.num_records = len(layers)
    root.records = []
    for layer in layers:
        record = child(EffectBodies.LayerRecord, root)
        body = record.body = child(SharedValues.EffectLayer, record)
        body.applied_area = parse_child(SharedValues.AppliedArea, body, bytes((layer.applied_area,)))
        body.selection = selection_node(layer.selection, body)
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
        record.len_body = body.encoded_size
        root.records.append(record)
    root.padding = []
    if geometry is not None:
        for record in root.records:
            _fit(record.body, geometry.physical_ic_count, geometry.fit)
    return serialize(root, root.header_size + sum(record.encoded_size for record in root.records))


def paint_diy(
    effect: int,
    speed: int,
    brightness: int,
    background: Rgb,
    groups: Sequence[tuple[Rgb, Sequence[int]]],
    *,
    wrap: bool = False,
) -> list[bytes]:
    """Upload a painted DIY body: groups of zero-based segments sharing one fill.  With `wrap`, each count and
    segment keeps only its low byte, so one past 255 is sent as its remainder after 256."""
    if wrap:
        head = bytes((effect, speed, brightness, *background, len(groups) & 0xFF))
        body = b"".join(
            bytes((len(segments) & 0xFF, *fill, *(index & 0xFF for index in segments))) for fill, segments in groups
        )
        return fragment_byte_indexed(Subtype.paint_diy, head + body)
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
    return fragment_byte_indexed(Subtype.paint_diy, serialize(root, size))


def palette_diy(
    pairs: Sequence[tuple[int, int]],
    speed: int,
    palette: Sequence[Rgb],
    *,
    combined: bool,
) -> list[bytes]:
    """Upload a palette DIY body: one family and style, or a combination of them."""
    return fragment_byte_indexed(
        Subtype.palette_diy,
        palette_diy_body(pairs, speed, palette, combined=combined),
    )


def counted_upload_palette_diy(
    pairs: Sequence[tuple[int, int]],
    speed: int,
    palette: Sequence[Rgb],
    *,
    combined: bool,
    slot: int = FIXED_DIY_DESTINATION,
) -> list[bytes]:
    root = EffectBodies.CountedUploadPalette(EffectBodies.DestinationPolicy.unrestricted)
    root.destination = slot
    root.body = child(EffectBodies.PaletteDiy, root)
    length = _fill_palette(root.body, pairs, speed, palette, combined)
    return fragment_counted(serialize(root, 1 + length))


def palette_diy_body(
    pairs: Sequence[tuple[int, int]],
    speed: int,
    palette: Sequence[Rgb],
    *,
    combined: bool,
) -> bytes:
    root = EffectBodies.PaletteDiy()
    return serialize(root, _fill_palette(root, pairs, speed, palette, combined))


def _fill_palette(
    root: Any,
    pairs: Sequence[tuple[int, int]],
    speed: int,
    palette: Sequence[Rgb],
    combined: bool,
) -> int:
    root.family = EffectBodies.DiyFamily.combined if combined else pairs[0][0]
    body = root.body = child(EffectBodies.CombinedDiy if combined else EffectBodies.SingleDiy, root)
    body.style = 0 if combined else pairs[0][1]
    size = _DIY_HEAD
    body.speed = speed
    palette_bytes = _RGB * len(palette)
    size += palette_bytes
    body.len_palette = palette_bytes
    body.palette = child(EffectBodies.DiyPalette, body)
    body.palette.colours = [rgb_node(body.palette, colour) for colour in palette]
    if combined:
        pair_bytes = _PAIR * len(pairs)
        size += 1 + pair_bytes
        body.seqlen = pair_bytes
        body.pairs = []
        for family, style in pairs:
            pair = child(EffectBodies.FamilyStyle, body)
            pair.family, pair.style = family, style
            body.pairs.append(pair)
    body.padding = []
    return size


def palette_scene(param: bytes) -> Upload:
    """Upload a type-1 catalogue scene."""
    return Upload(Subtype.palette_scene, serialize(parse(EffectBodies.PaletteScene, param), len(param)))


def music_body(code: int, palette: Sequence[Rgb], settings: Mapping[str, int | str | Rgb]) -> list[bytes]:
    """Upload a music mode's preset: its palette, then its settings by the names the schema gives them."""
    root = EffectBodies.MusicBody()
    root.mode = Selectors.MusicMode(code)
    root.num_palette = len(palette)
    root.palette = [rgb_node(root, colour) for colour in palette]
    layout = root.layouts.get(root.mode)
    if settings.keys() != (layout[1].keys() if layout else set()):
        raise ValueError("music parameters do not match the selected mode")
    if layout:
        record, fields, _ = layout
        tail = root.tail = child(record, root)
        for name, value in settings.items():
            wire_value = fields[name][value] if isinstance(value, str) else value
            setattr(tail, name, rgb_node(tail, wire_value) if isinstance(wire_value, tuple) else wire_value)
    else:
        root.tail = b""
    root.padding = []
    return fragment_byte_indexed(Subtype.music_body, serialize(root, root.encoded_size))
