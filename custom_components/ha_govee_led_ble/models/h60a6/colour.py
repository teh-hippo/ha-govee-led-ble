"""How H60A6's steady colour is sent and shown."""

from collections.abc import Callable
from dataclasses import replace

from ...protocol.converters import KelvinRange
from ..vocab import (
    StaticColour,
    colour_from_section_pages,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)

PANEL = 13
RING = tuple(range(1, PANEL))


def white_reach(picked: tuple[int, ...], _shown: Callable[[int], object]) -> tuple[int, ...]:
    """The ring takes one white: picking any of it sets all of it.  The panel follows only when picked."""
    if set(picked).isdisjoint(RING):
        return picked
    return (*RING, PANEL) if PANEL in picked else RING


def brightness_reach(picked: tuple[int, ...], shown: Callable[[int], object]) -> tuple[int, ...]:
    """A ring showing one white dims as a whole; a coloured ring dims section by section."""
    ring = {shown(section) for section in RING}
    one_white = len(ring) == 1 and isinstance(next(iter(ring)), int)
    return white_reach(picked, shown) if one_white else picked


def section_colour(whites: KelvinRange, *, shows_whites: bool) -> StaticColour:
    """A picked white is sent as that white, and shows as a plain colour where the lamp offers no temperature."""
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin, whites, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )
    return colour if shows_whites else replace(colour, swatches=None)
