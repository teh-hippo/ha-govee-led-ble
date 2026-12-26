"""Shared model data for paint and palette authoring."""

from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Any, ClassVar, Literal

from ..protocol.writers import effect_bodies
from .music import MUSIC_PALETTE, Rgb

_FAMILY_CODE_MAX = 0xFF
_PALETTE_WIRE_MAX = {"standard": 255 // 3, "strike": 24 // 3, "own": 8}


@dataclass(frozen=True)
class PaintStyle:
    code: int
    key: str
    label: str


STANDARD_PAINT_STYLES = (
    PaintStyle(2, "cycle", "Cycle"),
    PaintStyle(9, "clockwise", "Clockwise"),
    PaintStyle(10, "counter_clockwise", "Counterclockwise"),
    PaintStyle(15, "twinkle", "Twinkle"),
    PaintStyle(19, "gradient", "Gradient"),
    PaintStyle(20, "breathe", "Breathe"),
)


@dataclass(frozen=True)
class PaintSpec:
    addressing: Literal["segments", "lights"] = "segments"
    wire_indices: tuple[int, ...] = ()
    background: Rgb = (0, 0, 0)
    styles: tuple[PaintStyle, ...] = STANDARD_PAINT_STYLES
    default_style: str = "clockwise"
    default_speed: int = 50
    default_brightness: int = 100
    # The lamp's own upload: effect, speed, brightness, background, then each colour with its positions.
    body: Callable[[int, int, int, Rgb, tuple[tuple[Rgb, tuple[int, ...]], ...]], bytes] | None = None


PHYSICAL_IC_PAINT = PaintSpec(addressing="lights", background=(255, 255, 255))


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
    supports_multi: bool | None = True
    layout: Literal["standard", "strike", "own"] = "standard"
    tail: tuple[int, ...] = ()
    palette_min: int = 1
    secondary_bounds: tuple[int, int] | None = None
    fixed_speed: int | None = None
    secondary_default: Rgb | None = None
    speed_min: int | None = None
    _multi_gated: bool = field(init=False, repr=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "_multi_gated", self.supports_multi is None)


@dataclass(frozen=True, kw_only=True)
class OwnPaletteFamily(PaletteFamily, ABC):
    """A palette effect whose settings and body are the lamp's own."""

    layout: Literal["standard", "strike", "own"] = "own"
    controls: ClassVar[frozenset[str]] = frozenset()  # content settings beyond the shared ones

    @abstractmethod
    def body(self, variant: int, speed: int, palette: tuple[Rgb, ...], content: Mapping[str, Any]) -> bytes:
        """The upload body for saved content, refusing settings the effect does not have."""

    @abstractmethod
    def studio(self) -> dict[str, Any]:
        """The controls and defaults Studio shows."""


class _GatedPaletteFamily(PaletteFamily):
    # dataclasses.replace preserves this type and its original gated policy.
    def __post_init__(self) -> None:
        object.__setattr__(self, "_multi_gated", True)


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

    pairs: tuple[tuple[int, int], ...]  # the family and variant of each effect
    palette: tuple[Rgb, ...]
    body: bytes


@dataclass(frozen=True)
class PaletteSpec:
    families: tuple[PaletteFamily, ...]
    basic_speed_min: int = 1
    combined_speed_min: int = 0
    default_colours: tuple[Rgb, ...] = MUSIC_PALETTE
    multi_families: frozenset[int] | None = None
    combined_families: tuple[PaletteFamily, ...] = ()  # offered when effects are combined; none: the same ones
    combined_max: int = 4
    encode: Callable[[Mapping[str, Any], Sequence[Any]], PaletteDesign] | None = None  # saved content and its effects
    templates: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)  # Studio's starting points, by template ID
    own_subtype: int = effect_bodies.Subtype.native_layers

    def minimum_speed(self, family: PaletteFamily) -> int:
        if family.speed_min is not None:
            return family.speed_min
        return 0 if family.layout == "own" else self.basic_speed_min

    def colour_bounds(self, pairs: tuple[tuple[int, int], ...]) -> tuple[int, int]:
        by_code = {family.code: family for family in self.families}
        if not pairs or any(
            type(code) is not int
            or type(variant) is not int
            or code not in by_code
            or all(style.code != variant for style in by_code[code].substyles)
            for code, variant in pairs
        ):
            raise ValueError("palette needs known effect families and variants")
        minimum = max(
            max(by_code[code].palette_min, style.palette_min)
            for code, variant in pairs
            for style in by_code[code].substyles
            if style.code == variant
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
WHOLE_LIGHT_PALETTE = PaletteSpec(
    families=(
        *WHOLE_BASIC_FAMILIES,
        PaletteFamily(5, "breathe", "Breathe", (PaletteSubstyle(0, "whole", "Whole light"),)),
    ),
    basic_speed_min=0,
)

FLOOR_LAMP_PALETTE = PaletteSpec(
    families=(
        PaletteFamily(0, "fade", "Fade", (PaletteSubstyle(1, "1", "Fade 1"), PaletteSubstyle(0, "2", "Fade 2"))),
        PaletteFamily(
            5,
            "breathe",
            "Breathe",
            (
                PaletteSubstyle(1, "1", "Breathe 1"),
                PaletteSubstyle(0, "2", "Breathe 2"),
                PaletteSubstyle(2, "3", "Breathe 3"),
            ),
        ),
        PaletteFamily(
            1,
            "jumping",
            "Jumping",
            (PaletteSubstyle(2, "1", "Jumping 1"), PaletteSubstyle(0, "2", "Jumping 2")),
        ),
        PaletteFamily(24, "accumulation", "Accumulation", (PaletteSubstyle(0, "default", "Default"),)),
        PaletteFamily(10, "chase", "Chase", (PaletteSubstyle(0, "default", "Default"),)),
        PaletteFamily(
            9,
            "stream",
            "Stream",
            (PaletteSubstyle(13, "1", "Stream 1"), PaletteSubstyle(14, "2", "Stream 2")),
        ),
        PaletteFamily(25, "jet", "Jet", (PaletteSubstyle(0, "default", "Default"),)),
        PaletteFamily(
            4,
            "music",
            "Music",
            (
                PaletteSubstyle(8, "1", "Music 1"),
                PaletteSubstyle(17, "2", "Music 2"),
                PaletteSubstyle(18, "3", "Music 3"),
                PaletteSubstyle(11, "4", "Music 4"),
                PaletteSubstyle(16, "5", "Music 5"),
            ),
            supports_multi=False,
        ),
    ),
    basic_speed_min=0,
    combined_speed_min=0,
)
EARLY_STRIP_PALETTE = PaletteSpec(
    families=(PALETTE_FADE, PALETTE_JUMPING, PALETTE_BLINKING, PALETTE_MARQUEE, PALETTE_MUSIC)
)
EARLY_STRIP_FOUR_COLOURS = PaletteSpec(
    families=tuple(replace(family, palette_max=4) for family in EARLY_STRIP_PALETTE.families),
    default_colours=MUSIC_PALETTE[:4],
)

# Backlights fix the rate of the Music effect.
BACKLIGHT_PALETTE = replace(
    STANDARD_PALETTE,
    combined_speed_min=1,
    families=tuple(
        replace(family, fixed_speed=50) if family is PALETTE_MUSIC else family for family in STANDARD_PALETTE.families
    ),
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
        or not 1 <= family.palette_min <= family.palette_max <= _PALETTE_WIRE_MAX.get(family.layout, 0)
        or any(not 1 <= style.palette_min <= family.palette_max for style in family.substyles)
        or (family.supports_multi is not None and not isinstance(family.supports_multi, bool))
        for family in families
    ):
        raise ValueError("palette families need valid records and byte codes")
    by_code = {family.code: family for family in families}
    if len(by_code) != len(families):
        raise ValueError("palette family codes must be unique")
    admitted = palette.multi_families
    if admitted is None:
        if any(family._multi_gated for family in families):
            raise ValueError("gated palette families need multi_families")
        return palette
    if not isinstance(admitted, frozenset) or any(
        not isinstance(code, int) or isinstance(code, bool) or not 0 <= code <= _FAMILY_CODE_MAX for code in admitted
    ):
        raise ValueError("palette multi_families must contain integer byte codes")
    unknown = admitted - by_code.keys()
    if unknown:
        raise ValueError(f"palette multi_families targets absent family {min(unknown)}")
    if any(by_code[code].supports_multi is False and not by_code[code]._multi_gated for code in admitted):
        raise ValueError("palette multi_families cannot admit fixed false families")
    resolved = tuple(
        _GatedPaletteFamily(
            family.code,
            family.key,
            family.label,
            family.substyles,
            family.palette_max,
            family.code in admitted,
            family.layout,
            family.tail,
            family.palette_min,
        )
        if family._multi_gated
        else family
        for family in families
    )
    return palette if resolved == families else replace(palette, families=resolved)
