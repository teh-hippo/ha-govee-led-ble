"""Colour for firmware that addresses the two bars, not their sections."""

from ...protocol.converters import BarMask, KelvinRange, Rgb, shown_rgb
from ...protocol.frame import child, rgb_node, schema_root, serialize_frame

_WIRE = schema_root("h6053")
_KELVIN = KelvinRange(2000, 9000, palette_aliases=True)
_ANY_KELVIN = KelvinRange(0, 0xFFFF, palette_aliases=True)
_BARS = {1: BarMask.left_bar, 2: BarMask.right_bar, 3: BarMask.both}


def written_kelvin(rgb: Rgb) -> int | None:
    """The bars store a recognised white as a temperature, or their lowest one if it is outside their range."""
    return None if _ANY_KELVIN.kelvin_of(rgb) is None else _KELVIN.kelvin_of(rgb) or _KELVIN.low


def static_colour(rgb: Rgb, kelvin: int, preview: Rgb, mask: int) -> bytes:
    root = _WIRE.EarlyColourFrame()
    root.body = child(_WIRE.ColourWrite, root)
    root.body.mask = _BARS[mask]
    colour = shown_rgb(rgb, kelvin, preview)
    root.body.rgb = rgb_node(root.body, colour)
    root.body.kelvin = kelvin or written_kelvin(rgb) or 0
    root.body.padding = bytes(10)
    return serialize_frame(root)
