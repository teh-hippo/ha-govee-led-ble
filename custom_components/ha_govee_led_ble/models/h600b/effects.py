"""The bulb's palette effects."""

from ..vocab import MUSIC_PALETTE, PaletteFamily, PaletteSpec, PaletteSubstyle

_WHOLE = (PaletteSubstyle(0, "whole", "Whole"),)

PALETTE = PaletteSpec(
    families=(
        PaletteFamily(
            0,
            "fade",
            "Gradient",
            _WHOLE,
            palette_max=8,
            supports_multi=True,
            palette_min=1,
            speed_default=50,
            rate="speed",
        ),
        PaletteFamily(
            1,
            "jumping",
            "Jumping",
            _WHOLE,
            palette_max=8,
            supports_multi=True,
            palette_min=1,
            speed_default=50,
            rate="speed",
        ),
        PaletteFamily(
            2,
            "blinking",
            "Twinkle",
            _WHOLE,
            palette_max=8,
            supports_multi=True,
            palette_min=1,
            speed_default=50,
            rate="speed",
        ),
        PaletteFamily(
            5,
            "breathe",
            "Breathe",
            _WHOLE,
            palette_max=8,
            supports_multi=True,
            palette_min=1,
            speed_default=50,
            rate="speed",
        ),
    ),
    basic_speed_min=0,
    combined_speed_min=0,
    combined_max=4,
    default_colours=MUSIC_PALETTE,
)
