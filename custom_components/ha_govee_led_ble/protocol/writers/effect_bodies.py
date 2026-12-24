"""Writer for uploaded effect bodies, framed as A3 uploads."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from .. import load_generated_class
from ..converters import Rgb, segment_mask_lsb
from ..frame import SharedValues, child, parse, parse_child, parse_exact, rgb_node, serialize
from ..transport import fragment_byte_indexed, fragment_early

EffectBodies = load_generated_class("effect_bodies", "EffectBodies")
BulbPalette = load_generated_class("bulb_palette", "BulbPalette")
ChromaticPalette = load_generated_class("chromatic_palette", "ChromaticPalette")
GroupedEffect = load_generated_class("grouped_effect", "GroupedEffect")
Selectors = load_generated_class("selectors", "Selectors")
Subtype = EffectBodies.UploadSubtype
MatrixMarker = load_generated_class("matrix_layers", "MatrixLayers").Marker


FULL_WIDTH_TENTHS = 10  # an applied area this wide covers the whole strip
FIXED_DIY_DESTINATION = EffectBodies.DiyDestination.fixed
_SEGMENT_MIN_ICS = 2  # a segment selection needs this many ICs per segment
_SPARE_ICS = 2  # a custom gap or a movement interval spans every IC but these
_RANDOM_MAX = 25  # most ICs a random selection lights

# Serialised sizes, needed before writing; each counts the schema fields named beside it.
_RGB = 3
_PAIR = 2  # family_variant
_PAINT_HEAD = 3 + _RGB + 1  # effect, speed, brightness, background, num_groups
_PAINT_GROUP_HEAD = 1 + _RGB  # num_segment_indices, fill
_DIY_HEAD = 4  # family, variant, speed, len_palette
_STRIKE_HEAD = 5  # family, speed, len_palette and two family parameters
_STRIKE_PARAMETERS = ("parameter_min", "parameter_max")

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


def curtain_scene(param: bytes) -> list[bytes]:
    """Replace the catalogue marker with the single-panel upload subtype."""
    if not param[1:]:
        raise ValueError("empty curtain scene")
    marker = EffectBodies.CurtainMarker(param[0])
    subtype = Subtype.curtain_picture if marker is EffectBodies.CurtainMarker.picture else Subtype.curtain_animation
    return fragment_byte_indexed(subtype, param[1:])


def matrix_scene(param: bytes) -> list[bytes]:
    """Translate the catalogue discriminator before splitting the upload into frames."""
    if not param:
        raise ValueError("matrix scene has no catalogue prefix")
    if param[0] in (MatrixMarker.catalogue_motion, MatrixMarker.catalogue_layers):
        return fragment_byte_indexed(Subtype.native_layers, bytes((MatrixMarker.upload,)) + param[1:])
    return fragment_byte_indexed(Subtype.palette_diy, param[1:])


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


@dataclass(frozen=True)
class SceneGeometry:
    """Installed geometry an authored layered effect is fitted to."""

    physical_ic_count: int


def _apply_speed(layers: list[Any], pages: Sequence[SpeedPage], index: int) -> None:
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


def _fit(layer: Any, ic: int) -> None:
    """Clamp selections and movement to the installed ICs."""
    area_ic = max(0, _area_ics(layer, ic))
    params = layer.selection.parameters
    if isinstance(params, SharedValues.QuantitySelection):
        limit = area_ic // _SEGMENT_MIN_ICS if layer.selection.select_type == SelectType.segment else area_ic
        params.quantity = min(params.quantity, limit)
    elif isinstance(params, SharedValues.RandomSelection) and params.maximum > min(area_ic, _RANDOM_MAX):
        params.maximum = min(area_ic, _RANDOM_MAX)
        params.minimum = min(params.minimum, params.maximum)
    elif isinstance(params, SharedValues.CustomSelection):
        params.piece_ics = min(params.piece_ics, area_ic)
        params.gap_ics = min(params.gap_ics, max(0, area_ic - _SPARE_ICS))
    for movement in (layer.selected_area_movement, layer.overall_movement):
        movement.interval = min(movement.interval, max(0, area_ic - _SPARE_ICS))


def _ripple_scene(param: bytes, pages: Sequence[SpeedPage], index: int | None) -> list[bytes]:
    source = parse_exact(EffectBodies.RippleCatalogue, param)
    upload = EffectBodies.RippleUpload()
    upload.len_side, upload.len_top = len(source.side._raw_body), source.len_top
    upload.side = parse_child(EffectBodies.LayeredEffect, upload, source.side._raw_body)
    upload.top = parse_child(EffectBodies.RippleSection, upload, source._raw_top)
    upload.padding = []
    if index is not None:
        _apply_speed([record.body for record in upload.side.records], pages, index)
        for page in pages:
            if 0 <= page.page < len(upload.top.records):
                ripple = upload.top.records[page.page].body
                if index < len(page.ripple_move):
                    ripple.movement_speed = page.ripple_move[index]
                if index < len(page.ripple_colour):
                    ripple.colour_speed = page.ripple_colour[index]
    return fragment_byte_indexed(Subtype.ripple_scene, serialize(upload, 4 + upload.len_side + upload.len_top))


def is_ripple_scene(param: bytes) -> bool:
    return param.startswith(EffectBodies.RippleCatalogue.marker)


def layered_payload(param: bytes, pages: Sequence[SpeedPage], speed_index: int | None) -> bytes:
    root = parse(EffectBodies.LayeredEffect, param)
    if speed_index is not None:
        _apply_speed([record.body for record in root.records], pages, speed_index)
    return serialize(root, len(param))


def layered_scene(
    param: bytes, pages: Sequence[SpeedPage], speed_index: int | None, *, compose: bool = False
) -> list[bytes]:
    """Compose carries its upload subtype as the catalogue body's first byte."""
    if compose and is_ripple_scene(param):
        return _ripple_scene(param, pages, speed_index)
    if compose:
        container = parse(EffectBodies.ComposeScene, param)
        root, size, subtype = container.body, len(container._raw_body), Subtype.compose_scene
    else:
        return fragment_byte_indexed(Subtype.layered_effect, layered_payload(param, pages, speed_index))
    if speed_index is not None:
        _apply_speed([record.body for record in root.records], pages, speed_index)
    return fragment_byte_indexed(subtype, serialize(root, size))


def graffiti_scene(param: bytes) -> list[bytes]:
    root = parse(EffectBodies.GraffitiScene, param)
    return fragment_byte_indexed(Subtype.graffiti_scene, serialize(root.body, len(root._raw_body)))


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
            _fit(record.body, geometry.physical_ic_count)
    return serialize(root, root.header_size + sum(record.encoded_size for record in root.records))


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
    return fragment_byte_indexed(Subtype.paint_diy, serialize(root, size))


@dataclass(frozen=True)
class BulbSettings:
    direction: int = 1
    quantity: int = 5
    spray_width: int = 3
    spray_gap: int = 3
    density: int = 1
    background: Rgb = (0, 0, 255)


@dataclass(frozen=True)
class ChromaticSettings:
    effect: int
    style: int = 0
    enabled: bool = False
    line_width: int = 2
    background: Rgb = (0, 0, 255)


def _chromatic_body(variant: int, speed: int, palette: Sequence[Rgb], settings: ChromaticSettings) -> bytes:
    root = ChromaticPalette()
    root.family = ChromaticPalette.Effect(settings.effect)
    root.speed = speed
    size = 3 + _RGB * len(palette)
    if root.has_style:
        root.style = settings.style
        size += 1
    if root.has_direction:
        root.direction = variant
        size += 1
    if root.has_switch:
        root.enabled = int(settings.enabled)
        size += 1
    if root.family == ChromaticPalette.Effect.dyeing:
        root.line_width = settings.line_width
        size += 1
    if root.has_background:
        root.background = rgb_node(root, settings.background)
        size += _RGB
    if root.family == ChromaticPalette.Effect.star_flash:
        root.density = variant
        size += 1
    root.num_colours = len(palette)
    root.colours = [rgb_node(root, colour) for colour in palette]
    return serialize(root, size)


def grouped_body(count: int, assignments: Sequence[tuple[Sequence[int], bytes]]) -> bytes:
    """Later edits replace earlier selections; equal effects share one mask."""
    bulbs: dict[int, bytes] = {}
    for selection, effect in assignments:
        segment_mask_lsb(selection, count)
        bulbs.update(dict.fromkeys(selection, effect))
    groups: dict[bytes, list[int]] = {}
    for bulb in sorted(bulbs):
        groups.setdefault(bulbs[bulb], []).append(bulb)
    root = GroupedEffect()
    root.num_groups = len(groups)
    root.mask_size = (count + 7) // 8
    root.groups = []
    size = 3  # reserved, group count and mask size
    for effect, selection in groups.items():
        group = child(GroupedEffect.Group, root)
        group.mask = segment_mask_lsb(selection, count).to_bytes(root.mask_size, "little")
        group.unknown_extra = 0
        group.len_effect = len(effect)
        group.effect = effect
        root.groups.append(group)
        size += root.mask_size + 5 + len(effect)  # mode and effect length
    return serialize(root, size)


def grouped_scene(count: int, body: bytes) -> bytes:
    """A catalogue scene's groups as the editor writes them: identical effects share one mask."""
    assignments = []
    for group in parse_exact(GroupedEffect, body).groups:
        mask = int.from_bytes(group.mask, "little")
        assignments.append(([bulb + 1 for bulb in range(mask.bit_length()) if mask >> bulb & 1], group.effect))
    return grouped_body(count, assignments)


def bulb_body(
    family: int, variant: int, speed: int, palette: Sequence[Rgb], settings: BulbSettings | ChromaticSettings
) -> bytes:
    if isinstance(settings, ChromaticSettings):
        return _chromatic_body(variant, speed, palette, settings)
    root = BulbPalette()
    root.family = BulbPalette.Effect(family)
    root.speed = speed
    root.variant = variant
    root.num_colours = len(palette)
    root.colours = [rgb_node(root, colour) for colour in palette]
    size = 4 + _RGB * len(palette)
    if root.family == BulbPalette.Effect.retrace:
        root.variant = settings.quantity
    elif root.family == BulbPalette.Effect.glimmer:
        root.variant = settings.density
    elif root.family in (BulbPalette.Effect.streamer, BulbPalette.Effect.pile_up):
        root.direction = settings.direction
        size += 1
    elif root.family == BulbPalette.Effect.spray:
        root.spray_width = settings.spray_width
        root.spray_gap = settings.spray_gap
        size += 2
    elif root.family == BulbPalette.Effect.star_flash:
        root.background = rgb_node(root, settings.background)
        size += _RGB
    return serialize(root, size)


def bulb_palette(
    family: int, variant: int, speed: int, palette: Sequence[Rgb], settings: BulbSettings | ChromaticSettings
) -> list[bytes]:
    return fragment_byte_indexed(Subtype.native_layers, bulb_body(family, variant, speed, palette, settings))


def palette_diy(
    pairs: Sequence[tuple[int, int]],
    speed: int,
    palette: Sequence[Rgb],
    *,
    combined: bool,
    layout: Literal["standard", "strike"] = "standard",
    tail: tuple[int, ...] = (),
) -> list[bytes]:
    """Upload a palette DIY body: one family and variant, or a combination of them."""
    return fragment_byte_indexed(
        Subtype.palette_diy,
        palette_diy_body(pairs, speed, palette, combined=combined, layout=layout, tail=tail),
    )


def early_palette_diy(
    pairs: Sequence[tuple[int, int]],
    speed: int,
    palette: Sequence[Rgb],
    *,
    combined: bool,
    slot: int = FIXED_DIY_DESTINATION,
    layout: Literal["standard", "strike"] = "standard",
    tail: tuple[int, ...] = (),
) -> list[bytes]:
    root = EffectBodies.EarlyPalette(EffectBodies.DestinationPolicy.unrestricted)
    root.destination = slot
    root.body = child(EffectBodies.PaletteDiy, root)
    length = _fill_palette(root.body, pairs, speed, palette, combined, layout, tail)
    return fragment_early(serialize(root, 1 + length))


def palette_diy_body(
    pairs: Sequence[tuple[int, int]],
    speed: int,
    palette: Sequence[Rgb],
    *,
    combined: bool,
    layout: Literal["standard", "strike"] = "standard",
    tail: tuple[int, ...] = (),
) -> bytes:
    root = EffectBodies.PaletteDiy()
    return serialize(root, _fill_palette(root, pairs, speed, palette, combined, layout, tail))


def _fill_palette(
    root: Any,
    pairs: Sequence[tuple[int, int]],
    speed: int,
    palette: Sequence[Rgb],
    combined: bool,
    layout: Literal["standard", "strike"],
    tail: tuple[int, ...],
) -> int:
    root.family = EffectBodies.DiyFamily.combined if combined else pairs[0][0]
    if layout == "strike":
        if combined or root.family != EffectBodies.DiyFamily.strike or len(tail) != len(_STRIKE_PARAMETERS):
            raise ValueError("Strike needs one family and two family parameters")
        body = root.body = child(EffectBodies.StrikeDiy, root)
        for name, value in zip(_STRIKE_PARAMETERS, tail, strict=True):
            setattr(body, name, value)
        size = _STRIKE_HEAD
    else:
        if root.family == EffectBodies.DiyFamily.strike or tail:
            raise ValueError("Strike needs its named body layout and family parameters")
        body = root.body = child(EffectBodies.CombinedDiy if combined else EffectBodies.SingleDiy, root)
        body.variant = 0 if combined else pairs[0][1]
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
        for family, variant in pairs:
            pair = child(EffectBodies.FamilyVariant, body)
            pair.family, pair.variant = family, variant
            body.pairs.append(pair)
    body.padding = []
    return size


def palette_scene(param: bytes) -> list[bytes]:
    """Upload a type-1 catalogue scene."""
    return fragment_byte_indexed(Subtype.palette_scene, serialize(parse(EffectBodies.PaletteScene, param), len(param)))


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
