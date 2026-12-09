"""Family-specific native effect presets."""

from dataclasses import asdict, dataclass
from typing import Any

from ..protocol.writers import native_bodies
from .authoring import STANDARD_PALETTE, Rgb


@dataclass(frozen=True)
class AreaFlowSpec:
    speed: int
    start_x: int
    start_y: int
    width: int
    height: int
    direction: int
    point_1_x: int
    point_1_y: int
    point_2_x: int
    point_2_y: int
    scale_start: int
    scale_end: int
    mode: int
    rebound: int
    palette: tuple[Rgb, ...]


@dataclass(frozen=True)
class LineFlowSpec:
    speed: int
    direction: int
    random_points: int
    points: tuple[int, ...]
    range_start: int
    range_end: int
    mode: int
    colourful: int
    rebound: int
    palette: tuple[Rgb, ...]


@dataclass(frozen=True)
class SpreadGatherSpec:
    speed: int
    mode: int
    laps: int
    direction: int
    range_start: int
    range_end: int
    style: int
    rebound: int
    palette: tuple[Rgb, ...]


@dataclass(frozen=True)
class RotationSpec:
    speed: int
    direction: int
    angle: int
    rebound: int
    palette: tuple[Rgb, ...]


@dataclass(frozen=True)
class RandomBreathingSpec:
    speed: int
    led_count: int
    synchronised: int
    palette: tuple[Rgb, ...]


@dataclass(frozen=True)
class MeteorSpec:
    speed: int
    direction: int
    led_count: int
    trail_length: int
    interval_seconds: int
    mode: int
    palette: tuple[Rgb, ...]


@dataclass(frozen=True)
class RandomGradientSpec:
    speed: int
    block_min: int
    block_max: int
    palette: tuple[Rgb, ...]


@dataclass(frozen=True)
class SingleParameterSpec:
    kind: int
    speed: int
    mode: int
    palette: tuple[Rgb, ...]


type NativeDiyLayerSpec = (
    AreaFlowSpec
    | LineFlowSpec
    | SpreadGatherSpec
    | RotationSpec
    | RandomBreathingSpec
    | MeteorSpec
    | RandomGradientSpec
    | SingleParameterSpec
)


@dataclass(frozen=True)
class NativeDiyPreset:
    preset_id: int
    name: str
    family: int
    backgrounds: tuple[Rgb, ...]
    background_brightness: int
    layers: tuple[NativeDiyLayerSpec, ...]


@dataclass(frozen=True)
class PaintGroupSpec:
    colour: Rgb
    indices: tuple[int, ...]


@dataclass(frozen=True)
class PaintLayerSpec:
    groups: tuple[PaintGroupSpec, ...]
    action: int
    speed: int
    brightness: int
    priority: int
    duration: int
    unknown_tail: bytes = bytes(4)
    unknown_data_tail: bytes = b""
    unknown_trailing: bytes = b""


@dataclass(frozen=True)
class NativePaintPreset:
    preset_id: int
    name: str
    family: int
    background: Rgb
    background_brightness: int
    show_type: int
    layers: tuple[PaintLayerSpec, ...]


type NativePreset = NativeDiyPreset | NativePaintPreset

_NATIVE_PALETTE = STANDARD_PALETTE.default_colours
_BLUE_BACKGROUND = ((0, 0, 255),)

CEILING_NATIVE_PRESETS: tuple[NativePreset, ...] = (
    NativeDiyPreset(
        1,
        "Native preset 1",
        797,
        _BLUE_BACKGROUND,
        15,
        (
            AreaFlowSpec(50, -50, 0, 50, 50, 4, 0, 0, 0, 0, 100, 100, 1, 1, _NATIVE_PALETTE),
            AreaFlowSpec(50, -100, 0, 50, 50, 4, 0, 0, 0, 0, 100, 100, 1, 1, _NATIVE_PALETTE),
        ),
    ),
    NativeDiyPreset(
        2,
        "Native preset 2",
        797,
        _BLUE_BACKGROUND,
        15,
        (LineFlowSpec(50, 8, 1, (1, 61), 100, 100, 1, 1, 0, _NATIVE_PALETTE),),
    ),
    NativeDiyPreset(
        3,
        "Native preset 3",
        797,
        _BLUE_BACKGROUND,
        15,
        (LineFlowSpec(50, 9, 1, (1, 61), 100, 100, 1, 1, 0, _NATIVE_PALETTE),),
    ),
    NativeDiyPreset(
        4,
        "Native preset 4",
        797,
        _BLUE_BACKGROUND,
        15,
        (LineFlowSpec(50, 10, 1, (1, 61), 100, 100, 1, 1, 0, _NATIVE_PALETTE),),
    ),
    NativeDiyPreset(
        5,
        "Native preset 5",
        797,
        _BLUE_BACKGROUND,
        15,
        (SpreadGatherSpec(50, 1, 5, 6, 100, 100, 1, 1, _NATIVE_PALETTE),),
    ),
    NativeDiyPreset(
        6,
        "Native preset 6",
        797,
        _BLUE_BACKGROUND,
        15,
        (SpreadGatherSpec(50, 1, 5, 5, 100, 100, 1, 1, _NATIVE_PALETTE),),
    ),
    NativeDiyPreset(
        7,
        "Native preset 7",
        797,
        _BLUE_BACKGROUND,
        15,
        (RotationSpec(50, 8, 90, 0, _NATIVE_PALETTE),),
    ),
    NativeDiyPreset(
        8,
        "Native preset 8",
        797,
        _BLUE_BACKGROUND,
        15,
        (RotationSpec(50, 8, 90, 1, _NATIVE_PALETTE),),
    ),
    NativeDiyPreset(
        9,
        "Native preset 9",
        797,
        _BLUE_BACKGROUND,
        5,
        (RandomBreathingSpec(100, 10, 1, _NATIVE_PALETTE),),
    ),
    NativeDiyPreset(
        10,
        "Native preset 10",
        797,
        _BLUE_BACKGROUND,
        15,
        (RandomBreathingSpec(50, 10, 0, _NATIVE_PALETTE),),
    ),
    NativeDiyPreset(
        11,
        "Native preset 11",
        797,
        _BLUE_BACKGROUND,
        5,
        (MeteorSpec(100, 8, 5, 3, 5, 1, _NATIVE_PALETTE),),
    ),
    NativeDiyPreset(
        12,
        "Native preset 12",
        797,
        _BLUE_BACKGROUND,
        5,
        (MeteorSpec(100, 8, 5, 3, 5, 0, _NATIVE_PALETTE),),
    ),
    NativeDiyPreset(
        13,
        "Native preset 13",
        797,
        _BLUE_BACKGROUND,
        15,
        (RandomGradientSpec(50, 1, 12, _NATIVE_PALETTE),),
    ),
    NativeDiyPreset(
        14,
        "Native preset 14",
        797,
        _BLUE_BACKGROUND,
        15,
        (SingleParameterSpec(8, 50, 1, _NATIVE_PALETTE),),
    ),
    NativePaintPreset(
        15,
        "Color Painting",
        774,
        (0, 0, 0),
        100,
        1,
        (PaintLayerSpec((), 1, 50, 100, 1, 0),),
    ),
)


def native_preset_content(preset: NativePreset) -> dict[str, Any]:
    if isinstance(preset, NativeDiyPreset):
        return {
            "kind": "native_diy",
            "family": preset.family,
            "layers": [_native_diy_layer(layer) for layer in preset.layers],
            "backgrounds": [list(colour) for colour in preset.backgrounds],
            "background_brightness": preset.background_brightness,
            "opaque": "",
            "preset_id": preset.preset_id,
            "template": None,
            "speed_index": None,
        }
    return {
        "kind": "native_paint",
        "family": preset.family,
        "layers": [
            {
                "type": "paint",
                "kind": 0xF1,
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
            for layer in preset.layers
        ],
        "background": list(preset.background),
        "background_brightness": preset.background_brightness,
        "show_type": preset.show_type,
        "opaque": "",
        "preset_id": preset.preset_id,
        "template": None,
        "speed_index": None,
    }


def _native_diy_layer(layer: NativeDiyLayerSpec) -> dict[str, Any]:
    common = {"type": "diy", "enabled": True, "speed": layer.speed, "palette": [list(c) for c in layer.palette]}
    kinds = {
        AreaFlowSpec: native_bodies.Layers.LayerKind.area_flow,
        LineFlowSpec: native_bodies.Layers.LayerKind.line_flow,
        SpreadGatherSpec: native_bodies.Layers.LayerKind.spread_gather,
        RotationSpec: native_bodies.Layers.LayerKind.rotation,
        RandomBreathingSpec: native_bodies.Layers.LayerKind.random_breathing,
        MeteorSpec: native_bodies.Layers.LayerKind.meteor,
        RandomGradientSpec: native_bodies.Layers.LayerKind.random_gradient,
    }
    if isinstance(layer, SingleParameterSpec):
        return {**common, "kind": layer.kind, "mode": layer.mode, "opaque": ""}
    return {
        **common,
        "kind": int(kinds[type(layer)]),
        **{key: value for key, value in asdict(layer).items() if key not in {"speed", "palette"}},
        "opaque": "",
    }
