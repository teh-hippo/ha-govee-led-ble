"""Palette effects for the backlight."""

from ..vocab import BLUE, GREEN, MUSIC_PALETTE, RED, PaletteFamily, PaletteSpec, PaletteSubstyle

_WHOLE = PaletteSubstyle(0, "whole", "Whole")

_CYCLE = PaletteSubstyle(2, "cycle", "Cycle")

_SECTIONS = (_WHOLE, PaletteSubstyle(1, "sections", "Subsection"), _CYCLE)

_DIRECTIONS = (
    PaletteSubstyle(9, "clockwise", "Clockwise"),
    PaletteSubstyle(10, "counter_clockwise", "Counterclockwise"),
)

_MARQUEE = (
    PaletteSubstyle(3, "all", "Straight"),
    PaletteSubstyle(4, "gathered", "Gather"),
    PaletteSubstyle(5, "dispersive", "Disperse"),
)

PALETTE = PaletteSpec(
    families=(
        PaletteFamily(
            0,
            "fade",
            "Fade",
            _SECTIONS,
            palette_max=8,
            supports_multi=True,
            palette_min=1,
            speed_default=50,
            rate="speed",
        ),
        PaletteFamily(
            1,
            "jumping",
            "Jumping",
            (_WHOLE, _CYCLE),
            palette_max=8,
            supports_multi=True,
            palette_min=1,
            speed_default=50,
            rate="speed",
        ),
        PaletteFamily(
            2,
            "blinking",
            "Twinkle",
            _SECTIONS,
            palette_max=8,
            supports_multi=True,
            palette_min=1,
            speed_default=50,
            rate="speed",
        ),
        PaletteFamily(
            3,
            "marquee",
            "Marquee",
            _MARQUEE,
            palette_max=8,
            supports_multi=True,
            palette_min=1,
            speed_default=50,
            rate="speed",
        ),
        PaletteFamily(
            8,
            "stream",
            "Chasing",
            _DIRECTIONS,
            palette_max=8,
            supports_multi=True,
            palette_min=1,
            speed_default=50,
            rate="speed",
        ),
        PaletteFamily(
            9,
            "flow",
            "Rainbow",
            _DIRECTIONS,
            palette_max=8,
            supports_multi=True,
            palette_min=1,
            speed_default=50,
            rate="speed",
        ),
        PaletteFamily(
            10,
            "chase",
            "Crossing",
            (PaletteSubstyle(0, "default", "Default"),),
            palette_max=3,
            supports_multi=False,
            speed_default=100,
            colours_default=(RED, GREEN, BLUE),
            palette_min=1,
            rate="speed",
        ),
        PaletteFamily(
            37,
            "padding",
            "Padding",
            (PaletteSubstyle(0, "padding", "Padding"),),
            supports_multi=False,
            palette_max=8,
            palette_min=1,
            speed_default=50,
            rate="speed",
        ),
        PaletteFamily(
            38,
            "battle",
            "Battle",
            (PaletteSubstyle(0, "battle1", "Battle1"), PaletteSubstyle(1, "battle2", "Battle2")),
            supports_multi=False,
            palette_max=8,
            palette_min=1,
            speed_default=50,
            rate="speed",
        ),
        PaletteFamily(
            39,
            "flexing",
            "Flexing",
            (PaletteSubstyle(0, "flexing", "Flexing"),),
            supports_multi=False,
            palette_max=8,
            palette_min=1,
            speed_default=50,
            rate="speed",
        ),
        PaletteFamily(
            40,
            "smudge",
            "Smudge",
            (PaletteSubstyle(0, "smudge1", "Smudge1"), PaletteSubstyle(1, "smudge2", "Smudge2")),
            supports_multi=False,
            palette_max=8,
            palette_min=1,
            speed_default=50,
            rate="speed",
        ),
    ),
    combined_speed_min=1,
    basic_speed_min=1,
    combined_max=4,
    default_colours=MUSIC_PALETTE,
)
