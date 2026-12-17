"""Segment colour with an RGB/Kelvin companion and big-endian mask."""

from .. import load_generated_class
from ..converters import Rgb, shown_rgb
from ..frame import child, rgb_node, serialize_frame

Colour = load_generated_class("big_endian_colour", "BigEndianColour")


def static_colour(rgb_direct: Rgb, kelvin: int, preview: Rgb, mask: int) -> bytes:
    return direct_colour(shown_rgb(rgb_direct, kelvin, preview), kelvin, preview, mask)


def direct_colour(rgb_direct: Rgb, kelvin: int, preview: Rgb, mask: int) -> bytes:
    root = Colour()
    root.body = child(Colour.Colour, root)
    root.body.rgb_direct = rgb_node(root.body, rgb_direct)
    root.body.kelvin = kelvin
    root.body.rgb_preview = rgb_node(root.body, preview)
    root.body.mask = mask
    return serialize_frame(root)
