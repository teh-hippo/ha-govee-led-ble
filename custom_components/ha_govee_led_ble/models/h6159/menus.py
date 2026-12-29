"""The strip's music and palette menus."""

from .. import music_labels
from ..vocab import MUSIC_PALETTE, MusicCode, MusicMode, MusicPreset, PaletteFamily, PaletteSpec, PaletteSubstyle

DYNAMIC_AND_SOFT: tuple[MusicMode, ...] = (
    MusicMode(
        "dynamic",
        MusicCode.dynamic,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label=music_labels.DYNAMIC,
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "soft",
        MusicCode.soft,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label=music_labels.SOFT,
        default_calm=False,
        sensitivity_alone=False,
    ),
)
BLOOM = MusicMode(
    "bloom",
    MusicCode.bloom,
    MusicPreset(MUSIC_PALETTE, {"no_rhythm_speed": 10, "rhythm_speed": 80}),
    supports_calm=True,
    sensitivity_alone=True,
    calm_settings={True: {"rhythm_speed": 20}, False: {"rhythm_speed": 80}},
    colour_modes=(),
    default_colour_mode=None,
    label=music_labels.BLOOM,
    palette_range=(1, 8),
    default_calm=False,
)
SHINY = MusicMode(
    "shiny",
    MusicCode.shiny,
    MusicPreset(MUSIC_PALETTE, {"minimum_brightness": 5, "maximum_brightness": 100, "speed": 10}),
    supports_calm=True,
    sensitivity_alone=True,
    calm_settings={
        True: {"minimum_brightness": 20, "maximum_brightness": 70},
        False: {"minimum_brightness": 5, "maximum_brightness": 100},
    },
    colour_modes=(),
    default_colour_mode=None,
    label=music_labels.SHINY,
    palette_range=(1, 8),
    default_calm=False,
)

_WHOLE = (PaletteSubstyle(0, "whole", "Whole"),)
WHOLE_BASIC_PALETTE = PaletteSpec(
    families=(
        PaletteFamily(
            0,
            "fade",
            "Fade",
            _WHOLE,
            palette_max=8,
            supports_multi=True,
            palette_min=1,
            speed_default=50,
            rate="speed",
            start_style=0,
            style_label="Style",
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
            start_style=0,
            style_label="Style",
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
            start_style=0,
            style_label="Style",
        ),
    ),
    basic_speed_min=0,
    combined_speed_min=0,
    combined_max=4,
    default_colours=MUSIC_PALETTE,
    start_effect=0,
)
