"""Music on the firmware that keeps its own sensitivity."""

from ...protocol import load_generated_class
from ...protocol.converters import Rgb
from ...protocol.frame import child, rgb_node, serialize_frame

_Wire = load_generated_class("retained_music", "RetainedMusic")


def retained_selector(mode_id: int, retained: int, *, calm: bool = False, colour: Rgb | None = None) -> bytes:
    root = _Wire()
    body = root.body = child(_Wire.MusicSelector, root)
    body.mode_id = mode_id
    body.unknown_retained = retained
    if body.has_rgb:
        body.rgb = rgb_node(body, colour or (255, 0, 0))
    body.unknown_tail = bytes(11 if body.has_rgb else 14)
    return serialize_frame(root)
