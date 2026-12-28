"""Palette effects for the bars."""

from ..vocab import MUSIC_PALETTE, PaletteFamily, PaletteSpec, PaletteSubstyle

PALETTE = PaletteSpec(
    families=(
        PaletteFamily(
            0, "fade", "Fade", (PaletteSubstyle(0, "default", "Default"),), palette_max=8, supports_multi=True
        ),
        PaletteFamily(
            1, "jumping", "Jumping", (PaletteSubstyle(0, "default", "Default"),), palette_max=8, supports_multi=True
        ),
        PaletteFamily(
            2, "blinking", "Twinkle", (PaletteSubstyle(0, "default", "Default"),), palette_max=8, supports_multi=True
        ),
        PaletteFamily(
            5, "breathe", "Breathe", (PaletteSubstyle(0, "default", "Default"),), palette_max=8, supports_multi=True
        ),
        PaletteFamily(
            8, "stream", "Chasing", (PaletteSubstyle(0, "default", "Default"),), palette_max=8, supports_multi=True
        ),
        PaletteFamily(
            9, "flow", "Rainbow", (PaletteSubstyle(0, "default", "Default"),), palette_max=8, supports_multi=True
        ),
        PaletteFamily(
            10, "chase", "Crossing", (PaletteSubstyle(0, "default", "Default"),), palette_max=8, supports_multi=True
        ),
        PaletteFamily(
            11, "snow", "Snow Flake", (PaletteSubstyle(0, "default", "Default"),), palette_max=8, supports_multi=True
        ),
        PaletteFamily(
            13, "aurora", "Aurora", (PaletteSubstyle(0, "default", "Default"),), palette_max=8, supports_multi=True
        ),
    ),
    combined_speed_min=1,
    basic_speed_min=1,
    combined_max=4,
    default_colours=MUSIC_PALETTE,
)
