"""Drawings on one bulb."""

from ...protocol.converters import RGB_WHITE, Rgb
from ...protocol.frame import child, rgb_node, schema_root, serialize
from ...protocol.writers.drawing import RGB_SIZE, DrawingMode, Layer, colour_groups
from ...protocol.writers.effect_bodies import Subtype
from .. import action_labels
from ..authoring import Slider
from ..drawing import (
    Area,
    Canvas,
    Direction,
    Drawing,
    Gradient,
)
from ..vocab import (
    BLUE,
    GREEN,
    RED,
)

_WIRE = schema_root("h7046")
_WORD = 2
_HEADER = 1 + RGB_SIZE + 3  # discriminator, background, brightness, mode, count
_RECORD = 1 + _WORD + 5 + _WORD + 4  # kind, data length, controls, duration, reserved
_ACTION_NAMES = dict(
    enumerate(
        (
            action_labels.TWINKLE,
            action_labels.UP,
            action_labels.DOWN,
            action_labels.LEFT,
            action_labels.RIGHT,
            action_labels.UPPER_LEFT,
            action_labels.UPPER_RIGHT,
            action_labels.BOTTOM_LEFT,
            action_labels.BOTTOM_RIGHT,
        )
    )
)


def _body(_canvas: Canvas, background: Rgb, brightness: int, mode: int, layers: tuple[Layer, ...]) -> bytes:
    root = _WIRE.BulbDrawingBody()
    root.background = rgb_node(root, background)
    root.brightness, root.show_type, root.num_layers = brightness, mode, len(layers)
    root.layers = []
    for ordinal, layer in enumerate(layers, 1):
        record = child(_WIRE.Layer, root)
        colour_groups(_WIRE, record, layer)
        record.speed, record.brightness, record.action = layer.speed, 100, layer.action
        record.priority = ordinal if mode == DrawingMode.overlay else layer.priority
        record.duration = layer.duration
        record.length = _RECORD - 1 + record.len_data  # no per-layer show type
        root.layers.append(record)
    return serialize(root, _HEADER + sum(_WORD + record.length for record in root.layers))


_GRADIENT = Gradient(
    colours=(RED, GREEN, BLUE),
    fewest=2,
    most=3,
    areas=(
        Area(
            0,
            0,
            10,
            5,
            smallest=(3, 3),
            directions=(
                Direction("Up", "up"),
                Direction("Down", "down"),
                Direction("Left", "left"),
                Direction("Right", "right"),
                Direction("Up and left", "up_left"),
                Direction("Up and right", "up_right"),
                Direction("Down and left", "down_left"),
                Direction("Down and right", "down_right"),
                Direction("Along the drag", "along_line"),
            ),
        ),
        Area(
            0,
            5,
            5,
            1,
            smallest=(3, 1),
            directions=(
                Direction("Left", "left"),
                Direction("Right", "right"),
                Direction("Along the drag", "along_line"),
            ),
        ),
    ),
)

DRAWING = Drawing(
    Canvas(10, 6, 3, cells=55, speed_min=0),
    _body,
    duration=Slider(100, 30000, 2000),
    duration_step=10,
    start_action=0,
    actions={"all": tuple(range(9))},
    action_names=_ACTION_NAMES,
    slowest=0,
    fastest=100,
    modes=("overlay", "animation"),
    start_mode="overlay",
    mode_names={"overlay": "Overlap Layers", "animation": "Carousel"},
    role_names={"overlay": "Layer", "frame": "Animation"},
    target_names={"all": "All"},
    ordered=(("animation", "frame"),),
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
