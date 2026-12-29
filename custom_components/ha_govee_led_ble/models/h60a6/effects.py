"""Native effects, painting and Graffiti on the ceiling light."""

from typing import cast

from ...protocol.converters import RGB_WHITE, Rgb
from ...protocol.writers.drawing import Layer
from ...protocol.writers.effect_bodies import Subtype
from ..drawing import Canvas, Drawing
from ..vocab import (
    MUSIC_PALETTE,
    NATIVE_BODY_SUBTYPE,
    RED,
    EffectKind,
    NativeEffects,
    NativeFamily,
    NativePreset,
    PaintSpec,
    PaintStyle,
    Slider,
    Transfer,
)
from . import bodies
from .native import painted, read_diy, read_paint

_BLUE_BACKGROUND = ((0, 0, 255),)

_PRESETS = (
    NativePreset(
        1,
        "Flow1",
        797,
        bodies.DiyBody(
            (
                bodies.AreaFlowLayer(50, MUSIC_PALETTE, -50, 0, 50, 50, 4, 0, 0, 0, 0),
                bodies.AreaFlowLayer(50, MUSIC_PALETTE, -100, 0, 50, 50, 4, 0, 0, 0, 0),
            ),
            _BLUE_BACKGROUND,
            15,
        ),
    ),
    NativePreset(
        2,
        "Flow2",
        797,
        bodies.DiyBody(
            (bodies.LineFlowLayer(50, MUSIC_PALETTE, 8, 1, (1, 61)),),
            _BLUE_BACKGROUND,
            15,
        ),
    ),
    NativePreset(
        3,
        "Flow3",
        797,
        bodies.DiyBody(
            (bodies.LineFlowLayer(50, MUSIC_PALETTE, 9, 1, (1, 61)),),
            _BLUE_BACKGROUND,
            15,
        ),
    ),
    NativePreset(
        4,
        "Flow4",
        797,
        bodies.DiyBody(
            (bodies.LineFlowLayer(50, MUSIC_PALETTE, 10, 1, (1, 61)),),
            _BLUE_BACKGROUND,
            15,
        ),
    ),
    NativePreset(
        5,
        "Diffuse",
        797,
        bodies.DiyBody((bodies.SpreadGatherLayer(50, MUSIC_PALETTE, 1, 5, 6),), _BLUE_BACKGROUND, 15),
    ),
    NativePreset(
        6,
        "Gather",
        797,
        bodies.DiyBody((bodies.SpreadGatherLayer(50, MUSIC_PALETTE, 1, 5, 5),), _BLUE_BACKGROUND, 15),
    ),
    NativePreset(
        7,
        "Scanning1",
        797,
        bodies.DiyBody((bodies.RotationLayer(50, MUSIC_PALETTE, 8, 90, 0),), _BLUE_BACKGROUND, 15),
    ),
    NativePreset(
        8,
        "Scanning2",
        797,
        bodies.DiyBody((bodies.RotationLayer(50, MUSIC_PALETTE, 8, 90, 1),), _BLUE_BACKGROUND, 15),
    ),
    NativePreset(
        9,
        "Breathe1",
        797,
        bodies.DiyBody((bodies.RandomBreathingLayer(100, MUSIC_PALETTE, 10, 1),), _BLUE_BACKGROUND, 5),
    ),
    NativePreset(
        10,
        "Breathe2",
        797,
        bodies.DiyBody((bodies.RandomBreathingLayer(50, MUSIC_PALETTE, 10, 0),), _BLUE_BACKGROUND, 15),
    ),
    NativePreset(
        11,
        "Spin1",
        797,
        bodies.DiyBody((bodies.MeteorLayer(100, MUSIC_PALETTE, 8, 5, 3, 5, 1),), _BLUE_BACKGROUND, 5),
    ),
    NativePreset(
        12,
        "Spin2",
        797,
        bodies.DiyBody((bodies.MeteorLayer(100, MUSIC_PALETTE, 8, 5, 3, 5, 0),), _BLUE_BACKGROUND, 5),
    ),
    NativePreset(
        13,
        "Gradient Block",
        797,
        bodies.DiyBody((bodies.RandomGradientLayer(50, MUSIC_PALETTE, 1, 12),), _BLUE_BACKGROUND, 15),
    ),
    NativePreset(
        14,
        "Fade",
        797,
        bodies.DiyBody((bodies.SingleParameterLayer(8, 50, MUSIC_PALETTE),), _BLUE_BACKGROUND, 15),
    ),
    NativePreset(
        15,
        "Finger sketch",
        798,
        bodies.PaintBody((bodies.PaintLayer((), 1, 50, 100, 1, 0),), (0, 0, 0), 100, 1),
    ),
)

PAINT = PaintSpec(
    body=painted,
    background=(255, 255, 255),
    default_style="flash",
    speed=Slider(0, 100, 50),
    brightness=Slider(0, 100, 100),
    background_brightness=Slider(1, 100, 100),
    styles=(
        PaintStyle(1, "flash", "Flash"),
        PaintStyle(2, "breathe", "Breathe"),
        PaintStyle(3, "clockwise", "Clockwise"),
        PaintStyle(4, "counter_clockwise", "Counterclockwise"),
        PaintStyle(5, "contract", "Contract"),
        PaintStyle(6, "expand", "Expand"),
        PaintStyle(7, "cross", "Cross"),
    ),
    # Centre, then five rings from the inside out, each in editor order.
    wire_indices=(
        132,
        *range(125, 119, -1),
        *range(131, 125, -1),
        *range(106, 95, -1),
        *range(119, 106, -1),
        *range(76, 59, -1),
        *range(95, 76, -1),
        *range(34, 11, -1),
        *range(59, 34, -1),
        *range(5, -1, -1),
        *range(11, 5, -1),
    ),
    counts_wrap=False,
)

LARGE_PACKET_GAP = 0.015  # seconds before each write of a large-packet upload

_FAMILIES = {
    797: NativeFamily(
        EffectKind.NATIVE_DIY,
        Transfer.BYTE_INDEX,
        NATIVE_BODY_SUBTYPE,
        read_diy,
        bodies.open_diy,
        bodies.layer_speeds,
        marked=True,
        before_write_interval=0.0,
    ),
    798: NativeFamily(
        EffectKind.NATIVE_PAINT,
        Transfer.WORD_INDEX,
        NATIVE_BODY_SUBTYPE,
        read_paint,
        bodies.open_paint,
        bodies.layer_speeds,
        rewrite_scene=bodies.paint_scene,
        marked=True,
        before_write_interval=LARGE_PACKET_GAP,
    ),
}

NATIVE = NativeEffects(_FAMILIES, _PRESETS, start=None, first_section=None, second_section=None)

_ACTIONS = {style.code: style.label for style in PAINT.styles}
_RINGS = (1, 12, 24, 36, 48, 12)  # centre outwards, one ring to a row


def _groups(canvas: Canvas, layer: Layer) -> tuple[bodies.PaintGroup, ...]:
    cells: dict[Rgb, list[int]] = {}
    for cell, index in enumerate(canvas.positions):
        if (colour := layer.pixels[index]) is not None:
            cells.setdefault(colour, []).append(PAINT.wire_indices[cell])
    return tuple(bodies.PaintGroup(colour, tuple(indices)) for colour, indices in cells.items())


def _body(canvas: Canvas, background: Rgb, brightness: int, mode: int, layers: tuple[Layer, ...]) -> bytes:
    painted = tuple(
        bodies.PaintLayer(
            _groups(canvas, layer), layer.action, layer.speed, cast(int, layer.brightness), priority, layer.duration
        )
        for priority, layer in enumerate(layers, 1)
    )
    return bodies.PaintBody(painted, background, brightness, int(mode)).encode()


DRAWING = Drawing(
    Canvas(48, 6, 5, cells=len(PAINT.wire_indices), rows=_RINGS, speed_min=0),
    _body,
    duration=Slider(100, 30000, 10000),
    durations=(*range(100, 1000, 100), *range(1000, 30001, 1000)),
    start_action=1,
    retarget_actions={"all": 1},
    actions={"all": tuple(_ACTIONS)},
    action_names=_ACTIONS,
    slowest=0,
    layer_brightness=100,
    modes=("overlay", "animation"),
    start_mode="overlay",
    speed=50,
    colour=RED,
    background=RGB_WHITE,
    brightness=Slider(1, 100, 100),
    moving_speed=None,
    subtype=Subtype.native_layers,
    pictures=False,
).editor
