"""Model light geometry and light-count-dependent preset recipes."""

from collections.abc import Callable
from dataclasses import dataclass

type SceneGroupLayout = tuple[tuple[int, bool], ...]


@dataclass(frozen=True)
class SectionLayout:
    """How a lamp's sections follow from its light count: `per_section` lights each, rounded up unless
    `round_up` is false, from `fewest` up to `max_sections`."""

    per_section: int
    max_sections: int
    round_up: bool
    fewest: int

    def count(self, lights: int) -> int:
        raw = (lights + self.per_section - 1) // self.per_section if self.round_up else lights // self.per_section
        return min(max(self.fewest, raw), self.max_sections)


@dataclass(frozen=True)
class ConfiguredStrings:
    """The register counts strings, or individual bulbs for mixed-length sets."""

    per_string: int
    counts: tuple[int, ...]
    reported_maximum: int
    """The highest count the lamp's reply lays out, which can exceed the counts a user can choose."""

    @property
    def options(self) -> tuple[tuple[str, int], ...]:
        return tuple((str(count), count) for count in self.counts)


type CountRule = Callable[[int | None, int, int], int]
"""The count to use, from the one reported (None: unreadable), the most the lamp takes and its normal count."""


def capped_or_normal(reported: int | None, limit: int, normal: int) -> int:
    """Too high becomes the most the lamp takes; zero, negative or unreadable becomes its normal count."""
    return normal if reported is None or reported <= 0 else min(reported, limit)


def capped_or_none(reported: int | None, limit: int, normal: int) -> int:
    """Too high becomes the most the lamp takes, zero or negative no lights, unreadable its normal count."""
    return normal if reported is None else min(max(reported, 0), limit)


@dataclass(frozen=True)
class Geometry:
    """Logical section layout and physical light count, nominal until an installed count is resolved."""

    sections: int | SectionLayout
    lights: int | None = None
    configured_strings: ConfiguredStrings | None = None
    physical_limit: int | None = None
    odd_count: CountRule | None = None  # what setup makes of an unusable count, on a lamp that reports one
