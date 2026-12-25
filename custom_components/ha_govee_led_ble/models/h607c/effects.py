"""Palette effects for the whole lamp and its sections."""

from ..vocab import PaletteFamily, PaletteSpec, PaletteSubstyle

_DEFAULT = (PaletteSubstyle(0, "default", "Default"),)

_VARIANTS = (PaletteSubstyle(89, "first", "1"), PaletteSubstyle(88, "second", "2"))

_STREAM = (PaletteSubstyle(13, "first", "1"), PaletteSubstyle(14, "second", "2"))

_LAVA = PaletteFamily(114, "lava", "Lava", _DEFAULT, palette_min=3)

_WALL = PaletteFamily(109, "colour_wall", "Colour Wall", _DEFAULT, palette_min=2)

_GLOW = PaletteFamily(110, "glow", "Glow", _DEFAULT, secondary_bounds=(1, 1))

_CHASE = PaletteFamily(111, "chase", "Chase", _DEFAULT, palette_min=2)

PALETTE = PaletteSpec(
    families=(
        PaletteFamily(106, "fade", "Fade", _VARIANTS, palette_min=2),
        PaletteFamily(107, "breathe", "Breathe", _VARIANTS, palette_min=2),
        PaletteFamily(108, "stream", "Stream", _STREAM, palette_min=2),
        _LAVA,
        _WALL,
        PaletteFamily(112, "shock", "Shock", _VARIANTS, supports_multi=False),
        _GLOW,
        PaletteFamily(
            113,
            "drip",
            "Drip",
            _DEFAULT,
            supports_multi=False,
            palette_min=2,
            secondary_bounds=(2, 8),
            fixed_speed=50,
        ),
        _CHASE,
    ),
    combined_speed_min=1,
    section_families=(
        PaletteFamily(106, "fade", "Fade", (PaletteSubstyle(89, "initial", "Initial"), *_DEFAULT), palette_min=2),
        PaletteFamily(107, "breathe", "Breathe", _DEFAULT, palette_min=2),
        PaletteFamily(
            108,
            "stream",
            "Stream",
            (*_STREAM, PaletteSubstyle(108, "third", "3"), PaletteSubstyle(107, "fourth", "4")),
            palette_min=2,
        ),
        _LAVA,
        _WALL,
        _GLOW,
        _CHASE,
    ),
)
