"""Segment colour with an RGB/Kelvin companion and big-endian mask."""

from ...protocol.converters import Rgb
from ...protocol.frame import child, rgb_node, schema_root, serialize_frame

_WIRE = schema_root("h6072")
_ALL_SECTIONS = 0xFF


def static_colour(rgb_direct: Rgb, kelvin: int, preview: Rgb, mask: int) -> bytes:
    root = _WIRE.ColourWrite()
    root.body = child(_WIRE.Colour, root)
    root.body.rgb_direct = rgb_node(root.body, rgb_direct)
    root.body.kelvin = kelvin
    root.body.rgb_preview = rgb_node(root.body, preview)
    # Legacy whole-lamp white uses a fixed ff 00 pair, unlike the big-endian RGB selection.
    root.body.mask = 0xFF00 if kelvin and mask == _ALL_SECTIONS else mask
    return serialize_frame(root)
