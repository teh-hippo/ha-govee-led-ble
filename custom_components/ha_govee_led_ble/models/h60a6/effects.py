"""Native effects, painting and Graffiti on the ceiling light."""

from typing import cast

from ...protocol.converters import RGB_WHITE, Rgb
from ...protocol.writers.drawing import Layer
from ...protocol.writers.effect_bodies import Subtype
from ..drawing import (
    Area,
    Canvas,
    Direction,
    Drawing,
    Gradient,
)
from ..vocab import (
    BLUE,
    CYAN,
    GREEN,
    NATIVE_BODY_SUBTYPE,
    ORANGE,
    RED,
    VIOLET,
    YELLOW,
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
from .recolour import MOVING_LAYERS, POINT_LAYERS

MUSIC_PALETTE: tuple[Rgb, ...] = (RED, ORANGE, YELLOW, GREEN, BLUE, CYAN, VIOLET)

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
        bodies.DiyBody((bodies.SpreadGatherLayer(50, MUSIC_PALETTE, 1, 5, 6, rebound=0),), _BLUE_BACKGROUND, 15),
    ),
    NativePreset(
        6,
        "Gather",
        797,
        bodies.DiyBody((bodies.SpreadGatherLayer(50, MUSIC_PALETTE, 1, 5, 5, rebound=0),), _BLUE_BACKGROUND, 15),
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
        bodies.DiyBody((bodies.RandomBreathingLayer(50, MUSIC_PALETTE, 10, 1),), _BLUE_BACKGROUND, 5),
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
        bodies.DiyBody((bodies.MeteorLayer(50, MUSIC_PALETTE, 8, 5, 3, 5, 1),), _BLUE_BACKGROUND, 5),
    ),
    NativePreset(
        12,
        "Spin2",
        797,
        bodies.DiyBody((bodies.MeteorLayer(50, MUSIC_PALETTE, 8, 5, 3, 5, 0),), _BLUE_BACKGROUND, 5),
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
    own_subtype=Subtype.native_layers,
    background=(255, 255, 255),
    default_style="flash",
    speed=Slider(0, 100, 50),
    brightness=Slider(0, 100, 100),
    background_brightness=Slider(1, 100, 100),
    styles=(  # the keys are the names saved effects and automations store
        PaintStyle(1, "flash", "Twinkle"),
        PaintStyle(2, "breathe", "Breathe"),
        PaintStyle(3, "clockwise", "Clockwise"),
        PaintStyle(4, "counter_clockwise", "Counterclockwise"),
        PaintStyle(5, "contract", "Gather"),
        PaintStyle(6, "expand", "Diffuse"),
        PaintStyle(7, "cross", "Cross Straightforward"),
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
        recolour=MOVING_LAYERS,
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
        recolour=POINT_LAYERS,
    ),
}

NATIVE = NativeEffects(_FAMILIES, _PRESETS, start=None, sections=None)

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


# The cells each gradient colour takes, first to last.
_OUTWARD = tuple(tuple(range(sum(_RINGS[:ring]), sum(_RINGS[: ring + 1]))) for ring in range(len(_RINGS)))
_DOWN = (
    (*range(73, 77), *range(117, 122), 132),
    (*range(13, 16), *range(34, 43), *range(67, 73), *range(77, 82), *range(112, 117), 122, 131),
    (
        *range(4),
        *range(10, 13),
        *range(16, 19),
        *range(31, 34),
        *range(43, 46),
        *range(64, 67),
        *range(82, 85),
        *range(109, 112),
        123,
        130,
    ),
    (
        *range(4, 10),
        *range(19, 22),
        *range(28, 31),
        *range(46, 49),
        *range(61, 64),
        *range(85, 88),
        *range(106, 109),
        124,
        129,
    ),
    (*range(22, 28), *range(49, 61), *range(88, 93), *range(101, 106), 125, 128),
    (*range(93, 101), 126, 127),
)
_RIGHT = (
    (*range(105, 113), 129, 130),
    (*range(28, 34), *range(58, 70), *range(100, 105), *range(113, 118), 128, 131),
    (
        0,
        *range(7, 13),
        *range(25, 28),
        *range(34, 37),
        *range(55, 58),
        *range(70, 73),
        *range(97, 100),
        *range(118, 121),
        127,
        132,
    ),
    (
        *range(1, 7),
        *range(13, 16),
        *range(22, 25),
        *range(37, 40),
        *range(52, 55),
        *range(73, 76),
        *range(94, 97),
        121,
        126,
    ),
    (*range(16, 22), *range(40, 52), *range(76, 81), *range(89, 94), 122, 125),
    (*range(81, 89), 123, 124),
)
_GRADIENT = Gradient(
    colours=(RED, GREEN, BLUE),
    fewest=2,
    most=3,
    areas=(
        Area(
            0,
            0,
            48,
            len(_RINGS),
            smallest=None,
            directions=(
                Direction("Inward", "gamma_groups", _OUTWARD[::-1]),
                Direction("Outward", "gamma_groups", _OUTWARD),
                Direction("Up", "gamma_groups", _DOWN[::-1]),
                Direction("Down", "gamma_groups", _DOWN),
                Direction("Left", "gamma_groups", _RIGHT[::-1]),
                Direction("Right", "gamma_groups", _RIGHT),
                Direction("Along the drag", "along_line"),
            ),
        ),
    ),
)

DRAWING = Drawing(
    Canvas(48, 6, 5, cells=len(PAINT.wire_indices), rows=_RINGS, speed_min=0),
    _body,
    duration=Slider(100, 30000, 10000),
    duration_step=10,
    durations=(*range(100, 1000, 100), *range(1000, 30001, 1000)),
    start_action=1,
    actions={"all": tuple(_ACTIONS)},
    action_names=_ACTIONS,
    slowest=0,
    fastest=100,
    layer_brightness=Slider(0, 100, 100),
    modes=("overlay", "animation"),
    start_mode="overlay",
    mode_names={"overlay": "Overlap Layers", "animation": "Carousel"},
    role_names={"overlay": "Layer", "frame": "Animation"},
    target_names={"all": "All"},
    speed=50,
    colour=RED,
    background=RGB_WHITE,
    brightness=Slider(1, 100, 100),
    moving_speed=None,
    subtype=Subtype.native_layers,
    pictures=False,
    apply_to_all=False,
    gradient=_GRADIENT,
).editor
