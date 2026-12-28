"""How the light bars' steady colour is sent and read."""

from collections.abc import Mapping
from dataclasses import replace

from ...protocol.converters import KelvinRange
from ..vocab import (
    StaticColour,
    colour_from_section_pages,
    send_section_rgb_and_kelvin,
    white_by_bar,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)


def colour_of(whites: KelvinRange, bars: Mapping[str, tuple[int, ...]]) -> StaticColour:
    """A picked white is sent as that white; each bar reports its own temperature."""
    picked = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin, whites, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )
    by_bar = white_by_bar(send_section_rgb_and_kelvin, bars)
    return replace(by_bar, write=picked.write, swatches=picked.swatches)
