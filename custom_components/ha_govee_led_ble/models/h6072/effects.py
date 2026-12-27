"""Palette effects for the floor lamp."""

from ..vocab import PaletteFamily, PaletteSpec, PaletteSubstyle

PALETTE = PaletteSpec(
    families=(
        PaletteFamily(0, "fade", "Fade", (PaletteSubstyle(1, "1", "Fade 1"), PaletteSubstyle(0, "2", "Fade 2"))),
        PaletteFamily(
            5,
            "breathe",
            "Breathe",
            (
                PaletteSubstyle(1, "1", "Breathe 1"),
                PaletteSubstyle(0, "2", "Breathe 2"),
                PaletteSubstyle(2, "3", "Breathe 3"),
            ),
        ),
        PaletteFamily(
            1,
            "jumping",
            "Jumping",
            (PaletteSubstyle(2, "1", "Jumping 1"), PaletteSubstyle(0, "2", "Jumping 2")),
        ),
        PaletteFamily(24, "accumulation", "Accumulation", (PaletteSubstyle(0, "default", "Default"),)),
        PaletteFamily(10, "chase", "Chase", (PaletteSubstyle(0, "default", "Default"),)),
        PaletteFamily(
            9,
            "stream",
            "Stream",
            (PaletteSubstyle(13, "1", "Stream 1"), PaletteSubstyle(14, "2", "Stream 2")),
        ),
        PaletteFamily(25, "jet", "Jet", (PaletteSubstyle(0, "default", "Default"),)),
        PaletteFamily(
            4,
            "music",
            "Music",
            (
                PaletteSubstyle(8, "1", "Music 1"),
                PaletteSubstyle(17, "2", "Music 2"),
                PaletteSubstyle(18, "3", "Music 3"),
                PaletteSubstyle(11, "4", "Music 4"),
                PaletteSubstyle(16, "5", "Music 5"),
            ),
            supports_multi=False,
        ),
    ),
    basic_speed_min=0,
    combined_speed_min=0,
)
