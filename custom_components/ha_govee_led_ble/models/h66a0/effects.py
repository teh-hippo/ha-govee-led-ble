"""Palette effects for the backlight."""

from ..vocab import (
    PALETTE_BLINKING,
    PALETTE_CHASE,
    PALETTE_FADE,
    PALETTE_FLOW,
    PALETTE_JUMPING,
    PALETTE_MARQUEE,
    PALETTE_STREAM,
    PaletteFamily,
    PaletteSpec,
    PaletteSubstyle,
)

_FIRST = PaletteSubstyle(0, "first", "First")

_SECOND = PaletteSubstyle(1, "second", "Second")

PALETTE = PaletteSpec(
    families=(
        PALETTE_FADE,
        PALETTE_JUMPING,
        PALETTE_BLINKING,
        PALETTE_MARQUEE,
        PALETTE_STREAM,
        PALETTE_FLOW,
        PALETTE_CHASE,
        PaletteFamily(37, "fill", "Fill", (_FIRST,), supports_multi=False),
        PaletteFamily(38, "confrontation", "Confrontation", (_FIRST, _SECOND), supports_multi=False),
        PaletteFamily(39, "stretch", "Stretch", (_FIRST,), supports_multi=False),
        PaletteFamily(40, "halo", "Halo", (_FIRST, _SECOND), supports_multi=False),
    ),
    combined_speed_min=1,
)
