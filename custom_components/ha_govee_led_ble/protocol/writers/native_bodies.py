"""Native layer and point-group bodies, serialized by their shared schemas."""

from dataclasses import dataclass

from kaitaistruct import ConsistencyError, KaitaiStructError

from .. import load_generated_class
from ..converters import Rgb
from ..frame import child, parse, rgb_node, serialize

Layers = load_generated_class("native_layers", "NativeLayers")
Points = load_generated_class("point_layers", "PointLayers")
SUBTYPE = 0x58
_LENGTH_SIZE = 2
_KIND_SIZE = 1
_DIY_HEAD = 3
_PAINT_HEAD = 8
_PALETTE_HEAD = 1
_CHANNELS = 3
_PAINT_SETTINGS = 10  # action, speed, level, priority, duration and four unknown bytes


@dataclass(frozen=True)
class DiyLayer:
    kind: int
    speed: int
    palette: tuple[Rgb, ...]
    unknown_parameters: bytes = b""
    parameter: int = 0
    flag: int = 0
    points: tuple[int, ...] = ()
    direction: int = 0
    angle: int = 0
    unknown_tail: bytes = b""


@dataclass(frozen=True)
class OpaqueLayer:
    kind: int
    unknown_data: bytes


@dataclass(frozen=True)
class PaintGroup:
    colour: Rgb
    indices: tuple[int, ...]


@dataclass(frozen=True)
class PaintLayer:
    groups: tuple[PaintGroup, ...]
    action: int
    speed: int
    brightness: int
    priority: int
    duration: int
    unknown_tail: bytes = bytes(4)
    unknown_data_tail: bytes = b""
    unknown_trailing: bytes = b""


@dataclass(frozen=True)
class DiyBody:
    layers: tuple[DiyLayer | OpaqueLayer, ...]
    backgrounds: tuple[Rgb, ...]
    background_flag: int
    unknown_tail: bytes = b""


@dataclass(frozen=True)
class PaintBody:
    layers: tuple[PaintLayer | OpaqueLayer, ...]
    background: Rgb
    background_brightness: int
    show_type: int
    unknown_tail: bytes = b""


type Body = DiyBody | PaintBody


def encode(content: Body) -> bytes:
    try:
        return _diy(content) if isinstance(content, DiyBody) else _paint(content)
    except (ConsistencyError, KaitaiStructError, EOFError, ValueError) as error:
        raise ValueError(f"invalid native body: {error}") from error


def _diy(content: DiyBody) -> bytes:
    root = Layers()
    root.marker = b"\x50"
    data = root.payload = child(Layers.Payload, root)
    data.num_layers, data.num_backgrounds = len(content.layers), len(content.backgrounds)
    data.backgrounds = [rgb_node(data, colour) for colour in content.backgrounds]
    data.background_flag, data.unknown_tail = content.background_flag, content.unknown_tail
    data.layers = []
    size = _CHANNELS + _CHANNELS * len(content.backgrounds) + len(content.unknown_tail)
    for value in content.layers:
        layer = child(Layers.Layer, data)
        layer.kind = value.kind
        if isinstance(value, OpaqueLayer):
            layer.body = child(Layers.UnknownBody, layer)
            layer.body.data = value.unknown_data
            body_size = len(value.unknown_data)
        else:
            kind = Layers.LayerKind(value.kind)
            name = kind.name
            single = name in {"fade", "breathing", "flashing"}
            body = layer.body = child(
                Layers.SingleParameter
                if single
                else getattr(Layers, "".join(word.title() for word in name.split("_"))),
                layer,
            )
            body.speed, body.unknown_tail = value.speed, value.unknown_tail
            body.palette = child(Layers.Palette, body)
            body.palette.num_colours = len(value.palette)
            body.palette.colours = [rgb_node(body.palette, c) for c in value.palette]
            body_size = 1 + _PALETTE_HEAD + _CHANNELS * len(value.palette) + len(value.unknown_tail)
            if name == "rotation":
                body.direction, body.angle, body.unknown_flag = value.direction, value.angle, value.flag
                body_size += 4
            elif single:
                body.unknown_parameter = value.parameter
                body_size += 1
            else:
                body.unknown_parameters = value.unknown_parameters
                body_size += len(value.unknown_parameters)
                if name == "line_flow":
                    body.unknown_parameter, body.unknown_flag = value.parameter, value.flag
                    body.num_points, body.points = len(value.points), list(value.points)
                    body_size += _CHANNELS + len(value.points)
        layer.length = body_size + _KIND_SIZE
        data.layers.append(layer)
        size += _LENGTH_SIZE + layer.length
    root.len_payload = size
    return serialize(root, _DIY_HEAD + size)


def _paint(content: PaintBody) -> bytes:
    root = Points()
    root.marker = b"\x50\x20"
    root.background = rgb_node(root, content.background)
    root.background_brightness, root.show_type = content.background_brightness, content.show_type
    root.num_layers, root.unknown_tail = len(content.layers), content.unknown_tail
    root.layers = []
    size = _PAINT_HEAD + len(content.unknown_tail)
    for value in content.layers:
        layer = child(Points.Layer, root)
        if isinstance(value, OpaqueLayer):
            layer.kind = value.kind
            layer.body = child(Points.UnknownBody, layer)
            layer.body.data = value.unknown_data
            body_size = len(value.unknown_data)
        else:
            layer.kind = Points.LayerKind.point_groups
            body = layer.body = child(Points.PointGroups, layer)
            data = body.data = child(Points.ColourGroups, body)
            data.num_groups, data.unknown_tail = len(value.groups), value.unknown_data_tail
            data.groups = []
            body.len_data = _LENGTH_SIZE + len(value.unknown_data_tail)
            for group in value.groups:
                node = child(Points.ColourGroup, data)
                node.num_indices, node.colour = len(group.indices), rgb_node(node, group.colour)
                node.indices = list(group.indices)
                data.groups.append(node)
                body.len_data += _LENGTH_SIZE + _CHANNELS + len(group.indices)
            body.action, body.speed, body.brightness = value.action, value.speed, value.brightness
            body.priority, body.duration = value.priority, value.duration
            body.unknown_tail, body.trailing = value.unknown_tail, value.unknown_trailing
            body_size = _LENGTH_SIZE + body.len_data + _PAINT_SETTINGS + len(value.unknown_trailing)
        layer.length = _KIND_SIZE + body_size
        root.layers.append(layer)
        size += _LENGTH_SIZE + layer.length
    return serialize(root, size)


def layer_speeds(data: bytes, speeds: tuple[int, ...]) -> bytes:
    root = parse(Layers, data)
    if root._io.pos() != len(data) or len(root.payload.layers) != len(speeds):
        raise ValueError("scene speeds do not match the native layers")
    for layer, speed in zip(root.payload.layers, speeds, strict=True):
        if not hasattr(layer.body, "speed"):
            raise ValueError("an unknown layer has no qualified speed")
        layer.body.speed = speed
    return serialize(root, len(data))
