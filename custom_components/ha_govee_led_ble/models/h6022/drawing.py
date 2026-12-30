"""Drawings on the table lamp's matrix."""

from typing import Any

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

_WIRE = schema_root("h6022")
_WORD = 2
_HEADER = 1 + RGB_SIZE + 3  # discriminator, background, brightness, mode, count
_RECORD = 1 + _WORD + 5 + _WORD + 4  # kind, data length, controls, duration, reserved
_ROTATION = (9, 10)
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
            action_labels.CLOCKWISE,
            action_labels.ANTICLOCKWISE,
        )
    )
)


def _coordinate_layer(parent: Any, layer: Layer, ordinal: int) -> Any:
    record = child(_WIRE.Layer, parent)
    body = record.body = child(_WIRE.CoordinateLayer, record)
    colour_groups(_WIRE, body, layer)
    body.speed, body.brightness, body.action = layer.speed, 100, layer.action
    body.show_type = int(parent.show_type == DrawingMode.mixed and layer.role == "frame")
    body.priority = ordinal if parent.show_type == DrawingMode.overlay else layer.priority
    body.duration = layer.duration
    record.length = _RECORD + body.len_data
    return record


def _body(_canvas: Canvas, background: Rgb, brightness: int, mode: int, layers: tuple[Layer, ...]) -> bytes:
    root = _WIRE.MatrixLayersBody()
    root.background = rgb_node(root, background)
    root.background_brightness, root.show_type, root.num_layers = brightness, mode, len(layers)
    root.layers = [_coordinate_layer(root, layer, index) for index, layer in enumerate(layers, 1)]
    size = _HEADER - 1 + sum(_WORD + record.length for record in root.layers)
    return bytes((_WIRE.MatrixMarker.upload,)) + serialize(root, size)


_GRADIENT = Gradient(
    colours=(RED, GREEN, BLUE),
    fewest=2,
    most=3,
    areas=(
        Area(
            0,
            0,
            12,
            11,
            smallest=(2, 2),
            directions=(
                Direction("Up", "up"),
                Direction("Down", "down"),
                Direction("Left", "left"),
                Direction("Right", "right"),
                Direction("Up and left", "up_left"),
                Direction("Up and right", "up_right"),
                Direction("Down and left", "down_left"),
                Direction("Down and right", "down_right"),
                Direction("Outward", "outward"),
                Direction("Inward", "inward"),
                Direction("Along the drag", "along_line"),
            ),
        ),
    ),
)

DRAWING = Drawing(
    Canvas(12, 11, 3, speed_min=1, max_upload_frames=24),
    _body,
    duration=Slider(100, 30000, 10000),
    duration_step=10,
    start_action=0,
    actions={"all": (*range(9), *_ROTATION)},
    single_actions=frozenset(_ROTATION),
    action_names=_ACTION_NAMES,
    ordered=(("mixed", "overlay"),),
    speed=50,
    slowest=1,
    fastest=100,
    modes=("overlay", "animation", "mixed"),
    mixed_roles=("overlay", "frame"),
    start_mode="overlay",
    mode_names={"overlay": "Layer", "animation": "Carousel", "mixed": "Custom"},
    role_names={"overlay": "Layer", "frame": "Animation"},
    target_names={"all": "All"},
    colour=RED,
    background=RGB_WHITE,
    brightness=Slider(1, 100, 100),
    moving_speed=None,
    subtype=Subtype.native_layers,
    pictures=False,
    apply_to_all=False,
    gradient=_GRADIENT,
).editor
