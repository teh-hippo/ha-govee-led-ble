"""Palette effects for the whole light."""

from ..vocab import PaletteFamily, PaletteSpec, PaletteSubstyle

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
        PaletteFamily(10, "chase", "Crossing", (PaletteSubstyle(0, "default", "Default"),), supports_multi=False),
    ),
    basic_speed_min=0,
)
