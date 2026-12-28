"""How H60A6's steady colour is sent and shown."""

from dataclasses import replace

from ...protocol.converters import KelvinRange
from ..vocab import (
    StaticColour,
    colour_from_section_pages,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)


def section_colour(whites: KelvinRange, *, shows_whites: bool) -> StaticColour:
    """A picked white is sent as that white, and shows as a plain colour where the lamp offers no temperature."""
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin, whites, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )
    return colour if shows_whites else replace(colour, swatches=None)
