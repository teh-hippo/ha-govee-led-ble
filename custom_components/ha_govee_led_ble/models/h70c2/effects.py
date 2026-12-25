"""Palette effects for the string."""

from ..vocab import STANDARD_PALETTE, PaletteFamily, PaletteSubstyle, replace

PALETTE = replace(STANDARD_PALETTE, basic_speed_min=0)

EXTENDED_PALETTE = replace(
    PALETTE,
    families=(
        *STANDARD_PALETTE.families,
        PaletteFamily(
            138,
            "stacking",
            "Stacking",
            (
                PaletteSubstyle(9, "clockwise", "Clockwise"),
                PaletteSubstyle(10, "counter_clockwise", "Counterclockwise"),
            ),
            supports_multi=False,
            speed_min=1,
        ),
        PaletteFamily(
            139,
            "colorful",
            "Colorful",
            (
                PaletteSubstyle(9, "clockwise", "Clockwise"),
                PaletteSubstyle(10, "counter_clockwise", "Counterclockwise"),
            ),
            supports_multi=False,
            speed_min=1,
        ),
        PaletteFamily(
            140,
            "strike",
            "Strike",
            (PaletteSubstyle(0, "default", "Default"),),
            supports_multi=False,
            layout="strike",
            tail=(20, 80),
        ),
    ),
)
