"""Segment colour with an RGB/Kelvin companion and big-endian mask."""

from ...protocol import load_generated_class
from ...protocol.converters import Rgb
from ...protocol.frame import child, rgb_node, serialize_frame

Colour = load_generated_class("big_endian_colour", "BigEndianColour")
_ALL_SECTIONS = 0xFF


def static_colour(rgb_direct: Rgb, kelvin: int, preview: Rgb, mask: int) -> bytes:
    root = Colour()
    root.body = child(Colour.Colour, root)
    root.body.rgb_direct = rgb_node(root.body, rgb_direct)
    root.body.kelvin = kelvin
    root.body.rgb_preview = rgb_node(root.body, preview)
    # Legacy whole-lamp white uses a fixed ff 00 pair, unlike the big-endian RGB selection.
    root.body.mask = 0xFF00 if kelvin and mask == _ALL_SECTIONS else mask
    return serialize_frame(root)
