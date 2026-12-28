"""Palette effects for the matrix."""

from ..vocab import PaletteFamily, PaletteSpec, PaletteSubstyle

_DEFAULT = (PaletteSubstyle(0, "default", "Default"),)

_VERTICAL = (PaletteSubstyle(13, "up", "1"), PaletteSubstyle(14, "down", "2"))

PALETTE = PaletteSpec(
    families=(
        PaletteFamily(5, "breath", "Breathe", _DEFAULT, supports_multi=False),
        PaletteFamily(0, "gradual", "Gradient", _DEFAULT, supports_multi=False, palette_min=2),
        PaletteFamily(15, "fire", "Fire", _DEFAULT, supports_multi=False),
        PaletteFamily(9, "stream", "Rainbow", _DEFAULT, supports_multi=False, palette_min=2, speed_min=0),
        PaletteFamily(14, "fantasy", "Dream", _VERTICAL, supports_multi=False, speed_min=0),
        PaletteFamily(
            82,
            "colour_wall",
            "Graffiti",
            (*_VERTICAL, PaletteSubstyle(57, "two_way", "3"), PaletteSubstyle(58, "random", "4")),
            supports_multi=False,
            speed_min=0,
        ),
        PaletteFamily(83, "shimmer", "Gleam", _DEFAULT, supports_multi=False),
    )
)
