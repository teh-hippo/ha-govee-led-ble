"""Shared model data for paint and palette authoring."""

from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, ClassVar, Final, Literal

from .music import Rgb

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
    counts_wrap: bool
    own_subtype: int | None = None  # what `body` travels as

    def __post_init__(self) -> None:
        if (self.body is None) is not (self.own_subtype is None):
            raise ValueError("a lamp's own paint body, and no other, states what it travels as")
        if self.default_style not in {style.key for style in self.styles}:
            raise ValueError(f"default paint style {self.default_style!r} is not offered")


@dataclass(frozen=True)
class PaletteSubstyle:
    code: int
    key: str
    label: str
    palette_min: int | None = None  # None: its effect's own fewest
    motion: Literal["up", "down", "both"] | None = None  # which way a preview moves; None: colours change in place


@dataclass(frozen=True)
class PaletteFamily:
    code: int
    key: str
    label: str
    substyles: tuple[PaletteSubstyle, ...] = ()
    palette_max: int = field(kw_only=True)
    supports_multi: bool = field(kw_only=True)
    palette_min: int = field(kw_only=True)
    secondary_bounds: tuple[int, int] | None = None
    fixed_speed: int | None = None  # Studio offers only this; a saved speed is still sent as it is
    secondary_default: Rgb | Literal["palette"] | None = None  # "palette": they start as the main palette
    secondary_label: str | None = None
    speed_min: int = field(kw_only=True)
    speed_max: int = field(kw_only=True)
    sent_speed: int | None = None  # sent whatever speed a design holds
    speed_default: int = field(kw_only=True)
    start_style: int = field(kw_only=True)  # the style a new effect takes
    style_label: str = field(kw_only=True)  # what the styles are a choice of
    rate: Literal["speed", "sensitivity"] = field(kw_only=True)  # what the speed setting means to the user
    colours_default: tuple[Rgb, ...] = ()

    def __post_init__(self) -> None:
        if self.substyles and self.start_style not in {style.code for style in self.substyles}:
            raise ValueError(f"{self.label} starts on a style it does not offer")
        stated = (self.secondary_default is not None, self.secondary_label is not None)
        if stated != (self.secondary_bounds is not None,) * 2:
            raise ValueError(f"{self.label} states how its secondary colours start and are labelled, when it has them")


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


@dataclass(frozen=True)
class PaletteEffect:
    """A palette effect's codes and names.  A lamp offers the styles it has, within its own limits."""

    code: int
    key: str
    label: str
    styles: tuple[PaletteSubstyle, ...]
    rate: Literal["speed", "sensitivity"]

    def offer(
        self,
        *styles: str,
        colours: tuple[int, int],
        combines: bool,
        fixed_speed: int | None = None,
        speed_min: int,
        speed_max: int,
        sent_speed: int | None = None,
        speed_default: int,
        start: str,
        style_label: str,
        colours_default: tuple[Rgb, ...] = (),
    ) -> PaletteFamily:
        named = {style.key: style for style in self.styles}
        return PaletteFamily(
            self.code,
            self.key,
            self.label,
            tuple(named[key] for key in styles),
            palette_min=colours[0],
            palette_max=colours[1],
            supports_multi=combines,
            fixed_speed=fixed_speed,
            speed_min=speed_min,
            speed_max=speed_max,
            sent_speed=sent_speed,
            speed_default=speed_default,
            start_style=named[start].code,
            style_label=style_label,
            rate=self.rate,
            colours_default=colours_default,
        )


_SECTION_STYLES = (
    PaletteSubstyle(0, "whole", "Whole"),
    PaletteSubstyle(1, "sections", "Subsection"),
    PaletteSubstyle(2, "cycle", "Cycle"),
)
_DIRECTION_STYLES = (
    PaletteSubstyle(9, "clockwise", "Clockwise"),
    PaletteSubstyle(10, "counter_clockwise", "Counterclockwise"),
)
PALETTE_FADE = PaletteEffect(0, "fade", "Fade", _SECTION_STYLES, "speed")
PALETTE_JUMPING = PaletteEffect(1, "jumping", "Jumping", _SECTION_STYLES, "speed")
PALETTE_BLINKING = PaletteEffect(2, "blinking", "Twinkle", _SECTION_STYLES, "speed")
PALETTE_MARQUEE = PaletteEffect(
    3,
    "marquee",
    "Marquee",
    (
        PaletteSubstyle(3, "all", "Straight"),
        PaletteSubstyle(4, "gathered", "Gather"),
        PaletteSubstyle(5, "dispersive", "Disperse"),
    ),
    "speed",
)
PALETTE_MUSIC = PaletteEffect(
    4,
    "music",
    "Music",
    (
        PaletteSubstyle(8, "rhythm", "Rhythm"),
        PaletteSubstyle(6, "spectrum", "Spectrum"),
        PaletteSubstyle(7, "rolling", "Rolling"),
    ),
    "sensitivity",
)
PALETTE_STREAM = PaletteEffect(8, "stream", "Chasing", _DIRECTION_STYLES, "speed")
PALETTE_FLOW = PaletteEffect(9, "flow", "Rainbow", _DIRECTION_STYLES, "speed")
PALETTE_CHASE = PaletteEffect(10, "chase", "Crossing", (PaletteSubstyle(0, "default", "Default"),), "speed")


@dataclass(frozen=True)
class PaletteDesign:
    """A palette effect in the lamp's own format."""

    pairs: tuple[tuple[int, int], ...]  # the family and style of each effect
    palette: tuple[Rgb, ...]
    body: bytes


SAME_FAMILIES: Final = "the same"  # combined effects offer what a single one does


@dataclass(frozen=True)
class PaletteSpec:
    families: tuple[PaletteFamily, ...]
    combined_speed_min: int = field(kw_only=True)
    combined_speed_max: int = field(kw_only=True)
    default_colours: tuple[Rgb, ...] = field(kw_only=True)
    combined_families: tuple[PaletteFamily, ...] | Literal["the same"] = field(kw_only=True)  # for combined effects
    combined_names: tuple[str, ...] = ()  # the part each combined effect plays on, where that is what they are for
    combined_max: int = field(kw_only=True)  # how many effects one design can combine
    encode: Callable[[Mapping[str, Any], Sequence[Any]], PaletteDesign] | None = None  # saved content and its effects
    templates: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)  # Studio's starting points, by template ID
    own_subtype: int | None = None  # what a body the lamp builds itself travels as
    start_effect: int = field(kw_only=True)  # the effect a new design takes
    combined_start: int | None = None  # the effect each named part takes, where parts are named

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
            max(by_code[code].palette_min, option.palette_min or 0)
            for code, chosen in pairs
            for option in by_code[code].substyles
            if option.code == chosen
        )
        return minimum, min(by_code[code].palette_max for code, _ in pairs)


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
        or any(
            style.palette_min is not None and not 1 <= style.palette_min <= family.palette_max
            for style in family.substyles
        )
        or not isinstance(family.supports_multi, bool)
        for family in families
    ):
        raise ValueError("palette families need valid records and byte codes")
    builds_bodies = palette.encode is not None or any(isinstance(family, OwnPaletteFamily) for family in families)
    if builds_bodies and palette.own_subtype is None:
        raise ValueError("this lamp does not say what its own palette body travels as")
    if len({family.code for family in families}) != len(families):
        raise ValueError("palette family codes must be unique")
    if palette.start_effect not in {family.code for family in families}:
        raise ValueError("the starting palette effect is not offered")
    combined = families if palette.combined_families == SAME_FAMILIES else palette.combined_families
    parts = {family.code for family in combined} if palette.combined_names else {None}
    if palette.combined_start not in parts:
        raise ValueError("named parts, and no others, state an offered starting effect")
    return palette
