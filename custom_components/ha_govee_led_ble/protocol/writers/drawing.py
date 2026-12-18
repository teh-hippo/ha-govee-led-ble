"""Matrix drawings, before transport fragmentation and activation."""

import struct
import zlib
from dataclasses import dataclass
from typing import Any

from ..converters import Rgb
from ..frame import SharedValues, child, rgb_node, schema_root, serialize

_Matrix = schema_root("matrix_layers")
_Curtain = schema_root("curtain_drawing")
DrawingMode = SharedValues.DrawingMode
OUTER_CAPACITY = SharedValues.RasterCapacity.outer
MIDDLE_CAPACITY = SharedValues.RasterCapacity.middle
_WORD = 2
_RGB = 3
_CURTAIN_HEADER = _RGB + 3  # background, brightness, mode, count
_CURTAIN_RECORD = 1 + _WORD + 4 + _WORD  # kind, image length, controls, duration
_RASTER_HEADER = 1 + _RGB + 2 + 3  # kind, background, brightness, mode, three counts
_RASTER_RECORD = 1 + _WORD + 8  # target, image length, animation
_COORDINATE_HEADER = 1 + _RGB + 3  # discriminator, background, brightness, mode, count
_COORDINATE_RECORD = 1 + _WORD + 5 + _WORD + 4  # kind, data length, controls, duration, reserved


@dataclass(frozen=True)
class Layer:
    role: str
    target: str
    action: int
    speed: int
    duration: int
    priority: int
    pixels: tuple[Rgb | None, ...]


def _colour_groups(body: Any, layer: Layer) -> None:
    indices: dict[Rgb, list[int]] = {}
    for index, colour in enumerate(layer.pixels):
        if colour is not None:
            indices.setdefault(colour, []).append(index)
    data = body.data = child(_Matrix.ColourGroups, body)
    data.num_groups, data.groups = len(indices), []
    body.len_data = 1
    for colour, cells in indices.items():
        group = child(_Matrix.ColourGroup, data)
        group.num_indices, group.indices = len(cells), cells
        group.colour = rgb_node(group, colour)
        data.groups.append(group)
        body.len_data += 1 + _RGB + len(cells)


def bulb(background: Rgb, brightness: int, mode: int, layers: tuple[Layer, ...]) -> bytes:
    root = schema_root("bulb_drawing")()
    root.background = rgb_node(root, background)
    root.brightness, root.show_type, root.num_layers = brightness, mode, len(layers)
    root.layers = []
    for ordinal, layer in enumerate(layers, 1):
        record = child(root.Layer, root)
        _colour_groups(record, layer)
        record.speed, record.brightness, record.action = layer.speed, 100, layer.action
        record.priority = ordinal if mode == DrawingMode.overlay else layer.priority
        record.duration = layer.duration
        record.length = _COORDINATE_RECORD - 1 + record.len_data  # no per-layer show type
        root.layers.append(record)
    return serialize(root, _COORDINATE_HEADER + sum(_WORD + record.length for record in root.layers))


def _coordinate_layer(parent: Any, layer: Layer, ordinal: int) -> Any:
    record = child(_Matrix.Layer, parent)
    body = record.body = child(_Matrix.CoordinateLayer, record)
    _colour_groups(body, layer)
    body.speed, body.brightness, body.action = layer.speed, 100, layer.action
    body.show_type = int(parent.show_type == DrawingMode.mixed and layer.role == "frame")
    body.priority = ordinal if parent.show_type == DrawingMode.overlay else layer.priority
    body.duration = layer.duration
    record.length = _COORDINATE_RECORD + body.len_data
    return record


def coordinates(schema: str, background: Rgb, brightness: int, mode: int, layers: tuple[Layer, ...]) -> bytes:
    scene = schema_root(schema).MatrixScene()
    scene.discriminator = _Matrix.Marker.upload
    scene.padding = []
    root = scene.layers = _Matrix()
    root.background = rgb_node(root, background)
    root.background_brightness, root.show_type, root.num_layers = brightness, mode, len(layers)
    root.layers = [_coordinate_layer(root, layer, index) for index, layer in enumerate(layers, 1)]
    return serialize(scene, _COORDINATE_HEADER + sum(_WORD + record.length for record in root.layers))


def _chunk(tag: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))


def _png(layer: Layer, width: int) -> bytes:
    # The drawing surface stores RGB565 before exporting an RGB PNG.
    rows = bytearray()
    for index, colour in enumerate(layer.pixels):
        if index % width == 0:
            rows.append(0)  # unfiltered scanline
        red, green, blue = colour or (0, 0, 0)
        rows.extend((red // 8 * 8 + red // 32, green // 4 * 4 + green // 64, blue // 8 * 8 + blue // 32))
    header = struct.pack(">IIBBBBB", width, len(layer.pixels) // width, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", header) + _chunk(b"IDAT", zlib.compress(rows)) + _chunk(b"IEND", b"")


def curtain(background: Rgb, brightness: int, mode: int, layers: tuple[Layer, ...], width: int) -> bytes:
    root = _Curtain()
    root.background = rgb_node(root, background)
    root.background_brightness, root.show_type, root.num_layers = brightness, mode, len(layers)
    root.layers = []
    size = _CURTAIN_HEADER
    for ordinal, layer in enumerate(layers, 1):
        node = child(_Curtain.Layer, root)
        record = node.record = child(_Curtain.Painting, node)
        record.image = _png(layer, width)
        record.len_image = len(record.image)
        record.action, record.speed, record.brightness = layer.action, layer.speed, 100
        record.priority, record.duration = ordinal, layer.duration
        node.len_record = _CURTAIN_RECORD + record.len_image
        root.layers.append(node)
        size += _WORD + node.len_record
    return serialize(root, size)


def _raster_layer(wire: Any, parent: Any, layer: Layer, width: int) -> Any:
    node = child(wire.Layer, parent)
    record = node.record = child(wire.LayerRecord, node)
    record.kind = wire.DrawingTarget[layer.target]
    record.image = _png(layer, width)
    record.len_image = len(record.image)
    record.action, record.speed, record.brightness = layer.action, layer.speed, 100
    record.ordinal = len(parent.layers) + 1
    record.duration = layer.duration
    record.transitions = bytes(_WORD)
    node.len_record = _RASTER_RECORD + record.len_image
    return node


def raster(
    schema: str, background: Rgb, brightness: int, mode: int, layers: tuple[Layer, ...], width: int, capacity: int
) -> bytes:
    wire = schema_root(schema)
    drawing = wire.RasterDrawing()
    effect = drawing.effect = child(wire.GraffitiEffectPayload, drawing)
    root = effect.body = child(wire.Graffiti, effect)
    root.background, root.brightness, root.group_mode = rgb_node(root, background), brightness, mode
    outer = root.outer_capacity
    root.top, root.middle, root.bottom = [child(wire.LayerGroup, root, n) for n in (outer, capacity, outer)]
    root.remainder = b""
    for bank in (root.top, root.middle, root.bottom):
        bank.layers = []
        bank.num_layers = 0
    size = _RASTER_HEADER
    for layer in layers:
        bank = {"background": root.top, "foreground": root.bottom}.get(layer.role, root.middle)
        node = _raster_layer(wire, bank, layer, width)
        bank.layers.append(node)
        bank.num_layers += 1
        size += _WORD + node.len_record
    drawing.len_effect = size
    return serialize(drawing, _WORD + size)
