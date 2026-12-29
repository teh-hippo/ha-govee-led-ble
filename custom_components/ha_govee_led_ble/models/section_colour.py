"""What the sections show while the lamp reports a colour temperature."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from ..protocol.converters import kelvin_report_rgb

type SectionField = tuple[str, int]
# What sections show other than their own reported colour, given every section's latest report.
type SectionsShown = Callable[[Mapping[SectionField, object]], Mapping[SectionField, object]]


@dataclass(frozen=True, slots=True)
class WhiteReport:
    """A reply that arrived while a temperature was showing."""

    kelvin: int
    previous: int | None  # the temperature before this reply
    from_mode: bool  # the reply reports steady colour
    combined: bool
    sections: int
    keys: tuple[SectionField, ...]  # the section colours this reply settles
    reported: Mapping[SectionField, object]  # the section colours it carries
    shown: Callable[[SectionField], object]


@dataclass(frozen=True, slots=True)
class SectionColour:
    show: Callable[[WhiteReport], Mapping[SectionField, object]]
    only_steady: bool  # the temperature ends with steady colour, and section writes leave the mode known


def _white_rgb(white: WhiteReport) -> Mapping[SectionField, object]:
    return {} if white.combined else dict.fromkeys(white.keys, kelvin_report_rgb(white.kelvin))


def _refill(white: WhiteReport) -> Mapping[SectionField, object]:
    if not white.from_mode:
        return {}
    shown = {"colour": kelvin_report_rgb(white.kelvin), "level": 100}
    return {(field, n): value for n in range(1, white.sections + 1) for field, value in shown.items()}


SECTIONS_SHOW_WHITE_RGB = SectionColour(_white_rgb, only_steady=False)  # over the section pages
STEADY_REPLY_FILLS_SECTIONS_WHITE = SectionColour(_refill, only_steady=True)  # with full levels, until the next pages
