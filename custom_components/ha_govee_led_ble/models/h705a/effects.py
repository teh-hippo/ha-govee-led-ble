"""H705A menus: music, palettes and layered presets."""

from .. import music_labels
from ..layer_patterns import spin_look
from ..layered_presets import shared_look_templates
from ..vocab import (
    MUSIC_PALETTE,
    PALETTE_BLINKING,
    PALETTE_FADE,
    PALETTE_FLOW,
    PALETTE_JUMPING,
    PALETTE_MARQUEE,
    PALETTE_STREAM,
    STANDARD_MUSIC_MODES,
    CountedPaletteMusic,
    LayeredPreset,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    PaletteSpec,
    bulb_spin_layers,
    counted_palette,
    replace,
)

_DIRECTION = MusicParameterSpec.choice(CountedPaletteMusic.Rotation.clockwise)

PALETTE = PaletteSpec(
    families=(
        replace(PALETTE_FADE, label="Gradient"),
        PALETTE_JUMPING,
        PALETTE_BLINKING,
        PALETTE_MARQUEE,
        PALETTE_STREAM,
        PALETTE_FLOW,
    ),
    basic_speed_min=0,
    combined_speed_min=0,
    combined_max=4,
    default_colours=MUSIC_PALETTE,
)
LAYERED_PRESETS = (
    LayeredPreset(17, "Spin 1", "advanced", bulb_spin_layers((1, 3, 1, 3, 1)), scene_code=508),
    LayeredPreset(18, "Spin 2", "advanced", bulb_spin_layers((1, 3, 1, 3, 1)), scene_code=508),
)
TEMPLATES = shared_look_templates("h705a_looks", (spin_look(LAYERED_PRESETS[0]), spin_look(LAYERED_PRESETS[1])))
MUSIC = counted_palette(
    *(mode for mode in STANDARD_MUSIC_MODES if mode.slug == "energetic"),
    MusicMode(
        "shiny",
        CountedPaletteMusic.OutdoorMode.shiny,
        MusicPreset(MUSIC_PALETTE, {"minimum_brightness": 10, "maximum_brightness": 100, "speed": 8}),
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.SHINY,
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
    ),
    MusicMode(
        "hopping",
        CountedPaletteMusic.OutdoorMode.hopping,
        MusicPreset(MUSIC_PALETTE, {"background": (0, 0, 0), "relative_brightness": 15}),
        parameters={
            "background": MusicParameterSpec("colour", (0, 0, 0)),
            "relative_brightness": MusicParameterSpec("number", 15, minimum=0, maximum=50),
        },
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.HOPPING,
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
    ),
)
