"""Drawings on the lamp and its base."""

from typing import Any

from ...protocol.converters import RGB_WHITE, Rgb
from ...protocol.frame import child, rgb_node, schema_root, serialize
from ...protocol.writers.drawing import RGB_SIZE, Layer, png
from ...protocol.writers.effect_bodies import Subtype
from .. import action_labels
from ..authoring import Slider
from ..drawing import (
    Area,
    Canvas,
    Direction,
    Drawing,
    Gradient,
    Targets,
)
from ..vocab import (
    BLUE,
    GREEN,
    RED,
)

_OUTER_CAPACITY = int(schema_root("h6020").RasterCapacity.outer)
_LAYERS = 10
_WIDTH, _HEIGHT = 21, 11
_BASE = _WIDTH * (_HEIGHT - 1)  # the base is the last row
_STILL = 11
_LAMP_ACTIONS = (_STILL, *range(9))
_ACTION_NAMES = {
    **dict(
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
    ),
    _STILL: action_labels.NONE,
}
_WORD = 2
_HEADER = 1 + RGB_SIZE + 2 + 3  # kind, background, brightness, mode, three counts
_RECORD = 1 + _WORD + 8  # target, image length, animation


def _layer(wire: Any, parent: Any, layer: Layer, width: int) -> Any:
    node = child(wire.Layer, parent)
    record = node.record = child(wire.LayerRecord, node)
    record.kind = wire.DrawingTarget[layer.target]
    record.image = png(layer.pixels, width)
    record.len_image = len(record.image)
    record.action, record.speed, record.brightness = layer.action, layer.speed, 100
    record.ordinal = len(parent.layers) + 1
    record.duration = layer.duration
    record.transitions = bytes(_WORD)
    node.len_record = _RECORD + record.len_image
    return node


def _body(canvas: Canvas, background: Rgb, brightness: int, mode: int, layers: tuple[Layer, ...]) -> bytes:
    wire = schema_root("h6020")
    drawing = wire.RasterDrawing()
    effect = drawing.effect = child(wire.GraffitiEffectPayload, drawing)
    root = effect.body = child(wire.Graffiti, effect)
    root.background, root.brightness, root.group_mode = rgb_node(root, background), brightness, mode
    outer = root.outer_capacity
    root.top, root.middle, root.bottom = [child(wire.LayerGroup, root, n) for n in (outer, canvas.layers, outer)]
    root.remainder = b""
    for bank in (root.top, root.middle, root.bottom):
        bank.layers = []
        bank.num_layers = 0
    size = _HEADER
    for layer in layers:
        bank = {"background": root.top, "foreground": root.bottom}.get(layer.role, root.middle)
        node = _layer(wire, bank, layer, canvas.width)
        bank.layers.append(node)
        bank.num_layers += 1
        size += _WORD + node.len_record
    drawing.len_effect = size
    return serialize(drawing, _WORD + size)


_GRADIENT = Gradient(
    colours=(RED, GREEN, BLUE),
    fewest=2,
    most=3,
    areas=(
        Area(
            0,
            0,
            _WIDTH,
            _HEIGHT,
            smallest=(5, 5),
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
    Canvas(_WIDTH, _HEIGHT, _LAYERS, speed_min=1),
    _body,
    duration=Slider(100, 25000, 3000),
    duration_step=10,
    slowest=1,
    fastest=100,
    start_action=0,
    actions={"all": _LAMP_ACTIONS, "lamp": _LAMP_ACTIONS, "base": (_STILL, 0, 3, 4)},
    targets=Targets({"lamp": (0, _BASE), "base": (_BASE, _WIDTH * _HEIGHT)}, kept_on_move=True),
    mixed={"background": _OUTER_CAPACITY, "frame": _LAYERS, "foreground": _OUTER_CAPACITY},
    action_names=_ACTION_NAMES,
    speed=50,
    modes=("overlay", "animation", "mixed"),
    mixed_roles=("background", "frame", "foreground"),
    start_mode="overlay",
    mode_names={"overlay": "Layer", "animation": "Carousel", "mixed": "Combo"},
    role_names={"overlay": "Layer", "frame": "Animation", "background": "Background", "foreground": "Foreground"},
    target_names={"all": "Whole", "lamp": "Light Body", "base": "Base"},
    colour=RED,
    background=RGB_WHITE,
    brightness=Slider(1, 100, 100),
    moving_speed=None,
    subtype=Subtype.native_layers,
    pictures=False,
    apply_to_all=False,
    gradient=_GRADIENT,
).editor
