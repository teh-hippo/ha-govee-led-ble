"""H705A menus: music, palettes and layered presets."""

from ...protocol.writers.counted_palette_music import music_body, selector
from .. import music_labels
from ..layer_patterns import edit_spin
from ..layered_presets import Colours, Level, TemplateEditor
from ..music import MusicCode
from ..vocab import (
    MUSIC_PALETTE,
    PALETTE_BLINKING,
    PALETTE_FADE,
    PALETTE_FLOW,
    PALETTE_JUMPING,
    PALETTE_MARQUEE,
    PALETTE_STREAM,
    CountedPaletteMusic,
    LayeredPreset,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    PaletteSpec,
    bulb_spin_layers,
    counted_palette,
)

_DIRECTION = MusicParameterSpec.choice(CountedPaletteMusic.Rotation.clockwise)

PALETTE = PaletteSpec(
    families=(
        PALETTE_FADE.offer(
            "whole", "sections", "cycle", colours=(1, 8), combines=True, label="Gradient", speed_default=50
        ),
        PALETTE_JUMPING.offer("whole", "cycle", colours=(1, 8), combines=True, speed_default=50),
        PALETTE_BLINKING.offer("whole", "sections", "cycle", colours=(1, 8), combines=True, speed_default=50),
        PALETTE_MARQUEE.offer("all", "gathered", "dispersive", colours=(1, 8), combines=True, speed_default=50),
        PALETTE_STREAM.offer("clockwise", "counter_clockwise", colours=(1, 8), combines=True, speed_default=50),
        PALETTE_FLOW.offer("clockwise", "counter_clockwise", colours=(1, 8), combines=True, speed_default=50),
    ),
    basic_speed_min=0,
    combined_speed_min=0,
    combined_max=4,
    default_colours=MUSIC_PALETTE,
)
_COLOURS = Colours("Colours", 1, 8, start=MUSIC_PALETTE)
_SPIN = (_COLOURS, Level("Speed", 150, 250, start=248))
LAYERED_PRESETS = (
    LayeredPreset(
        17,
        "Spin 1",
        "advanced",
        TemplateEditor(bulb_spin_layers((1, 3, 1, 3, 1), brightness_order=3), edit_spin, _SPIN),
        scene_code=508,
    ),
    LayeredPreset(
        18,
        "Spin 2",
        "advanced",
        TemplateEditor(bulb_spin_layers((1, 3, 1, 3, 1), brightness_order=3), edit_spin, _SPIN),
        scene_code=508,
    ),
)
MUSIC = counted_palette(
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
        "shiny",
        CountedPaletteMusic.OutdoorMode.shiny,
        MusicPreset(MUSIC_PALETTE, {"minimum_brightness": 10, "maximum_brightness": 100, "speed": 8}),
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.SHINY,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "jumping",
        CountedPaletteMusic.OutdoorMode.jumping,
        MusicPreset(MUSIC_PALETTE, {"direction": CountedPaletteMusic.Rotation.clockwise}),
        palette_range=(2, 8),
        parameters={"direction": _DIRECTION},
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.HEART_BEATING,
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "hopping",
        CountedPaletteMusic.OutdoorMode.hopping,
        MusicPreset(MUSIC_PALETTE, {"background": (0, 0, 0), "relative_brightness": 15}),
        parameters={
            "background": MusicParameterSpec("colour", (0, 0, 0)),
            "relative_brightness": MusicParameterSpec("number", 15, minimum=0, maximum=50, counted=False),
        },
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.HOPPING,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "firefly",
        CountedPaletteMusic.OutdoorMode.firefly,
        MusicPreset(MUSIC_PALETTE, {}),
        palette_range=(4, 8),
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.LUMINOUS,
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "rolling",
        CountedPaletteMusic.OutdoorMode.rolling,
        MusicPreset(MUSIC_PALETTE, {"direction": CountedPaletteMusic.Rotation.clockwise}),
        parameters={"direction": _DIRECTION},
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.ROLLING,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=False,
    ),
    upload=music_body,
    starts=selector,
)
