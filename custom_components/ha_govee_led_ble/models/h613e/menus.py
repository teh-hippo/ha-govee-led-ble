"""The strip's music and palette menus."""

from ...protocol.writers import effect_bodies
from .. import music_labels
from ..authoring import SAME_FAMILIES
from ..music import BY_LAMP
from ..vocab import (
    BLUE,
    CYAN,
    GREEN,
    ORANGE,
    RED,
    VIOLET,
    YELLOW,
    MusicCode,
    MusicMode,
    MusicPreset,
    PaletteFamily,
    PaletteSpec,
    PaletteSubstyle,
    Rgb,
)

MUSIC_PALETTE: tuple[Rgb, ...] = (RED, ORANGE, YELLOW, GREEN, BLUE, CYAN, VIOLET)

DYNAMIC_AND_SOFT: tuple[MusicMode, ...] = (
    MusicMode(
        "dynamic",
        MusicCode.dynamic,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        style_labels=None,
        label=music_labels.DYNAMIC,
        default_calm=False,
        sensitivity_alone=False,
        default_colour=RED,
        starts=BY_LAMP,
    ),
    MusicMode(
        "soft",
        MusicCode.soft,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        style_labels=None,
        label=music_labels.SOFT,
        default_calm=False,
        sensitivity_alone=False,
        default_colour=RED,
        starts=BY_LAMP,
    ),
)
BLOOM = MusicMode(
    "bloom",
    MusicCode.bloom,
    MusicPreset(MUSIC_PALETTE, {"no_rhythm_speed": 10, "rhythm_speed": 80}),
    style_labels=("Dynamic", "Soft"),
    sensitivity_alone=True,
    calm_settings={True: {"rhythm_speed": 20}, False: {"rhythm_speed": 80}},
    colour_modes=(),
    default_colour_mode=None,
    label=music_labels.BLOOM,
    palette_range=(1, 8),
    default_calm=False,
    upload=effect_bodies.music_body,
    starts=BY_LAMP,
)
SHINY = MusicMode(
    "shiny",
    MusicCode.shiny,
    MusicPreset(MUSIC_PALETTE, {"minimum_brightness": 5, "maximum_brightness": 100, "speed": 10}),
    style_labels=("Dynamic", "Soft"),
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
    upload=effect_bodies.music_body,
    starts=BY_LAMP,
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
            speed_min=0,
            speed_max=100,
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
            speed_min=0,
            speed_max=100,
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
            speed_min=0,
            speed_max=100,
        ),
    ),
    combined_speed_min=0,
    combined_speed_max=100,
    combined_max=4,
    default_colours=MUSIC_PALETTE,
    start_effect=0,
    combined_families=SAME_FAMILIES,
)
