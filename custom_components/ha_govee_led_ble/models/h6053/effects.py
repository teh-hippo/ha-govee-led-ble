"""Palette effects for the bars."""

from ..vocab import PaletteFamily, PaletteSpec, PaletteSubstyle

PALETTE = PaletteSpec(
    families=(
        PaletteFamily(0, "fade", "Fade", (PaletteSubstyle(0, "default", "Default"),)),
        PaletteFamily(1, "jumping", "Jumping", (PaletteSubstyle(0, "default", "Default"),)),
        PaletteFamily(2, "blinking", "Blinking", (PaletteSubstyle(0, "default", "Default"),)),
        PaletteFamily(5, "breathe", "Breathe", (PaletteSubstyle(0, "default", "Default"),)),
        PaletteFamily(8, "stream", "Stream", (PaletteSubstyle(0, "default", "Default"),)),
        PaletteFamily(9, "flow", "Flow", (PaletteSubstyle(0, "default", "Default"),)),
        PaletteFamily(10, "chase", "Chase", (PaletteSubstyle(0, "default", "Default"),)),
        PaletteFamily(11, "snow", "Snow", (PaletteSubstyle(0, "default", "Default"),)),
        PaletteFamily(13, "aurora", "Aurora", (PaletteSubstyle(0, "default", "Default"),)),
    ),
    combined_speed_min=1,
)
