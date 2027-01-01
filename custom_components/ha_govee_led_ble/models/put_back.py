"""How a lamp puts back the look it showed before an effect: overall brightness, its colours and levels, its parts."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from itertools import batched
from typing import TYPE_CHECKING, Any

from ..protocol.converters import PaletteTemperature, Rgb, kelvin_report_rgb, segment_mask_lsb
from ..protocol.writers import standard_commands
from .music import BLACK
from .painting import (
    GroupedColours,
    SectionPaint,
    SectionsUpload,
    Sent,
    by_colour,
    colour_number,
    level_number,
    message_order,
    one_colour,
    sections_of,
)
from .vocab import Register

if TYPE_CHECKING:
    from .product import Resolved

BRIGHTNESS_NUMBER = "brightness_number"  # overall brightness as the lamp itself counts it
NOTHING = Sent((), {}, None)


@dataclass(frozen=True, slots=True)
class Look:
    held: Mapping[
        Any, object
    ]  # what the lamp showed, under the key each reply reports it by; unknown values are absent
    brightness: int | None  # asked for with the look, as the lamp counts it; None: the held one


type LookMessages = Callable[[Resolved, Look], Sent]
# Given every section's level in order.
type Levels = Callable[[Resolved, Sequence[int]], Sent]
# Given every section's colour and, where all are known, every section's level.
type Switches = LookMessages
type Packed = Callable[[Resolved, Sequence[SectionPaint], Sequence[int] | None], Sent]


@dataclass(frozen=True, slots=True)
class PutBack:
    look: LookMessages
    gap: float = field(kw_only=True)  # seconds from one message to the next; no answer is waited for between them


def joined(*parts: Sent) -> Sent:
    frames = tuple(frame for part in parts for frame in part.frames)
    values = {key: value for part in parts for key, value in part.values.items()}
    return Sent(frames, values, next((part.upload for part in parts if part.upload is not None), None))


def whole_brightness(m: Resolved, look: Look) -> Sent:
    number = look.held.get(BRIGHTNESS_NUMBER) if look.brightness is None else look.brightness
    return _brightness(m, number) if type(number) is int else NOTHING


def asked_brightness(m: Resolved, look: Look) -> Sent:
    return NOTHING if look.brightness is None else _brightness(m, look.brightness)


def _brightness(m: Resolved, number: int) -> Sent:
    return Sent((m.commands.writers.brightness(number),), {"brightness": m.status.brightness_reply(number)}, None)


def _picked(m: Resolved, held: object) -> Rgb:
    """A held colour as the colour picked for it: a white as its table colour, an unlit section as it is sent."""
    match held:
        case PaletteTemperature(companion=companion):
            return companion
        case int() if (colour := kelvin_report_rgb(held)) is not None:
            return colour
        case (int() as red, int() as green, int() as blue):
            return (red, green, blue) if m.sections is None else m.sections.sent((red, green, blue))
    raise ValueError(f"{m.sku} holds no colour to put back for {held!r}")


def held_colours(m: Resolved, look: Look) -> list[SectionPaint]:
    colours: list[SectionPaint] = []
    for section in range(1, m.segments + 1):
        parts = look.held.get(("gradient", section))
        if isinstance(parts, tuple):
            colours.append(tuple(_picked(m, part) for part in parts))
        else:
            colours.append(_picked(m, look.held.get(("colour", section))))
    if not colours:
        raise ValueError(f"{m.sku} with this identity has no section to put a colour back on")
    return colours


def held_levels(m: Resolved, look: Look) -> list[int] | None:
    """Every section's level, or None while any is unknown."""
    levels = [look.held.get(("level", section)) for section in range(1, m.segments + 1)]
    return [level for level in levels if type(level) is int] if all(type(level) is int for level in levels) else None


def smooth_change(m: Resolved, look: Look) -> Sent:
    setting, value = m.setting(Register.GRADUAL), look.held.get(Register.GRADUAL.value)
    if setting is None or setting.writer is None:
        raise ValueError(f"{m.sku} with this identity has no smooth-change setting to put back")
    if type(value) is not int:
        return NOTHING
    built = setting.writer(value)
    return Sent(tuple(built) if isinstance(built, list) else (built,), {Register.GRADUAL.value: value}, None)


def no_switches(_m: Resolved, _look: Look) -> Sent:
    return NOTHING


@dataclass(frozen=True, slots=True)
class SwitchEach:
    """A message for each part in `order` whose switch is known."""

    order: tuple[int, ...]

    def __call__(self, m: Resolved, look: Look) -> Sent:
        write = m.commands.writers.part_enable
        if write is None:
            raise ValueError(f"{m.sku} with this identity has no switch for each part to put back")
        known = {("part", part): on for part in self.order if type(on := look.held.get(("part", part))) is bool}
        return Sent(tuple(write(part, on) for (_name, part), on in known.items()), known, None)


@dataclass(frozen=True, slots=True)
class SwitchesTogether:
    """The lamp's one message for all of `parts`, once every switch is known."""

    parts: tuple[int, ...]

    def __call__(self, m: Resolved, look: Look) -> Sent:
        write = m.commands.writers.part_mask
        if write is None:
            raise ValueError(f"{m.sku} with this identity has no one switch for its parts to put back")
        known = {("part", part): on for part in self.parts if type(on := look.held.get(("part", part))) is bool}
        if len(known) != len(self.parts):
            return NOTHING
        return Sent((write(sum(1 << part for (_name, part), on in known.items() if on)),), known, None)


def _level_values(levels: Sequence[int]) -> dict[Any, object]:
    return {("level", section): level for section, level in enumerate(levels, 1)}


@dataclass(frozen=True, slots=True)
class LevelsTogether:
    """One message with the levels of the first `most` sections."""

    most: int

    def __call__(self, _m: Resolved, levels: Sequence[int]) -> Sent:
        sent = levels[: self.most]
        return Sent((standard_commands.section_levels(sent, group=None),), _level_values(sent), None)


@dataclass(frozen=True, slots=True)
class LevelsInGroups:
    """A numbered message for each `size` sections."""

    size: int
    first_group: int = field(kw_only=True)

    def __call__(self, _m: Resolved, levels: Sequence[int]) -> Sent:
        groups = enumerate(batched(levels, self.size, strict=False), self.first_group)
        frames = tuple(standard_commands.section_levels(members, group=group) for group, members in groups)
        return Sent(frames, _level_values(levels), None)


def levels_one_by_one(m: Resolved, levels: Sequence[int]) -> Sent:
    """A message for each level, naming its sections."""
    sections: dict[int, list[int]] = {}
    for section, level in enumerate(levels, 1):
        sections.setdefault(level, []).append(section)
    frames = tuple(
        standard_commands.static_brightness(level, segment_mask_lsb(sections[level], m.segments))
        for level in message_order(sections, level_number)
    )
    return Sent(frames, _level_values(levels), None)


def one_message_per_colour(m: Resolved, colours: Sequence[SectionPaint]) -> Sent:
    """Each colour as the lamp takes a picked one: all sections at once where it says how, else a message for each."""
    if m.sections is not None and (painted := m.sections.every_section(m, colours)) is not None:
        return painted
    return _each_colour(m, colours)


def _each_colour(m: Resolved, colours: Sequence[SectionPaint]) -> Sent:
    sections = sections_of(m, colours)
    frames = [
        m.settable_colour.plain(colour, segment_mask_lsb(sections[colour], m.segments))
        for colour in message_order(sections, colour_number)
    ]
    return by_colour(m, sections, frames)


def _ordinary(colour: Sent, levels: Sent, *after: Sent) -> Sent:
    """Colours, levels, then the rest.  A lone colour message with no levels goes again after anything that follows."""
    followed = any(part.frames for part in after)
    again = Sent(colour.frames, {}, None) if len(colour.frames) == 1 and not levels.frames and followed else NOTHING
    return joined(colour, levels, *after, again)


def _smooth(m: Resolved, look: Look, offered: bool) -> Sent:
    return smooth_change(m, look) if offered else NOTHING


@dataclass(frozen=True, slots=True)
class OrdinaryLook:
    """Overall brightness, a message for each colour, the levels, smooth-change, then the part switches."""

    levels: Levels | None = field(kw_only=True)  # None: no levels go back
    smooth_change: bool = field(kw_only=True)
    switches: Switches = field(kw_only=True)

    def __call__(self, m: Resolved, look: Look) -> Sent:
        known = held_levels(m, look) if self.levels is not None else None
        levels = self.levels(m, known) if self.levels is not None and known is not None else NOTHING
        body = _ordinary(
            one_message_per_colour(m, held_colours(m, look)),
            levels,
            _smooth(m, look, self.smooth_change),
            self.switches(m, look),
        )
        return joined(whole_brightness(m, look), body)


@dataclass(frozen=True, slots=True)
class GroupsThenLevels:
    groups: GroupedColours
    levels: Levels

    def __call__(self, m: Resolved, colours: Sequence[SectionPaint], levels: Sequence[int] | None) -> Sent:
        sent = self.groups(m, colours)
        return sent if levels is None else joined(sent, self.levels(m, levels))


@dataclass(frozen=True, slots=True)
class UploadWithLevels:
    """One upload naming the sections of each colour and of each level."""

    upload: SectionsUpload

    def __call__(self, m: Resolved, colours: Sequence[SectionPaint], levels: Sequence[int] | None) -> Sent:
        if levels is None:
            raise ValueError(f"{m.sku} puts no look back while a section's level is unknown")
        return self.upload.with_levels(m, colours, levels)


@dataclass(frozen=True, slots=True)
class PackedLook:
    """Overall brightness, smooth-change, every section's colour and level together, the messages that show them, then
    the part switches.  One white of the lamp's own on every section goes as the ordinary look does."""

    colours: Packed
    smooth_change: bool = field(kw_only=True)
    closings: int = field(kw_only=True)  # messages that show what was sent
    one_white: Levels | None = field(kw_only=True)  # its levels; None: one white goes as several colours do
    switches: Switches = field(kw_only=True)

    def __call__(self, m: Resolved, look: Look) -> Sent:
        colours, levels = held_colours(m, look), held_levels(m, look)
        smooth, parts = _smooth(m, look, self.smooth_change), self.switches(m, look)
        white = one_colour(m, colours[0])
        if self.one_white is None or len(set(colours)) > 1 or m.settable_colour.white_of(white, m.segments) is None:
            shown = Sent((standard_commands.show_uploaded_sections(),) * self.closings, {}, None)
            body = joined(smooth, self.colours(m, colours, levels), shown, parts)
        else:
            dimmed = NOTHING if levels is None else self.one_white(m, levels)
            body = _ordinary(_each_colour(m, colours), dimmed, smooth, parts)
        return joined(whole_brightness(m, look), body)


@dataclass(frozen=True, slots=True)
class BlackGoesBackAs:
    """The look, with `colour` in place of each black the lamp held."""

    colour: Rgb
    look: LookMessages

    def __call__(self, m: Resolved, look: Look) -> Sent:
        held = {key: self.colour if value == BLACK else value for key, value in look.held.items()}
        return self.look(m, Look(held, look.brightness))


def colour_alone(m: Resolved, look: Look) -> Sent:
    """The colour as it was picked, and nothing of the look besides.  A brightness asked for with it goes first."""
    held = look.held.get(("colour", 1))
    mask = segment_mask_lsb((1,), m.segments)
    if isinstance(held, int):
        kelvin, preview = m.commands.kelvin(held)
        colour = Sent((m.settable_colour.write(m.commands.kelvin_direct_rgb, kelvin, preview, mask),), {}, None)
        held = kelvin
    else:
        colour = Sent((m.settable_colour.plain(_picked(m, held), mask),), {}, None)
    return joined(asked_brightness(m, look), Sent(colour.frames, {("colour", 1): held}, None))
