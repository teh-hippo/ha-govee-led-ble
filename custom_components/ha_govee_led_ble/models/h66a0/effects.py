"""Palette effects for the backlight."""

from ..vocab import BLUE, GREEN, RED, PaletteFamily, PaletteSpec, PaletteSubstyle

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
        PaletteFamily(0, "fade", "Fade", _SECTIONS),
        PaletteFamily(1, "jumping", "Jumping", (_WHOLE, _CYCLE)),
        PaletteFamily(2, "blinking", "Twinkle", _SECTIONS),
        PaletteFamily(3, "marquee", "Marquee", _MARQUEE),
        PaletteFamily(8, "stream", "Chasing", _DIRECTIONS),
        PaletteFamily(9, "flow", "Rainbow", _DIRECTIONS),
        PaletteFamily(
            10,
            "chase",
            "Crossing",
            (PaletteSubstyle(0, "default", "Default"),),
            palette_max=3,
            supports_multi=False,
            speed_default=100,
            colours_default=(RED, GREEN, BLUE),
        ),
        PaletteFamily(37, "padding", "Padding", (PaletteSubstyle(0, "padding", "Padding"),), supports_multi=False),
        PaletteFamily(
            38,
            "battle",
            "Battle",
            (PaletteSubstyle(0, "battle1", "Battle1"), PaletteSubstyle(1, "battle2", "Battle2")),
            supports_multi=False,
        ),
        PaletteFamily(39, "flexing", "Flexing", (PaletteSubstyle(0, "flexing", "Flexing"),), supports_multi=False),
        PaletteFamily(
            40,
            "smudge",
            "Smudge",
            (PaletteSubstyle(0, "smudge1", "Smudge1"), PaletteSubstyle(1, "smudge2", "Smudge2")),
            supports_multi=False,
        ),
    ),
    combined_speed_min=1,
)
