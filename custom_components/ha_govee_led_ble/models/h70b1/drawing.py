"""Pictures on the curtain."""

from ...protocol.converters import Rgb
from ...protocol.frame import child, rgb_node, schema_root, serialize
from ...protocol.writers.drawing import RGB_SIZE, Layer, png
from ...protocol.writers.effect_bodies import Subtype
from ..drawing import Canvas, Drawing

_WIRE = schema_root("h70b1")
_WORD = 2
_HEADER = RGB_SIZE + 3  # background, brightness, mode, count
_RECORD = 1 + _WORD + 4 + _WORD  # kind, image length, controls, duration


def _body(canvas: Canvas, background: Rgb, brightness: int, mode: int, layers: tuple[Layer, ...]) -> bytes:
    root = _WIRE.CurtainDrawing()
    root.background = rgb_node(root, background)
    root.background_brightness, root.show_type, root.num_layers = brightness, mode, len(layers)
    root.layers = []
    size = _HEADER
    for ordinal, layer in enumerate(layers, 1):
        node = child(_WIRE.PictureLayer, root)
        record = node.record = child(_WIRE.Painting, node)
        record.image = png(layer.pixels, canvas.width)
        record.len_image = len(record.image)
        record.action, record.speed, record.brightness = layer.action, layer.speed, 100
        record.priority, record.duration = ordinal, layer.duration
        node.len_record = _RECORD + record.len_image
        root.layers.append(node)
        size += _WORD + node.len_record
    return serialize(root, size)


DRAWING = Drawing(
    Canvas(20, 26, 5, max_upload_frames=97),
    _body,
    duration=(500, 30000),
    speed=0,
    still=True,
    actions={"all": tuple(range(9))},
    modes=("overlay", "animation"),
    subtype=Subtype.curtain_picture,
).editor
