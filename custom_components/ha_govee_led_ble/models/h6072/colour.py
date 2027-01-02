"""Segment colour with an RGB/Kelvin companion and big-endian mask, and the whites the lamp offers."""

from dataclasses import dataclass

from ...protocol.converters import KELVIN_STEP, RGB_WHITE, KelvinRange, Rgb
from ...protocol.frame import child, rgb_node, schema_root, serialize_frame
from ...protocol.writers.standard_commands import swatch_colour
from ..product import White

_WIRE = schema_root("h6072")
_MASK_BYTE = 8


def static_colour(rgb_direct: Rgb, kelvin: int, preview: Rgb, mask: int) -> bytes:
    root = _WIRE.ColourWrite()
    root.body = child(_WIRE.Colour, root)
    root.body.rgb_direct = rgb_node(root.body, rgb_direct)
    root.body.kelvin = kelvin
    root.body.rgb_preview = rgb_node(root.body, preview)
    # A white puts its low mask byte first, unlike the big-endian RGB selection. Every section fits in that byte.
    root.body.mask = mask << _MASK_BYTE if kelvin else mask
    return serialize_frame(root)


def _scale(value: int, source: tuple[int, int], target: tuple[int, int]) -> int:
    low, high = source
    if value <= low:
        return target[0]
    if value >= high:
        return target[1]
    scaled = target[0] + (value - low) * (target[1] - target[0]) // (high - low)
    return (scaled + KELVIN_STEP // 2) // KELVIN_STEP * KELVIN_STEP


@dataclass(frozen=True)
class _StretchedWhites(KelvinRange):
    """Users pick from a narrower range, which is stretched over what the lamp is sent."""

    @property
    def display_bounds(self) -> tuple[int, int]:
        return 2200, 6500

    def to_display(self, kelvin: int) -> int:
        return _scale(kelvin, (self.low, self.high), self.display_bounds)

    def from_display(self, kelvin: int) -> int:
        return _scale(kelvin, self.display_bounds, (self.low, self.high))


WHITE = White(_StretchedWhites(2000, 9000, palette_aliases=False), RGB_WHITE)


SWATCHES = KelvinRange(2000, 9000, palette_aliases=True)


def slider_or_swatch(rgb_direct: Rgb, kelvin: int, preview: Rgb, mask: int) -> bytes:
    """The slider repeats the temperature colour. A picked white starts with plain white."""
    if kelvin:
        return static_colour(preview, kelvin, preview, mask)
    return swatch_colour(rgb_direct, kelvin, preview, mask, swatches=SWATCHES, writer=static_colour)
