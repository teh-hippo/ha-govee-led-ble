"""The normal masked-RGB command has no numeric Kelvin field."""

from .. import load_generated_class
from ..converters import Rgb, shown_rgb
from ..frame import child, rgb_node, serialize_frame

Colour = load_generated_class("masked_colour", "MaskedColour")


def static_colour(rgb_direct: Rgb, kelvin: int, preview: Rgb, mask: int) -> bytes:
    root = Colour()
    root.body = child(Colour.Colour, root)
    root.body.rgb = rgb_node(root.body, shown_rgb(rgb_direct, kelvin, preview))
    root.body.mask = mask
    return serialize_frame(root)
