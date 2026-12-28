"""How the strip's steady colour is sent."""

from dataclasses import dataclass

from ...protocol.converters import KelvinRange, Rgb
from ..vocab import (
    StaticColour,
    colour_from_section_pages,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
)

NO_DIRECT_COLOUR = (0, 0, 0)


@dataclass(frozen=True, slots=True)
class _WhiteForWholeStrip:
    """A picked white is sent as that white for the whole strip, and as a plain colour for chosen sections."""

    whites: KelvinRange
    sections: int

    def __call__(self, direct: Rgb, kelvin: int, preview: Rgb, mask: int) -> bytes:
        white = self.whites.kelvin_of(direct) if not kelvin and mask.bit_count() == self.sections else None
        if white is not None:
            return send_section_rgb_and_kelvin(NO_DIRECT_COLOUR, white, direct, mask)
        return send_section_rgb_and_kelvin(direct, kelvin, preview, mask)


def colour_of(whites: KelvinRange, sections: int) -> StaticColour:
    return StaticColour(
        _WhiteForWholeStrip(whites, sections),
        colour_from_section_pages,
        white_or_its_reported_rgb,
        swatches=whites,
        fewest_white_sections=sections,
    )
