"""Palette effects for the bar."""

from ..vocab import MUSIC_PALETTE, PaletteFamily, PaletteSpec, PaletteSubstyle

_DEFAULT = (PaletteSubstyle(0, "default", "Default"),)

_FADE = PaletteFamily(0, "fade", "Gradient", _DEFAULT, palette_max=8, supports_multi=True, palette_min=1)

_JUMPING = PaletteFamily(1, "jumping", "Jumping", _DEFAULT, palette_max=8, supports_multi=True, palette_min=1)

_BREATHE = PaletteFamily(5, "breathe", "Breathe", _DEFAULT, palette_max=8, supports_multi=True, palette_min=1)

_REST = (
    PaletteFamily(2, "blinking", "Twinkle", _DEFAULT, palette_max=8, supports_multi=True, palette_min=1),
    PaletteFamily(13, "aurora", "Aurora", _DEFAULT, palette_max=8, supports_multi=True, palette_min=1),
    PaletteFamily(11, "snow", "Snow Flake", _DEFAULT, palette_max=8, supports_multi=True, palette_min=1),
    PaletteFamily(8, "stream", "Chasing", _DEFAULT, palette_max=8, supports_multi=True, palette_min=1),
    PaletteFamily(10, "chase", "Crossing", _DEFAULT, palette_max=8, supports_multi=True, palette_min=1),
    PaletteFamily(9, "flow", "Rainbow", _DEFAULT, palette_max=8, supports_multi=True, palette_min=1),
)

PALETTE = PaletteSpec(
    families=(_FADE, _JUMPING, _BREATHE, *_REST),
    combined_speed_min=1,
    basic_speed_min=1,
    combined_max=4,
    default_colours=MUSIC_PALETTE,
)
