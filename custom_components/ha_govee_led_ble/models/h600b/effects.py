"""The bulb's palette effects."""

from ..vocab import PaletteFamily, PaletteSpec, PaletteSubstyle

_WHOLE = (PaletteSubstyle(0, "whole", "Whole light"),)

PALETTE = PaletteSpec(
    families=(
        PaletteFamily(0, "fade", "Fade", _WHOLE),
        PaletteFamily(1, "jumping", "Jumping", _WHOLE),
        PaletteFamily(2, "blinking", "Blinking", _WHOLE),
        PaletteFamily(5, "breathe", "Breathe", _WHOLE),
    ),
    basic_speed_min=0,
)
