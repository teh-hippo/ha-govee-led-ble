"""How H60A6's steady colour is sent and shown."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from ...protocol.converters import RGB_WHITE, KelvinRange, Rgb, segment_mask_lsb
from ...protocol.writers import standard_commands
from ..painting import GroupedColours, SectionPaint, Sent, one_colour, section_values
from ..put_back import (
    NOTHING,
    LevelsInGroups,
    Look,
    SwitchEach,
    held_colours,
    held_levels,
    joined,
    one_message_per_colour,
    whole_brightness,
)
from ..vocab import (
    StaticColour,
    colour_from_section_pages,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)

if TYPE_CHECKING:
    from ..product import Resolved

PANEL = 13
RING = tuple(range(1, PANEL))
# Painting every section takes a white by its temperature, over a wider range than the lamp's own control.
_PAINTED_WHITES = KelvinRange(1000, 10000, palette_aliases=True)
_GROUPS = GroupedColours(4, first_group=1)
_LEVELS = LevelsInGroups(14, first_group=1)
_SWITCHES = SwitchEach((0, 1))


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
    """A picked white is sent as that white, and shows as a plain colour where sections offer no temperature."""
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin, whites, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )
    return colour if shows_whites else replace(colour, swatches=None)


@dataclass(frozen=True, slots=True)
class PanelAndRing:
    """Every section on a lamp whose panel and ring show whites: the panel by itself, then the ring."""

    whites: KelvinRange  # the lamp's own, which the panel's message stays inside

    def __call__(self, m: Resolved, colours: Sequence[SectionPaint]) -> Sent:
        plain = [one_colour(m, colour) for colour in colours]
        panel, ring = plain[PANEL - 1], [plain[section - 1] for section in RING]
        panel_white = _PAINTED_WHITES.kelvin_of(panel)
        ring_white = _PAINTED_WHITES.kelvin_of(ring[0]) if len(set(ring)) == 1 else None
        if panel_white is None and ring_white is None:
            return _GROUPS(m, colours)
        kelvin = panel_white or self.whites.low
        if not self.whites.low <= kelvin <= self.whites.high:
            kelvin = self.whites.low
        first = _white(m, kelvin, panel, (PANEL,))
        held: list[Rgb | int] = list(plain)
        held[PANEL - 1] = self._shown(m, panel)
        if ring_white is None:
            return Sent((first, *_GROUPS(m, ring).frames), section_values(held), None)
        for section in RING:
            held[section - 1] = self._shown(m, ring[0])
        return Sent((first, _white(m, ring_white, ring[0], RING)), section_values(held), None)

    def _shown(self, m: Resolved, colour: Rgb) -> Rgb | int:
        kelvin = m.settable_colour.white_of(colour, 1)
        return colour if kelvin is None else kelvin


def _white(m: Resolved, kelvin: int, colour: Rgb, sections: tuple[int, ...]) -> bytes:
    return m.settable_colour.write(RGB_WHITE, kelvin, colour, segment_mask_lsb(sections, m.segments))


def _brightness_and_switches(m: Resolved, look: Look) -> Sent:
    return joined(whole_brightness(m, look), _SWITCHES(m, look))


def _shown() -> Sent:
    return Sent((standard_commands.show_uploaded_sections(),), {}, None)


def _levels(m: Resolved, look: Look) -> Sent:
    levels = held_levels(m, look)
    return NOTHING if levels is None else _LEVELS(m, levels)


def put_back_one_colour(m: Resolved, look: Look) -> Sent:
    """Overall brightness, both switches, then a white as that white, or a colour as a group and the message that
    shows it."""
    colours = held_colours(m, look)
    if m.settable_colour.white_of(one_colour(m, colours[0]), 1) is not None:
        return joined(_brightness_and_switches(m, look), one_message_per_colour(m, colours))
    return joined(_brightness_and_switches(m, look), _GROUPS(m, colours), _shown())


def put_back_groups(m: Resolved, look: Look) -> Sent:
    """Overall brightness, both switches, every section's colour and level, then the message that shows them."""
    return joined(_brightness_and_switches(m, look), _GROUPS(m, held_colours(m, look)), _levels(m, look), _shown())


@dataclass(frozen=True, slots=True)
class PutBackPanelAndRing:
    """Overall brightness, both switches, the panel and the ring as painting sends them, then every level.  The levels
    go twice when the panel is a white and the ring is not one white."""

    paint: PanelAndRing

    def __call__(self, m: Resolved, look: Look) -> Sent:
        colours = held_colours(m, look)
        plain = [one_colour(m, colour) for colour in colours]
        ring = {plain[section - 1] for section in RING}
        ring_white = len(ring) == 1 and _PAINTED_WHITES.kelvin_of(next(iter(ring))) is not None
        twice = _PAINTED_WHITES.kelvin_of(plain[PANEL - 1]) is not None and not ring_white
        levels = _levels(m, look)
        again = Sent(levels.frames, {}, None) if twice else NOTHING
        return joined(_brightness_and_switches(m, look), self.paint(m, colours), levels, again)
