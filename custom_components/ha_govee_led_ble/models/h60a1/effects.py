"""Palette effects for the whole light."""

from ..vocab import (
    PALETTE_BLINKING,
    PALETTE_CHASE,
    PALETTE_FADE,
    PALETTE_FLOW,
    PALETTE_JUMPING,
    PALETTE_MARQUEE,
    PALETTE_STREAM,
    PaletteSpec,
    PaletteSubstyle,
    replace,
)

_WHOLE = PaletteSubstyle(0, "whole", "Whole light")

PALETTE = PaletteSpec(
    families=(
        replace(PALETTE_FADE, substyles=(_WHOLE, *PALETTE_FADE.substyles[1:])),
        replace(PALETTE_JUMPING, substyles=(_WHOLE, *PALETTE_JUMPING.substyles[1:])),
        replace(PALETTE_BLINKING, substyles=(_WHOLE, *PALETTE_BLINKING.substyles[1:])),
        PALETTE_MARQUEE,
        PALETTE_STREAM,
        PALETTE_FLOW,
        replace(PALETTE_CHASE, palette_max=8),
    ),
    basic_speed_min=0,
)
