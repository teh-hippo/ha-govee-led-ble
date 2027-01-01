"""Controls a lamp's present state holds.  Each lamp states its own condition and what the user is told."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from functools import cache

from ..protocol.converters import rgb_kelvin

# The white each picked section shows and the white every section shows; None for a section showing a colour.
type WhiteTest = Callable[[Sequence[int | None], Sequence[int | None]], bool]


def any_section_white(_picked: Sequence[int | None], every: Sequence[int | None]) -> bool:
    return any(white is not None for white in every)


def picked_section_white(picked: Sequence[int | None], _every: Sequence[int | None]) -> bool:
    return any(white is not None for white in picked)


def every_section_the_same_white(_picked: Sequence[int | None], every: Sequence[int | None]) -> bool:
    return every[0] is not None and len(set(every)) == 1


@cache  # one test per range, so two readings of a lamp compare equal
def every_section_white(low: int, high: int) -> WhiteTest:
    """Whites alike or not, each within these temperatures."""
    return lambda _picked, every: all(white is not None and low <= white <= high for white in every)


def white_shown(colour: object) -> int | None:
    """The temperature of a section's colour, if it is one of the whites."""
    if isinstance(colour, int):
        return colour or None
    return rgb_kelvin(colour) if isinstance(colour, tuple) else None


@dataclass(frozen=True, slots=True)
class SectionLevelOnWhite:
    """No section brightness while the sections show white."""

    message: str
    refuses: WhiteTest


@dataclass(frozen=True, slots=True)
class SectionsOfPartOff:
    """No change to the sections of a part that is off."""

    message: str
    sections: Mapping[int, range]  # by the part's switch number


@dataclass(frozen=True, slots=True)
class SettingWhileOff:
    """Settings that stay as they are while another one is off."""

    message: str
    settings: frozenset[str]
    needs: str


@dataclass(frozen=True, slots=True)
class VideoSettingWhileOn:
    """A video setting the editor holds while a video switch is on; a look that carries both is sent whole."""

    message: str
    setting: str  # the video setting
    switch: str  # the video mode field


type Refusal = SectionLevelOnWhite | SectionsOfPartOff | SettingWhileOff | VideoSettingWhileOn
