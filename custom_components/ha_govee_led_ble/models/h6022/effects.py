"""Palette effects for the matrix."""

from ..vocab import MUSIC_PALETTE, PaletteFamily, PaletteSpec, PaletteSubstyle

_DEFAULT = (PaletteSubstyle(0, "default", "Default"),)

_VERTICAL = (PaletteSubstyle(13, "up", "1"), PaletteSubstyle(14, "down", "2"))

PALETTE = PaletteSpec(
    families=(
        PaletteFamily(5, "breath", "Breathe", _DEFAULT, supports_multi=False, palette_max=8, palette_min=1),
        PaletteFamily(0, "gradual", "Gradient", _DEFAULT, supports_multi=False, palette_min=2, palette_max=8),
        PaletteFamily(15, "fire", "Fire", _DEFAULT, supports_multi=False, palette_max=8, palette_min=1),
        PaletteFamily(
            9, "stream", "Rainbow", _DEFAULT, supports_multi=False, palette_min=2, speed_min=0, palette_max=8
        ),
        PaletteFamily(
            14, "fantasy", "Dream", _VERTICAL, supports_multi=False, speed_min=0, palette_max=8, palette_min=1
        ),
        PaletteFamily(
            82,
            "colour_wall",
            "Graffiti",
            (*_VERTICAL, PaletteSubstyle(57, "two_way", "3"), PaletteSubstyle(58, "random", "4")),
            supports_multi=False,
            speed_min=0,
            palette_max=8,
            palette_min=1,
        ),
        PaletteFamily(83, "shimmer", "Gleam", _DEFAULT, supports_multi=False, palette_max=8, palette_min=1),
    ),
    basic_speed_min=1,
    combined_speed_min=0,
    combined_max=4,
    default_colours=MUSIC_PALETTE,
)
