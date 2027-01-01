"""How a lamp takes a colour for every section at once."""

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from itertools import batched
from typing import TYPE_CHECKING, Any

from ..protocol.converters import RGB_WHITE, KelvinRange, Rgb, segment_mask_lsb
from ..protocol.writers import effect_bodies, standard_commands
from .upload_terms import LayeredReply, UploadTerms

if TYPE_CHECKING:
    from .product import Resolved

_FIRST_SLOTS = 16  # doubled while the keys would fill more than `_FULLEST` of them
_FULLEST = 0.75
_WORD = 0xFFFFFFFF
_HALF_WORD = 16
_OPAQUE = 0xFF

type SectionPaint = Rgb | tuple[Rgb, ...]  # one colour, or one for each part of a bulb


@dataclass(frozen=True, slots=True)
class Sent:
    frames: tuple[bytes, ...]
    values: Mapping[Any, object]  # what the messages leave, as replies report it
    upload: UploadTerms | None


# Given every section's colour in order; None: a message for each colour picked serves.
type EverySection = Callable[[Resolved, Sequence[SectionPaint]], Sent | None]


def one_by_one(_m: Resolved, _colours: Sequence[SectionPaint]) -> None:
    return None


def one_colour(m: Resolved, colour: SectionPaint) -> Rgb:
    match colour:
        case (int() as red, int() as green, int() as blue):
            return red, green, blue
    raise ValueError(f"{m.sku} takes one colour for each segment")


def message_order[Key](keys: Iterable[Key], hashed: Callable[[Key], int]) -> list[Key]:
    """The order in which one message or record for each key goes out; keys that tie stay as given."""
    keys = list(keys)
    slots = _FIRST_SLOTS
    while len(keys) > slots * _FULLEST:
        slots *= 2

    def slot(key: Key) -> int:
        value = hashed(key) & _WORD
        return (value ^ value >> _HALF_WORD) & (slots - 1)

    return sorted(keys, key=slot)


def colour_number(colour: Rgb) -> int:
    """A colour as one opaque 32-bit value."""
    return int.from_bytes((_OPAQUE, *colour))


def level_number(level: int) -> int:
    return level


def section_values(colours: Sequence[object]) -> dict[Any, object]:
    return {("colour", n): colour for n, colour in enumerate(colours, 1)}


def sections_of(m: Resolved, colours: Sequence[SectionPaint]) -> dict[Rgb, list[int]]:
    """The sections taking each colour, numbered from one, in the order each colour first comes."""
    sections: dict[Rgb, list[int]] = {}
    for number, colour in enumerate(colours, 1):
        sections.setdefault(one_colour(m, colour), []).append(number)
    return sections


def by_colour(m: Resolved, sections: Mapping[Rgb, list[int]], frames: Iterable[bytes]) -> Sent:
    """What messages naming each colour's sections leave: a white the lamp takes is held as its temperature."""
    held: dict[int, object] = {}
    for colour, numbers in sections.items():
        own = m.settable_colour.white_of(colour, len(numbers))
        held.update(dict.fromkeys(numbers, colour if own is None else own))
    return Sent(tuple(frames), section_values([held[number] for number in sorted(held)]), None)


def in_section_order(m: Resolved, colours: Sequence[SectionPaint]) -> Sent:
    """A message for each colour, in the order its first section comes."""
    sections = sections_of(m, colours)
    frames = (
        m.settable_colour.write(colour, 0, (0, 0, 0), segment_mask_lsb(numbers, m.segments))
        for colour, numbers in sections.items()
    )
    return by_colour(m, sections, frames)


@dataclass(frozen=True, slots=True)
class GroupedColours:
    """A message for each `size` sections, every white as a plain colour."""

    size: int
    first_group: int = field(kw_only=True)

    def __call__(self, m: Resolved, colours: Sequence[SectionPaint]) -> Sent:
        plain = [one_colour(m, colour) for colour in colours]
        frames = tuple(
            standard_commands.grouped_colours(group, members, size=self.size)
            for group, members in enumerate(batched(plain, self.size, strict=False), self.first_group)
        )
        return Sent(frames, section_values(plain), None)


@dataclass(frozen=True, slots=True)
class SectionsUpload:
    """One upload naming each colour's sections, then the message that shows it; every white is a plain colour."""

    reply: LayeredReply
    before_write_interval: float = field(kw_only=True)

    def __call__(self, m: Resolved, colours: Sequence[SectionPaint]) -> Sent:
        sent = self.with_levels(m, colours, ())
        return replace(sent, frames=(*sent.frames, standard_commands.show_uploaded_sections()))

    def with_levels(self, m: Resolved, colours: Sequence[SectionPaint], levels: Sequence[int]) -> Sent:
        """The upload alone, naming each level's sections after each colour's."""
        plain = [one_colour(m, colour) for colour in colours]
        records: dict[Rgb, list[int]] = {}
        for index, colour in enumerate(plain):
            records.setdefault(colour, []).append(index)
        dimmed: dict[int, list[int]] = {}
        for index, level in enumerate(levels):
            dimmed.setdefault(level, []).append(index)
        frames = effect_bodies.section_colours(
            [(colour, records[colour]) for colour in message_order(records, colour_number)],
            [(level, dimmed[level]) for level in message_order(dimmed, level_number)],
        )
        values = {**section_values(plain), **{("level", n): level for n, level in enumerate(levels, 1)}}
        return Sent(tuple(frames), values, UploadTerms(self.reply, self.before_write_interval))


@dataclass(frozen=True, slots=True)
class OneByOneWithWhites:
    """A message for each colour, with a white by its temperature over `whites`."""

    whites: KelvinRange

    def __call__(self, m: Resolved, colours: Sequence[SectionPaint]) -> Sent:
        sections = sections_of(m, colours)
        frames: list[bytes] = []
        for colour in message_order(sections, colour_number):
            mask = segment_mask_lsb(sections[colour], m.segments)
            if kelvin := self.whites.kelvin_of(colour):
                frames.append(m.settable_colour.write(RGB_WHITE, kelvin, colour, mask))
            else:
                frames.append(m.settable_colour.write(colour, 0, (0, 0, 0), mask))
        return by_colour(m, sections, frames)
