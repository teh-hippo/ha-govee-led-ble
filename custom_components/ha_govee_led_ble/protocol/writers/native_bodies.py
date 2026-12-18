"""Native layer and point-group bodies, serialized by their shared schemas."""

from dataclasses import dataclass
from typing import Any

from kaitaistruct import ConsistencyError, KaitaiStructError

from .. import load_generated_class
from ..converters import Rgb
from ..frame import child, parse, rgb_node, serialize
from . import dual_section
from . import single_palette_diy as single
from .effect_bodies import MatrixMarker, Subtype

DualBody = dual_section.DualBody
Section = dual_section.Section

Layers = load_generated_class("native_layers", "NativeLayers")
Points = load_generated_class("point_layers", "PointLayers")
Accumulation = load_generated_class("accumulation", "Accumulation")
SUBTYPE = Subtype.native_layers
_LENGTH_SIZE = 2
_KIND_SIZE = 1
_DIY_HEAD = 3
_PAINT_HEAD = 7
_PALETTE_HEAD = 1
_CHANNELS = 3
_ACCUMULATION_HEAD = 5
_PAINT_SETTINGS = 10  # action, speed, level, priority, duration and four unknown bytes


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
class DiyBody:
    layers: tuple[DiyLayer | OpaqueLayer, ...]
    backgrounds: tuple[Rgb, ...]
    background_brightness: int
    unknown_tail: bytes = b""


@dataclass(frozen=True)
class PaintBody:
    layers: tuple[PaintLayer | OpaqueLayer, ...]
    background: Rgb
    background_brightness: int
    show_type: int
    unknown_tail: bytes = b""


@dataclass(frozen=True)
class AccumulationBody:
    speed: int
    direction: int
    return_flag: bool
    palette: tuple[Rgb, ...]


@dataclass(frozen=True)
class SizedPaletteBody:
    variant: single.SizedVariant
    speed: int
    palette: tuple[Rgb, ...]
    direction: single.SizedDirection | None = None

    def __post_init__(self) -> None:
        if not single.SIZED_SPEED_MIN <= self.speed <= single.SIZED_SPEED_MAX:
            raise ValueError("sized palette speed is outside the authoring range")
        if not 1 <= len(self.palette) <= single.SIZED_PALETTE_MAX:
            raise ValueError("sized palette colour count is outside the authoring range")


type Body = DiyBody | PaintBody | AccumulationBody | SizedPaletteBody | DualBody


def decode(data: bytes, *, body_type: type[DiyBody] | type[PaintBody] | type[AccumulationBody]) -> Body:
    """Parse one complete native body of the explicitly selected format."""
    if body_type is AccumulationBody:
        root = parse(Accumulation, data)
        if root._io.pos() != len(data) or root.return_flag not in (0, 1):
            raise ValueError("invalid accumulation body")
        return AccumulationBody(
            root.speed, root.direction, bool(root.return_flag), tuple(_rgb(c) for c in root.colours)
        )
    if body_type is PaintBody:
        root = parse(Points, data)
        if root.marker != Points.Format.imported:
            raise ValueError("native paint body requires the import marker")
        if root._io.pos() != len(data):
            raise ValueError("native paint body has trailing bytes")
        paint_layers: tuple[PaintLayer | OpaqueLayer, ...] = tuple(
            PaintLayer(
                tuple(PaintGroup(_rgb(group.colour), tuple(group.indices)) for group in layer.body.data.groups),
                int(layer.body.action),
                layer.body.speed,
                layer.body.brightness,
                layer.body.priority,
                layer.body.duration,
                bytes(layer.body.unknown_tail),
                bytes(layer.body.data.unknown_tail),
                bytes(layer.body.trailing),
            )
            if int(layer.kind) == int(Points.LayerKind.point_groups)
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
    if body_type is not DiyBody:
        raise ValueError("unsupported native body format")
    root = parse(Layers, data)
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
    if kind == Layers.LayerKind.area_flow:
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
    if kind == Layers.LayerKind.line_flow:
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
    if kind == Layers.LayerKind.spread_gather:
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
    if kind == Layers.LayerKind.rotation:
        return RotationLayer(*common, body.direction, body.angle, body.rebound, tail)
    if kind == Layers.LayerKind.random_breathing:
        return RandomBreathingLayer(*common, body.led_count, body.synchronised, tail)
    if kind == Layers.LayerKind.meteor:
        return MeteorLayer(
            *common,
            body.direction,
            body.led_count,
            body.trail_length,
            body.interval_seconds,
            body.mode,
            tail,
        )
    if kind == Layers.LayerKind.random_gradient:
        return RandomGradientLayer(*common, body.block_min, body.block_max, tail)
    if kind in {Layers.LayerKind.fade, Layers.LayerKind.breathing, Layers.LayerKind.flashing}:
        return SingleParameterLayer(kind, *common, body.mode, tail)
    raise ValueError(f"native DIY layer kind {kind} is not supported")


def _rgb(value: Any) -> Rgb:
    return value.red, value.green, value.blue


def encode(content: Body) -> bytes:
    try:
        if isinstance(content, DualBody):
            return dual_section.encode(content)
        if isinstance(content, SizedPaletteBody):
            return single.sized_body(content.variant, content.speed, content.palette, direction=content.direction)
        if isinstance(content, AccumulationBody):
            root = Accumulation()
            root.speed = content.speed
            root.direction = content.direction
            root.return_flag = int(content.return_flag)
            root.num_colours = len(content.palette)
            root.colours = [rgb_node(root, colour) for colour in content.palette]
            return serialize(root, _ACCUMULATION_HEAD + _CHANNELS * len(content.palette))
        return _diy(content) if isinstance(content, DiyBody) else _paint(content)
    except (ConsistencyError, KaitaiStructError, EOFError, ValueError) as error:
        raise ValueError(f"invalid native body: {error}") from error


def _diy(content: DiyBody) -> bytes:
    root = Layers()
    data = root.payload = child(Layers.Payload, root)
    data.num_layers, data.num_backgrounds = len(content.layers), len(content.backgrounds)
    data.backgrounds = [rgb_node(data, colour) for colour in content.backgrounds]
    setattr(data, "background_brightness", content.background_brightness)  # noqa: B010 - vulture reads assignments
    data.unknown_tail = content.unknown_tail
    data.layers = []
    size = _CHANNELS + _CHANNELS * len(content.backgrounds) + len(content.unknown_tail)
    for value in content.layers:
        layer = child(Layers.Layer, data)
        if isinstance(value, OpaqueLayer):
            layer.kind = value.kind
            layer.body = child(Layers.UnknownBody, layer)
            layer.body.data = value.unknown_data
            body_size = len(value.unknown_data)
        else:
            kind, body_type, fields, pre_palette_size = _diy_layer(value)
            layer.kind = kind
            body = layer.body = child(body_type, layer)
            for name, field_value in fields.items():
                setattr(body, name, field_value)
            body.palette = child(Layers.Palette, body)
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
            Layers.LayerKind.area_flow,
            Layers.AreaFlow,
            _diy_fields(
                value,
                "speed start_x start_y width height direction point_1_x point_1_y point_2_x point_2_y "
                "scale_start scale_end mode rebound unknown_tail",
            ),
            14,
        )
    if isinstance(value, LineFlowLayer):
        return (
            Layers.LayerKind.line_flow,
            Layers.LineFlow,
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
            Layers.LayerKind.spread_gather,
            Layers.SpreadGather,
            _diy_fields(value, "speed mode laps direction range_start range_end style rebound unknown_tail"),
            8,
        )
    if isinstance(value, RotationLayer):
        return (
            Layers.LayerKind.rotation,
            Layers.Rotation,
            _diy_fields(value, "speed direction angle rebound unknown_tail"),
            5,
        )
    if isinstance(value, RandomBreathingLayer):
        return (
            Layers.LayerKind.random_breathing,
            Layers.RandomBreathing,
            _diy_fields(value, "speed led_count synchronised unknown_tail"),
            3,
        )
    if isinstance(value, MeteorLayer):
        return (
            Layers.LayerKind.meteor,
            Layers.Meteor,
            _diy_fields(value, "speed direction led_count trail_length interval_seconds mode unknown_tail"),
            6,
        )
    if isinstance(value, RandomGradientLayer):
        return (
            Layers.LayerKind.random_gradient,
            Layers.RandomGradient,
            _diy_fields(value, "speed block_min block_max unknown_tail"),
            3,
        )
    kind = Layers.LayerKind(value.kind)
    if kind not in {Layers.LayerKind.fade, Layers.LayerKind.breathing, Layers.LayerKind.flashing}:
        raise ValueError("single-parameter layer kind is not supported")
    return (
        kind,
        Layers.SingleParameter,
        _diy_fields(value, "speed mode unknown_tail"),
        2,
    )


def _diy_fields(value: object, names: str) -> dict[str, object]:
    return {name: getattr(value, name) for name in names.split()}


def direct_paint(content: PaintBody) -> bytes:
    """Encode an editor upload without the native import marker."""
    return _paint(content, direct=True)


def _paint(content: PaintBody, *, direct: bool = False) -> bytes:
    root = Points()
    root.marker = Points.Format.direct if direct else Points.Format.imported
    if not direct:
        root.imported_marker = Points.Format.direct
    root.background = rgb_node(root, content.background)
    root.background_brightness, root.show_type = content.background_brightness, content.show_type
    root.num_layers, root.unknown_tail = len(content.layers), content.unknown_tail
    root.layers = []
    size = _PAINT_HEAD + int(not direct) + len(content.unknown_tail)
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


def chromatic_speed(data: bytes, speed: int) -> bytes:
    root = parse(load_generated_class("chromatic_scene", "ChromaticScene"), data)
    root.speed = speed
    return serialize(root, len(data))


def layer_speeds(data: bytes, speeds: tuple[int, ...]) -> bytes:
    root = parse(Layers, data)
    if root._io.pos() != len(data) or len(root.payload.layers) != len(speeds):
        raise ValueError("scene speeds do not match the native layers")
    for layer, speed in zip(root.payload.layers, speeds, strict=True):
        if not hasattr(layer.body, "speed"):
            raise ValueError("an unknown layer has no qualified speed")
        layer.body.speed = speed
    return serialize(root, len(data))


def matrix_speed(data: bytes, speed: int) -> bytes:
    """Apply one selected speed to every coordinate layer, keeping the catalogue prefix."""
    if not data or data[0] != MatrixMarker.catalogue_layers:
        raise ValueError("invalid matrix scene prefix")
    root = parse(load_generated_class("matrix_layers", "MatrixLayers"), data[1:])
    if root._io.pos() != len(data) - 1:
        raise ValueError("trailing matrix scene data")
    for layer in root.layers:
        layer.body.speed = speed
    return data[:1] + serialize(root, len(data) - 1)
