"""Palette effects for the matrix."""

from ..vocab import PaletteFamily, PaletteSpec, PaletteSubstyle

_DEFAULT = (PaletteSubstyle(0, "default", "Default"),)

_VERTICAL = (PaletteSubstyle(13, "up", "Up"), PaletteSubstyle(14, "down", "Down"))

PALETTE = PaletteSpec(
    families=(
        PaletteFamily(5, "breath", "Breath", _DEFAULT, supports_multi=False),
        PaletteFamily(0, "gradual", "Gradual", _DEFAULT, supports_multi=False, palette_min=2),
        PaletteFamily(15, "fire", "Fire", _DEFAULT, supports_multi=False),
        PaletteFamily(9, "stream", "Stream", _DEFAULT, supports_multi=False, palette_min=2, speed_min=0),
        PaletteFamily(14, "fantasy", "Fantasy", _VERTICAL, supports_multi=False, speed_min=0),
        PaletteFamily(
            82,
            "colour_wall",
            "Colour wall",
            (*_VERTICAL, PaletteSubstyle(57, "two_way", "Two-way"), PaletteSubstyle(58, "random", "Random")),
            supports_multi=False,
            speed_min=0,
        ),
        PaletteFamily(83, "shimmer", "Shimmer", _DEFAULT, supports_multi=False),
    )
)
