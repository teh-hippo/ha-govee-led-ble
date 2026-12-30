"""Pictures and text on the curtain."""

import string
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
    TextRules,
)
from ..vocab import (
    BLUE,
    GREEN,
    RED,
)

_WIRE = schema_root("h70b1")
_WORD = 2
_HEADER = RGB_SIZE + 3  # background, brightness, mode, count
_PAINTING = 1 + _WORD + 4 + _WORD  # kind, image length, controls, duration
_TEXT = 3 + 2 * RGB_SIZE + 1 + 4 + _WORD  # kind, position, length, two colours, size, controls, duration
_LEFT, _RIGHT = 3, 4
_POSITIONS = ("top", "middle", "bottom")
_SIZES = ("small", "large")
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


def _controls(parent: Any, layer: Layer, ordinal: int) -> Any:
    controls = child(_WIRE.LayerControls, parent)
    controls.action, controls.speed, controls.brightness = layer.action, layer.speed, 100
    controls.priority, controls.duration = ordinal, layer.duration
    return controls


def _painting(node: Any, canvas: Canvas, layer: Layer, ordinal: int) -> None:
    node.kind = _WIRE.CurtainLayerKind.painting
    record = node.record = child(_WIRE.Painting, node)
    record.image = png(layer.pixels, canvas.width)
    record.len_image = len(record.image)
    record.controls = _controls(record, layer, ordinal)
    node.len_record = _PAINTING + record.len_image


def _text(node: Any, layer: Layer, ordinal: int) -> None:
    text = layer.text
    assert text is not None
    node.kind = _WIRE.CurtainLayerKind.text
    record = node.record = child(_WIRE.TextLine, node)
    record.position = _WIRE.TextPosition[text.position]
    record.value, record.len_value = text.value, len(text.value)
    record.colour = rgb_node(record, text.colour)
    record.backdrop = b"\xff" * RGB_SIZE
    record.glyph_size = _WIRE.TextSize[text.size]
    record.controls = _controls(record, layer, ordinal)
    node.len_record = _TEXT + record.len_value


def _body(canvas: Canvas, background: Rgb, brightness: int, mode: int, layers: tuple[Layer, ...]) -> bytes:
    root = _WIRE.CurtainDrawing()
    root.background = rgb_node(root, background)
    root.background_brightness, root.show_type, root.num_layers = brightness, mode, len(layers)
    root.layers = []
    size = _HEADER
    for ordinal, layer in enumerate(layers, 1):
        node = child(_WIRE.PictureLayer, root)
        if layer.text:
            _text(node, layer, ordinal)
        else:
            _painting(node, canvas, layer, ordinal)
        root.layers.append(node)
        size += _WORD + node.len_record
    return serialize(root, size)


_GRADIENT = Gradient(
    colours=(RED, GREEN, BLUE),
    fewest=2,
    most=3,
    areas=(
        Area(
            0,
            0,
            20,
            26,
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
    Canvas(20, 26, 5, max_upload_frames=97, speed_min=0),
    _body,
    duration=Slider(100, 30000, 500),
    duration_step=10,
    speed=0,
    moving_speed=50,
    start_action=0,
    actions={"all": tuple(range(9))},
    action_names=_ACTION_NAMES,
    modes=("overlay", "animation"),
    start_mode="overlay",
    mode_names={"overlay": "Layer", "animation": "Carousel"},
    role_names={"overlay": "Layer", "frame": "Animation"},
    target_names={"all": "All"},
    subtype=Subtype.curtain_picture,
    text=TextRules(
        characters=string.ascii_letters + string.digits + " #$_&-+()/*\"':;!?,.",
        hint="English letters, digits and common punctuation",
        max_length=50,
        sizes=_SIZES,
        size="small",
        positions=_POSITIONS,
        position="top",
        size_names={"small": "Small", "large": "Large"},
        position_names={"top": "Top", "middle": "Middle", "bottom": "Bottom"},
        actions=(_LEFT, _RIGHT),
        action=_LEFT,
        colour=(255, 0, 0),
    ),
    pictures=True,
    apply_to_all=True,
    slowest=1,
    fastest=100,
    colour=RED,
    background=RGB_WHITE,
    brightness=Slider(1, 100, 100),
    gradient=_GRADIENT,
).editor
