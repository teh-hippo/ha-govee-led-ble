"""Palette effects for the floor lamp."""

from ..vocab import MUSIC_PALETTE, PaletteFamily, PaletteSpec, PaletteSubstyle

PALETTE = PaletteSpec(
    families=(
        PaletteFamily(
            0,
            "fade",
            "Gradient",
            (PaletteSubstyle(1, "1", "Gradient 1"), PaletteSubstyle(0, "2", "Gradient 2")),
            palette_max=8,
            supports_multi=True,
        ),
        PaletteFamily(
            5,
            "breathe",
            "Breathe",
            (
                PaletteSubstyle(1, "1", "Breathe 1"),
                PaletteSubstyle(0, "2", "Breathe 2"),
                PaletteSubstyle(2, "3", "Breathe 3"),
            ),
            palette_max=8,
            supports_multi=True,
        ),
        PaletteFamily(
            1,
            "jumping",
            "Jumping",
            (PaletteSubstyle(2, "1", "Jumping 1"), PaletteSubstyle(0, "2", "Jumping 2")),
            palette_max=8,
            supports_multi=True,
        ),
        PaletteFamily(
            24,
            "accumulation",
            "Stacking",
            (PaletteSubstyle(0, "default", "Default"),),
            palette_max=8,
            supports_multi=True,
        ),
        PaletteFamily(
            10, "chase", "Crossing", (PaletteSubstyle(0, "default", "Default"),), palette_max=8, supports_multi=True
        ),
        PaletteFamily(
            9,
            "stream",
            "Rainbow",
            (PaletteSubstyle(13, "1", "Rainbow 1"), PaletteSubstyle(14, "2", "Rainbow 2")),
            palette_max=8,
            supports_multi=True,
        ),
        PaletteFamily(
            25, "jet", "Vibrate", (PaletteSubstyle(0, "default", "Default"),), palette_max=8, supports_multi=True
        ),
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
            palette_max=8,
        ),
    ),
    basic_speed_min=0,
    combined_speed_min=0,
    combined_max=4,
    default_colours=MUSIC_PALETTE,
)
