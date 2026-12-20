"""Model light geometry and light-count-dependent preset recipes."""

from dataclasses import dataclass
from enum import StrEnum

type SceneGroupLayout = tuple[tuple[int, bool], ...]


class Recipe(StrEnum):
    """Closed set of light-count-dependent preset recipes."""

    RGBIC = "rgbic"
    NORMAL = "normal"
    GROUPED_METEORS = "grouped_meteors"
    BULB = "bulb"


@dataclass(frozen=True)
class SectionLayout:
    """How a lamp's sections follow from its light count: `per_section` lights each, rounded up unless
    `round_up` is false, at least one and up to `max_sections`."""

    per_section: int
    max_sections: int
    round_up: bool = True
    max_lights: int | None = None

    def count(self, lights: int) -> int:
        raw = (lights + self.per_section - 1) // self.per_section if self.round_up else lights // self.per_section
        return min(max(1, raw), self.max_sections)


@dataclass(frozen=True)
class ConfiguredStrings:
    """The register counts strings, or individual bulbs for mixed-length sets."""

    per_string: int
    maximum: int
    bulb_counts: tuple[int, ...] = ()

    @property
    def counts(self) -> tuple[int, ...]:
        return self.bulb_counts or tuple(range(1, self.maximum + 1))

    @property
    def options(self) -> tuple[tuple[str, int], ...]:
        return tuple((str(count), count) for count in self.counts)


@dataclass(frozen=True)
class Geometry:
    """Logical section layout and physical light count, nominal until an installed count is resolved."""

    sections: int | SectionLayout
    lights: int | None = None
    fit_layered: bool = False
    configured_strings: ConfiguredStrings | None = None
