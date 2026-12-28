"""The ceiling light's own effect bodies: moving layers and point groups."""

from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from ...protocol.converters import Rgb
from ...protocol.frame import child, parse, rgb_node, schema_root, serialize
from ..editing import OwnBody

Wire = schema_root("h60a6")
_LENGTH_SIZE = 2
_KIND_SIZE = 1
_DIY_HEAD = 2
_PAINT_HEAD = 7
_PALETTE_HEAD = 1
_CHANNELS = 3
_PAINT_SETTINGS = 10  # action, speed, level, priority, duration and four unknown bytes
_SAVED_FROM: dict[str, Any] = {"preset_id": None, "template": None, "speed_index": None}


@dataclass(frozen=True)
class AreaFlowLayer:
    speed: int
    palette: tuple[Rgb, ...]
    start_x: int
    start_y: int
    width: int
    height: int
    direction: int
    point_1_x: int
    point_1_y: int
    point_2_x: int
    point_2_y: int
    scale_start: int = 100
    scale_end: int = 100
    mode: int = 1
    rebound: int = 1
    unknown_tail: bytes = b""


@dataclass(frozen=True)
class LineFlowLayer:
    speed: int
    palette: tuple[Rgb, ...]
    direction: int
    random_points: int
    points: tuple[int, ...]
    range_start: int = 100
    range_end: int = 100
    mode: int = 1
    colourful: int = 1
    rebound: int = 0
    unknown_tail: bytes = b""


@dataclass(frozen=True)
class SpreadGatherLayer:
    speed: int
    palette: tuple[Rgb, ...]
    mode: int
    laps: int
    direction: int
    range_start: int = 100
    range_end: int = 100
    style: int = 1
    rebound: int = 1
    unknown_tail: bytes = b""


@dataclass(frozen=True)
class RotationLayer:
    speed: int
    palette: tuple[Rgb, ...]
    direction: int
    angle: int
    rebound: int = 0
    unknown_tail: bytes = b""


@dataclass(frozen=True)
class RandomBreathingLayer:
    speed: int
    palette: tuple[Rgb, ...]
    led_count: int
    synchronised: int
    unknown_tail: bytes = b""


@dataclass(frozen=True)
class MeteorLayer:
    speed: int
    palette: tuple[Rgb, ...]
    direction: int
    led_count: int
    trail_length: int
    interval_seconds: int
    mode: int
    unknown_tail: bytes = b""


@dataclass(frozen=True)
class RandomGradientLayer:
    speed: int
    palette: tuple[Rgb, ...]
    block_min: int
    block_max: int
    unknown_tail: bytes = b""


@dataclass(frozen=True)
class SingleParameterLayer:
    kind: int
    speed: int
    palette: tuple[Rgb, ...]
    mode: int = 1
    unknown_tail: bytes = b""


type DiyLayer = (
    AreaFlowLayer
    | LineFlowLayer
    | SpreadGatherLayer
    | RotationLayer
    | RandomBreathingLayer
    | MeteorLayer
    | RandomGradientLayer
    | SingleParameterLayer
)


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
class DiyBody(OwnBody):
    kind: ClassVar[str] = "native_diy"

    layers: tuple[DiyLayer | OpaqueLayer, ...]
    backgrounds: tuple[Rgb, ...]
    background_brightness: int
    unknown_tail: bytes = b""

    def encode(self) -> bytes:
        return _diy(self)

    def content(self) -> dict[str, Any]:
        return {
            "layers": [_diy_content(layer) for layer in self.layers],
            "backgrounds": [list(colour) for colour in self.backgrounds],
            "background_brightness": self.background_brightness,
            "opaque": self.unknown_tail.hex(),
            **_SAVED_FROM,
        }


@dataclass(frozen=True)
class PaintBody(OwnBody):
    kind: ClassVar[str] = "native_paint"

    layers: tuple[PaintLayer | OpaqueLayer, ...]
    background: Rgb
    background_brightness: int
    show_type: int
    unknown_tail: bytes = b""

    def encode(self) -> bytes:
        return _paint(self)

    def content(self) -> dict[str, Any]:
        return {
            "layers": [_paint_content(layer) for layer in self.layers],
            "background": list(self.background),
            "background_brightness": self.background_brightness,
            "show_type": self.show_type,
            "opaque": self.unknown_tail.hex(),
            **_SAVED_FROM,
        }


def open_paint(data: bytes) -> PaintBody:
    """A painted body as the lamp's painter reads it: one group to a colour, the last one listed."""
    root = parse(Wire.PointLayersBody, data, root=Wire())
    if root._io.pos() != len(data):
        raise ValueError("native paint body has trailing bytes")
    paint_layers: tuple[PaintLayer | OpaqueLayer, ...] = tuple(
        PaintLayer(
            tuple(
                {
                    _rgb(group.colour): PaintGroup(_rgb(group.colour), tuple(group.indices))
                    for group in layer.body.data.groups
                }.values()
            ),
            int(layer.body.action),
            layer.body.speed,
            layer.body.brightness,
            layer.body.priority,
            layer.body.duration,
            bytes(layer.body.unknown_tail),
            bytes(layer.body.data.unknown_tail),
            bytes(layer.body.trailing),
        )
        if int(layer.kind) == int(Wire.PointLayerKind.point_groups)
        else OpaqueLayer(int(layer.kind), bytes(layer.body.data))
        for layer in root.layers
    )
    return PaintBody(
        paint_layers,
        _rgb(root.background),
        root.background_brightness,
        root.show_type,
        bytes(root.unknown_tail),
    )


def paint_scene(data: bytes) -> bytes:
    """A painted scene as the lamp's painter writes it back."""
    return open_paint(data).encode()


def open_diy(data: bytes) -> DiyBody:
    root = parse(Wire.NativeLayersBody, data, root=Wire())
    if root._io.pos() != len(data):
        raise ValueError("native DIY body has trailing bytes")
    payload = root.payload
    diy_layers = tuple(_decode_diy_layer(layer) for layer in payload.layers)
    return DiyBody(
        diy_layers,
        tuple(_rgb(background) for background in payload.backgrounds),
        payload.background_brightness,
        bytes(payload.unknown_tail),
    )


def _decode_diy_layer(layer: Any) -> DiyLayer | OpaqueLayer:
    body = layer.body
    kind = int(layer.kind)
    if not hasattr(body, "speed"):
        return OpaqueLayer(kind, bytes(body.data))
    common = (body.speed, tuple(_rgb(colour) for colour in body.palette.colours))
    tail = bytes(body.unknown_tail)
    if kind == Wire.LayerKind.area_flow:
        return AreaFlowLayer(
            *common,
            body.start_x,
            body.start_y,
            body.width,
            body.height,
            body.direction,
            body.point_1_x,
            body.point_1_y,
            body.point_2_x,
            body.point_2_y,
            body.scale_start,
            body.scale_end,
            body.mode,
            body.rebound,
            tail,
        )
    if kind == Wire.LayerKind.line_flow:
        return LineFlowLayer(
            *common,
            body.direction,
            body.random_points,
            tuple(body.points),
            body.range_start,
            body.range_end,
            body.mode,
            body.colourful,
            body.rebound,
            tail,
        )
    if kind == Wire.LayerKind.spread_gather:
        return SpreadGatherLayer(
            *common,
            body.mode,
            body.laps,
            body.direction,
            body.range_start,
            body.range_end,
            body.style,
            body.rebound,
            tail,
        )
    if kind == Wire.LayerKind.rotation:
        return RotationLayer(*common, body.direction, body.angle, body.rebound, tail)
    if kind == Wire.LayerKind.random_breathing:
        return RandomBreathingLayer(*common, body.led_count, body.synchronised, tail)
    if kind == Wire.LayerKind.meteor:
        return MeteorLayer(
            *common,
            body.direction,
            body.led_count,
            body.trail_length,
            body.interval_seconds,
            body.mode,
            tail,
        )
    if kind == Wire.LayerKind.random_gradient:
        return RandomGradientLayer(*common, body.block_min, body.block_max, tail)
    if kind in {Wire.LayerKind.fade, Wire.LayerKind.breathing, Wire.LayerKind.flashing}:
        return SingleParameterLayer(kind, *common, body.mode, tail)
    raise ValueError(f"native DIY layer kind {kind} is not supported")


def _rgb(value: Any) -> Rgb:
    return value.red, value.green, value.blue


def _diy(content: DiyBody) -> bytes:
    root = Wire.NativeLayersBody()
    data = root.payload = child(Wire.Payload, root)
    data.num_layers, data.num_backgrounds = len(content.layers), len(content.backgrounds)
    data.backgrounds = [rgb_node(data, colour) for colour in content.backgrounds]
    setattr(data, "background_brightness", content.background_brightness)  # noqa: B010 - vulture reads assignments
    data.unknown_tail = content.unknown_tail
    data.layers = []
    size = _CHANNELS + _CHANNELS * len(content.backgrounds) + len(content.unknown_tail)
    for value in content.layers:
        layer = child(Wire.Layer, data)
        if isinstance(value, OpaqueLayer):
            layer.kind = value.kind
            layer.body = child(Wire.UnknownBody, layer)
            layer.body.data = value.unknown_data
            body_size = len(value.unknown_data)
        else:
            kind, body_type, fields, pre_palette_size = _diy_layer(value)
            layer.kind = kind
            body = layer.body = child(body_type, layer)
            for name, field_value in fields.items():
                setattr(body, name, field_value)
            body.palette = child(Wire.Palette, body)
            body.palette.num_colours = len(value.palette)
            body.palette.colours = [rgb_node(body.palette, c) for c in value.palette]
            body_size = pre_palette_size + _PALETTE_HEAD + _CHANNELS * len(value.palette) + len(value.unknown_tail)
        layer.length = body_size + _KIND_SIZE
        data.layers.append(layer)
        size += _LENGTH_SIZE + layer.length
    root.len_payload = size
    return serialize(root, _DIY_HEAD + size)


def _diy_layer(value: DiyLayer) -> tuple[object, type[object], dict[str, object], int]:
    if isinstance(value, AreaFlowLayer):
        return (
            Wire.LayerKind.area_flow,
            Wire.AreaFlow,
            _diy_fields(
                value,
                "speed start_x start_y width height direction point_1_x point_1_y point_2_x point_2_y "
                "scale_start scale_end mode rebound unknown_tail",
            ),
            14,
        )
    if isinstance(value, LineFlowLayer):
        return (
            Wire.LayerKind.line_flow,
            Wire.LineFlow,
            {
                "speed": value.speed,
                "direction": value.direction,
                "random_points": value.random_points,
                "num_points": len(value.points),
                "points": list(value.points),
                **_diy_fields(value, "range_start range_end mode colourful rebound unknown_tail"),
            },
            9 + len(value.points),
        )
    if isinstance(value, SpreadGatherLayer):
        return (
            Wire.LayerKind.spread_gather,
            Wire.SpreadGather,
            _diy_fields(value, "speed mode laps direction range_start range_end style rebound unknown_tail"),
            8,
        )
    if isinstance(value, RotationLayer):
        return (
            Wire.LayerKind.rotation,
            Wire.Rotation,
            _diy_fields(value, "speed direction angle rebound unknown_tail"),
            5,
        )
    if isinstance(value, RandomBreathingLayer):
        return (
            Wire.LayerKind.random_breathing,
            Wire.RandomBreathing,
            _diy_fields(value, "speed led_count synchronised unknown_tail"),
            3,
        )
    if isinstance(value, MeteorLayer):
        return (
            Wire.LayerKind.meteor,
            Wire.Meteor,
            _diy_fields(value, "speed direction led_count trail_length interval_seconds mode unknown_tail"),
            6,
        )
    if isinstance(value, RandomGradientLayer):
        return (
            Wire.LayerKind.random_gradient,
            Wire.RandomGradient,
            _diy_fields(value, "speed block_min block_max unknown_tail"),
            3,
        )
    kind = Wire.LayerKind(value.kind)
    if kind not in {Wire.LayerKind.fade, Wire.LayerKind.breathing, Wire.LayerKind.flashing}:
        raise ValueError("single-parameter layer kind is not supported")
    return (
        kind,
        Wire.SingleParameter,
        _diy_fields(value, "speed mode unknown_tail"),
        2,
    )


def _diy_fields(value: object, names: str) -> dict[str, object]:
    return {name: getattr(value, name) for name in names.split()}


def _paint(content: PaintBody) -> bytes:
    root = Wire.PointLayersBody()
    root.background = rgb_node(root, content.background)
    root.background_brightness, root.show_type = content.background_brightness, content.show_type
    root.num_layers, root.unknown_tail = len(content.layers), content.unknown_tail
    root.layers = []
    size = _PAINT_HEAD + len(content.unknown_tail)
    for value in content.layers:
        layer = child(Wire.PointLayersLayer, root)
        if isinstance(value, OpaqueLayer):
            layer.kind = value.kind
            layer.body = child(Wire.PointLayersUnknownBody, layer)
            layer.body.data = value.unknown_data
            body_size = len(value.unknown_data)
        else:
            layer.kind = Wire.PointLayerKind.point_groups
            body = layer.body = child(Wire.PointGroups, layer)
            data = body.data = child(Wire.ColourGroups, body)
            data.num_groups, data.unknown_tail = len(value.groups), value.unknown_data_tail
            data.groups = []
            body.len_data = _LENGTH_SIZE + len(value.unknown_data_tail)
            for group in value.groups:
                node = child(Wire.ColourGroup, data)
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
    root = parse(Wire.NativeLayersBody, data, root=Wire())
    if root._io.pos() != len(data) or len(root.payload.layers) != len(speeds):
        raise ValueError("scene speeds do not match the native layers")
    for layer, speed in zip(root.payload.layers, speeds, strict=True):
        if not hasattr(layer.body, "speed"):
            raise ValueError("an unknown layer has no qualified speed")
        layer.body.speed = speed
    return serialize(root, len(data))


def _paint_content(layer: PaintLayer | OpaqueLayer) -> dict[str, Any]:
    if isinstance(layer, OpaqueLayer):
        return {"type": "opaque", "kind": layer.kind, "data": layer.unknown_data.hex()}
    return {
        "type": "paint",
        "groups": [{"colour": list(group.colour), "indices": list(group.indices)} for group in layer.groups],
        "action": layer.action,
        "speed": layer.speed,
        "brightness": layer.brightness,
        "priority": layer.priority,
        "duration": layer.duration,
        "opaque": layer.unknown_tail.hex(),
        "data_opaque": layer.unknown_data_tail.hex(),
        "trailing": layer.unknown_trailing.hex(),
    }


def _diy_content(layer: DiyLayer | OpaqueLayer) -> dict[str, Any]:
    if isinstance(layer, OpaqueLayer):
        return {"type": "opaque", "kind": layer.kind, "data": layer.unknown_data.hex()}
    fields = asdict(layer)
    fields["palette"] = [list(colour) for colour in layer.palette]
    fields["opaque"] = fields.pop("unknown_tail").hex()
    fields["type"] = "diy"
    fields["kind"] = (
        layer.kind
        if isinstance(layer, SingleParameterLayer)
        else int(
            {
                AreaFlowLayer: Wire.LayerKind.area_flow,
                LineFlowLayer: Wire.LayerKind.line_flow,
                SpreadGatherLayer: Wire.LayerKind.spread_gather,
                RotationLayer: Wire.LayerKind.rotation,
                RandomBreathingLayer: Wire.LayerKind.random_breathing,
                MeteorLayer: Wire.LayerKind.meteor,
                RandomGradientLayer: Wire.LayerKind.random_gradient,
            }[type(layer)]
        )
    )
    return fields
