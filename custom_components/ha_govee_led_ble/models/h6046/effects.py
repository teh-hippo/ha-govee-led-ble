"""Palette effects for the bars."""

from ..vocab import PaletteFamily, PaletteSpec, PaletteSubstyle

_DEFAULT = (PaletteSubstyle(0, "default", "Default"),)

_FADE = PaletteFamily(0, "fade", "Fade", _DEFAULT)

_JUMPING = PaletteFamily(1, "jumping", "Jumping", _DEFAULT)

_BREATHE = PaletteFamily(5, "breathe", "Breathe", _DEFAULT)

_REST = (
    PaletteFamily(2, "blinking", "Blinking", _DEFAULT),
    PaletteFamily(13, "aurora", "Aurora", _DEFAULT),
    PaletteFamily(11, "snow", "Snow", _DEFAULT),
    PaletteFamily(8, "stream", "Stream", _DEFAULT),
    PaletteFamily(10, "chase", "Chase", _DEFAULT),
    PaletteFamily(9, "flow", "Flow", _DEFAULT),
)

PALETTE = PaletteSpec(
    families=(_FADE, _JUMPING, _BREATHE, *_REST),
    combined_speed_min=1,
)
