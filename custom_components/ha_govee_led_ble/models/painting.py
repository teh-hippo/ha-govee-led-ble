"""How a lamp takes a colour for every section at once."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from itertools import batched
from typing import TYPE_CHECKING, Any

from ..protocol.converters import Rgb
from ..protocol.writers import effect_bodies, standard_commands
from .upload_terms import LayeredReply, UploadTerms

if TYPE_CHECKING:
    from .product import Resolved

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


def section_values(colours: Sequence[object]) -> dict[Any, object]:
    return {("colour", n): colour for n, colour in enumerate(colours, 1)}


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
        plain = [one_colour(m, colour) for colour in colours]
        records: dict[Rgb, list[int]] = {}
        for index, colour in enumerate(plain):
            records.setdefault(colour, []).append(index)
        frames = (
            *effect_bodies.section_colours(list(records.items())),
            standard_commands.show_uploaded_sections(),
        )
        return Sent(frames, section_values(plain), UploadTerms(self.reply, self.before_write_interval))
