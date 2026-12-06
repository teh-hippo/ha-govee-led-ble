"""Whole-device colour, through the standard writer's arguments."""

from .. import load_generated_class
from ..converters import Rgb
from ..frame import child, rgb_node, serialize_frame

Whole = load_generated_class("whole_colour", "WholeColour")
_TAIL = 8


def static_colour(rgb_direct: Rgb, kelvin: int, preview: Rgb, mask: int) -> bytes:
    if mask != 1:
        raise ValueError("whole-device colour cannot select segments")
    root = Whole()
    root.header = b"\x33\x05\x0d"
    root.body = child(Whole.Colour, root)
    root.body.rgb_direct = rgb_node(root.body, rgb_direct)
    root.body.kelvin = kelvin
    root.body.rgb_preview = rgb_node(root.body, preview)
    root.body.unknown_tail = bytes(_TAIL)
    return serialize_frame(root)
