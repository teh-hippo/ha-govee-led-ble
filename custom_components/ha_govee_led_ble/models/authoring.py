"""Shared model data for paint and palette authoring."""

from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, ClassVar, Literal

from ..protocol.writers import effect_bodies
from .music import MUSIC_PALETTE, Rgb

_FAMILY_CODE_MAX = 0xFF
_COLOURS_MAX = 255 // 3  # the body counts its palette in bytes


@dataclass(frozen=True)
class PaintStyle:
    code: int
    key: str
    label: str


PAINT_CYCLE = PaintStyle(2, "cycle", "Cycle")
PAINT_CLOCKWISE = PaintStyle(9, "clockwise", "Clockwise")
PAINT_COUNTER_CLOCKWISE = PaintStyle(10, "counter_clockwise", "Counterclockwise")
PAINT_TWINKLE = PaintStyle(15, "twinkle", "Twinkle")
PAINT_GRADIENT = PaintStyle(19, "gradient", "Gradient")
PAINT_BREATHE = PaintStyle(20, "breathe", "Breathe")


@dataclass(frozen=True)
class Slider:
    low: int
    high: int
    start: int

    def __post_init__(self) -> None:
        if not self.low <= self.start <= self.high:
            raise ValueError(f"slider start {self.start} is outside {self.low} to {self.high}")


@dataclass(frozen=True, kw_only=True)
class PaintSpec:
    addressing: Literal["segments", "lights"]
    background: Rgb
    styles: tuple[PaintStyle, ...]
    default_style: str
    speed: Slider
    brightness: Slider
    # None when the lamp lights its background at a level it fixes itself.
    background_brightness: Slider | None
    # Empty when each position is sent as its own index.
    wire_indices: tuple[int, ...]
    # The lamp's own upload: effect, speed, brightness, background and its level, then each colour with its positions.
    body: Callable[[int, int, int, Rgb, int | None, tuple[tuple[Rgb, tuple[int, ...]], ...]], bytes] | None
    # True when the editor offers every light and sends a count or position past 255 as its remainder after 256.
    counts_wrap: bool = False

    def __post_init__(self) -> None:
        if self.default_style not in {style.key for style in self.styles}:
            raise ValueError(f"default paint style {self.default_style!r} is not offered")


@dataclass(frozen=True)
class PaletteSubstyle:
    code: int
    key: str
    label: str
    palette_min: int = 1


@dataclass(frozen=True)
class PaletteFamily:
    code: int
    key: str
    label: str
    substyles: tuple[PaletteSubstyle, ...] = ()
    palette_max: int = 8
    supports_multi: bool = True
    palette_min: int = 1
    secondary_bounds: tuple[int, int] | None = None
    fixed_speed: int | None = None
    secondary_default: Rgb | None = None
    speed_min: int | None = None
    speed_default: int | None = None
    colours_default: tuple[Rgb, ...] = ()


@dataclass(frozen=True, kw_only=True)
class OwnPaletteFamily(PaletteFamily, ABC):
    """A palette effect whose settings and body are the lamp's own."""

    controls: ClassVar[frozenset[str]] = frozenset()  # content settings beyond the shared ones

    @abstractmethod
    def body(self, style: int, speed: int, palette: tuple[Rgb, ...], content: Mapping[str, Any]) -> bytes:
        """The upload body for saved content, refusing settings the effect does not have."""

    @abstractmethod
    def studio(self) -> dict[str, Any]:
        """The controls and defaults Studio shows."""


_WHOLE = PaletteSubstyle(0, "whole", "Whole strip")
_CYCLE = PaletteSubstyle(2, "cycle", "Cycle")
_SECTION_STYLES = (_WHOLE, PaletteSubstyle(1, "sections", "Sections"), _CYCLE)
_DIRECTION_STYLES = (
    PaletteSubstyle(9, "clockwise", "Clockwise"),
    PaletteSubstyle(10, "counter_clockwise", "Counterclockwise"),
)
PALETTE_FADE = PaletteFamily(0, "fade", "Fade", _SECTION_STYLES)
PALETTE_JUMPING = PaletteFamily(1, "jumping", "Jumping", (_WHOLE, _CYCLE))
PALETTE_BLINKING = PaletteFamily(2, "blinking", "Blinking", _SECTION_STYLES)
PALETTE_MARQUEE = PaletteFamily(
    3,
    "marquee",
    "Marquee",
    (
        PaletteSubstyle(3, "all", "Together"),
        PaletteSubstyle(4, "gathered", "Gather"),
        PaletteSubstyle(5, "dispersive", "Disperse"),
    ),
)
PALETTE_MUSIC = PaletteFamily(
    4,
    "music",
    "Music",
    (
        PaletteSubstyle(8, "rhythm", "Rhythm"),
        PaletteSubstyle(6, "spectrum", "Spectrum"),
        PaletteSubstyle(7, "rolling", "Rolling"),
    ),
    supports_multi=False,
)
PALETTE_STREAM = PaletteFamily(8, "stream", "Stream", _DIRECTION_STYLES)
PALETTE_FLOW = PaletteFamily(9, "flow", "Flow", _DIRECTION_STYLES)
PALETTE_CHASE = PaletteFamily(
    10, "chase", "Chase", (PaletteSubstyle(0, "default", "Default"),), palette_max=3, supports_multi=False
)
STRIP_NON_MUSIC_FAMILIES = (
    PALETTE_FADE,
    PALETTE_JUMPING,
    PALETTE_BLINKING,
    PALETTE_MARQUEE,
    PALETTE_STREAM,
    PALETTE_FLOW,
    PALETTE_CHASE,
)


@dataclass(frozen=True)
class PaletteDesign:
    """A palette effect in the lamp's own format."""

    pairs: tuple[tuple[int, int], ...]  # the family and style of each effect
    palette: tuple[Rgb, ...]
    body: bytes


@dataclass(frozen=True)
class PaletteSpec:
    families: tuple[PaletteFamily, ...]
    basic_speed_min: int = 1
    combined_speed_min: int = 0
    default_colours: tuple[Rgb, ...] = MUSIC_PALETTE
    combined_families: tuple[PaletteFamily, ...] = ()  # offered when effects are combined; none: the same ones
    combined_names: tuple[str, ...] = ()  # the part each combined effect plays on, where that is what they are for
    combined_max: int = 4
    encode: Callable[[Mapping[str, Any], Sequence[Any]], PaletteDesign] | None = None  # saved content and its effects
    templates: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)  # Studio's starting points, by template ID
    own_subtype: int = effect_bodies.Subtype.native_layers

    def minimum_speed(self, family: PaletteFamily) -> int:
        if family.speed_min is not None:
            return family.speed_min
        return 0 if isinstance(family, OwnPaletteFamily) else self.basic_speed_min

    def own_body(self, pairs: tuple[tuple[int, int], ...]) -> bool:
        """Whether the lamp builds the body itself."""
        own = {family.code for family in self.families if isinstance(family, OwnPaletteFamily)}
        return self.encode is not None or any(code in own for code, _style in pairs)

    def colour_bounds(self, pairs: tuple[tuple[int, int], ...]) -> tuple[int, int]:
        by_code = {family.code: family for family in self.families}
        if not pairs or any(
            type(code) is not int
            or type(chosen) is not int
            or code not in by_code
            or all(option.code != chosen for option in by_code[code].substyles)
            for code, chosen in pairs
        ):
            raise ValueError("palette needs known effect families and styles")
        minimum = max(
            max(by_code[code].palette_min, option.palette_min)
            for code, chosen in pairs
            for option in by_code[code].substyles
            if option.code == chosen
        )
        return minimum, min(by_code[code].palette_max for code, _ in pairs)


STANDARD_PALETTE = PaletteSpec(
    families=(
        PALETTE_FADE,
        PALETTE_JUMPING,
        PALETTE_BLINKING,
        PALETTE_MARQUEE,
        PALETTE_MUSIC,
        PALETTE_STREAM,
        PALETTE_FLOW,
        PALETTE_CHASE,
    )
)
WHOLE_BASIC_FAMILIES = (
    PaletteFamily(0, "fade", "Fade", (PaletteSubstyle(0, "whole", "Whole light"),)),
    PaletteFamily(1, "jumping", "Jumping", (PaletteSubstyle(0, "whole", "Whole light"),)),
    PaletteFamily(2, "blinking", "Blinking", (PaletteSubstyle(0, "whole", "Whole light"),)),
)
WHOLE_BASIC_PALETTE = PaletteSpec(families=WHOLE_BASIC_FAMILIES, basic_speed_min=0, combined_speed_min=0)


def resolve_palette(palette: PaletteSpec) -> PaletteSpec:
    families = palette.families
    if not families or any(
        not isinstance(family, PaletteFamily)
        or not isinstance(family.code, int)
        or isinstance(family.code, bool)
        or not 0 <= family.code <= _FAMILY_CODE_MAX
        or not isinstance(family.key, str)
        or not family.key
        or not isinstance(family.label, str)
        or not family.label
        or type(family.palette_min) is not int
        or type(family.palette_max) is not int
        or not 1 <= family.palette_min <= family.palette_max <= _COLOURS_MAX
        or any(not 1 <= style.palette_min <= family.palette_max for style in family.substyles)
        or not isinstance(family.supports_multi, bool)
        for family in families
    ):
        raise ValueError("palette families need valid records and byte codes")
    if len({family.code for family in families}) != len(families):
        raise ValueError("palette family codes must be unique")
    return palette
