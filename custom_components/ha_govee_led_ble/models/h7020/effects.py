"""Music, palette and layered effects for the bulb string."""

from .. import music_labels
from ..layer_patterns import edit_ribbon, edit_spin
from ..layered_presets import Colours, Level, TemplateEditor
from ..music import MusicCode
from ..vocab import (
    BLUE,
    BULB_RIBBON,
    GREEN,
    MUSIC_PALETTE,
    RED,
    LayeredPreset,
    MusicMode,
    PaletteFamily,
    PaletteSpec,
    PaletteSubstyle,
    bulb_spin_layers,
)

_WHOLE = PaletteSubstyle(0, "whole", "Whole")
_CYCLE = PaletteSubstyle(2, "cycle", "Cycle")
_SECTIONS = (_WHOLE, PaletteSubstyle(1, "sections", "Subsection"), _CYCLE)
_DIRECTIONS = (
    PaletteSubstyle(9, "clockwise", "Clockwise"),
    PaletteSubstyle(10, "counter_clockwise", "Counterclockwise"),
)
_MARQUEE = (
    PaletteSubstyle(3, "all", "Straight"),
    PaletteSubstyle(4, "gathered", "Gather"),
    PaletteSubstyle(5, "dispersive", "Disperse"),
)

PALETTE = PaletteSpec(
    families=(
        PaletteFamily(
            0,
            "fade",
            "Fade",
            _SECTIONS,
            palette_max=8,
            supports_multi=True,
            palette_min=1,
            speed_default=50,
            rate="speed",
            start_style=0,
        ),
        PaletteFamily(
            1,
            "jumping",
            "Jumping",
            (_WHOLE, _CYCLE),
            palette_max=8,
            supports_multi=True,
            palette_min=1,
            speed_default=50,
            rate="speed",
            start_style=0,
        ),
        PaletteFamily(
            2,
            "blinking",
            "Twinkle",
            _SECTIONS,
            palette_max=8,
            supports_multi=True,
            palette_min=1,
            speed_default=50,
            rate="speed",
            start_style=0,
        ),
        PaletteFamily(
            3,
            "marquee",
            "Marquee",
            _MARQUEE,
            palette_max=8,
            supports_multi=True,
            palette_min=1,
            speed_default=50,
            rate="speed",
            start_style=3,
        ),
        PaletteFamily(
            8,
            "stream",
            "Chasing",
            _DIRECTIONS,
            palette_max=8,
            supports_multi=True,
            palette_min=1,
            speed_default=50,
            rate="speed",
            start_style=9,
        ),
        PaletteFamily(
            9,
            "flow",
            "Rainbow",
            _DIRECTIONS,
            palette_max=8,
            supports_multi=True,
            palette_min=1,
            speed_default=50,
            rate="speed",
            start_style=9,
        ),
        PaletteFamily(
            10,
            "chase",
            "Crossing",
            (PaletteSubstyle(0, "default", "Default"),),
            palette_max=3,
            supports_multi=False,
            colours_default=(RED, GREEN, BLUE),
            palette_min=1,
            speed_default=50,
            rate="speed",
            start_style=0,
        ),
    ),
    combined_speed_min=1,
    basic_speed_min=1,
    combined_max=4,
    default_colours=MUSIC_PALETTE,
    start_effect=0,
)
_COLOURS = Colours("Colours", 1, 8, start=MUSIC_PALETTE)
_SPIN = (_COLOURS, Level("Speed", 150, 250, start=248))
_RIBBON = (_COLOURS, Level("Speed", 150, 253, start=202))
LAYERS = (
    LayeredPreset(
        17,
        "Spin 1",
        "advanced",
        TemplateEditor(bulb_spin_layers((3, 1, 3, 1, 3), brightness_order=3), edit_spin, _SPIN),
        scene_code=508,
    ),
    LayeredPreset(
        18,
        "Spin 2",
        "advanced",
        TemplateEditor(bulb_spin_layers((1, 3, 1, 3, 1), brightness_order=3), edit_spin, _SPIN),
        scene_code=508,
    ),
    LayeredPreset(19, "Ribbon", "advanced", TemplateEditor(BULB_RIBBON, edit_ribbon, _RIBBON), scene_code=509),
)
MUSIC = (
    MusicMode(
        "energetic",
        MusicCode.energetic,
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.ENERGIC,
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "rhythm",
        MusicCode.rhythm,
        supports_calm=True,
        default_calm=True,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        label=music_labels.RHYTHM,
        sensitivity_alone=False,
    ),
    MusicMode(
        "spectrum",
        MusicCode.spectrum,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label=music_labels.SPECTRUM,
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "rolling",
        MusicCode.rolling,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label=music_labels.ROLLING,
        default_calm=False,
        sensitivity_alone=False,
    ),
)
