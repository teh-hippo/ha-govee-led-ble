"""Whole-device colour with a temperature flag rather than a Kelvin value."""

from .. import load_generated_class
from ..converters import Rgb
from ..frame import child, rgb_node, serialize_frame

Whole = load_generated_class("whole_colour_temperature_flag", "WholeColourTemperatureFlag")


def static_colour(rgb_direct: Rgb, kelvin: int, preview: Rgb, mask: int) -> bytes:
    if mask != 1:
        raise ValueError("whole-device colour cannot select segments")
    root = Whole()
    root.body = child(Whole.Colour, root)
    root.body.rgb_direct = rgb_node(root.body, rgb_direct)
    root.body.is_temperature = int(kelvin != 0)
    root.body.rgb_preview = rgb_node(root.body, preview)
    return serialize_frame(root)
