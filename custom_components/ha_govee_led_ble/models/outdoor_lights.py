"""Effects shared by the permanent outdoor lights."""

from .vocab import (
    EDITOR_ROUTE,
    FIXED_WORKSHOP_ROUTE,
    MUSIC_PALETTE,
    PALETTE_BLINKING,
    PALETTE_FADE,
    PALETTE_FLOW,
    PALETTE_JUMPING,
    PALETTE_MARQUEE,
    PALETTE_STREAM,
    STANDARD_MUSIC_MODES,
    STANDARD_PALETTE,
    CountedPaletteMusic,
    EffectKind,
    LayeredPreset,
    Music,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    bulb_spin_layers,
    replace,
)

_DIRECTION = MusicParameterSpec.choice(CountedPaletteMusic.Rotation.clockwise)

EFFECTS = {
    EffectKind.PAINTED: EDITOR_ROUTE,
    EffectKind.PALETTE: EDITOR_ROUTE,
    EffectKind.PALETTE_COMBINED: EDITOR_ROUTE,
    EffectKind.LAYERED: FIXED_WORKSHOP_ROUTE,
}
PALETTE = replace(
    STANDARD_PALETTE,
    families=(PALETTE_FADE, PALETTE_JUMPING, PALETTE_BLINKING, PALETTE_MARQUEE, PALETTE_STREAM, PALETTE_FLOW),
    basic_speed_min=0,
)
LAYERED_PRESETS = (
    LayeredPreset(17, "Spin 1", "advanced", bulb_spin_layers((1, 3, 1, 3, 1)), scene_code=508),
    LayeredPreset(18, "Spin 2", "advanced", bulb_spin_layers((1, 3, 1, 3, 1)), scene_code=508),
)
MUSIC = Music(
    body_format="counted_palette",
    modes=(
        *(mode for mode in STANDARD_MUSIC_MODES if mode.slug == "energetic"),
        MusicMode(
            "shiny",
            CountedPaletteMusic.OutdoorMode.shiny,
            MusicPreset(MUSIC_PALETTE, {"minimum_brightness": 10, "maximum_brightness": 100, "speed": 8}),
        ),
        MusicMode(
            "jumping",
            CountedPaletteMusic.OutdoorMode.jumping,
            MusicPreset(MUSIC_PALETTE, {"direction": CountedPaletteMusic.Rotation.clockwise}),
            palette_range=(2, 8),
            parameters={"direction": _DIRECTION},
        ),
        MusicMode(
            "hopping",
            CountedPaletteMusic.OutdoorMode.hopping,
            MusicPreset(MUSIC_PALETTE, {"background": (0, 0, 0), "relative_brightness": 15}),
            parameters={
                "background": MusicParameterSpec("colour", (0, 0, 0)),
                "relative_brightness": MusicParameterSpec("number", 15, minimum=0, maximum=50),
            },
        ),
        MusicMode(
            "firefly", CountedPaletteMusic.OutdoorMode.firefly, MusicPreset(MUSIC_PALETTE, {}), palette_range=(4, 8)
        ),
        MusicMode(
            "rolling",
            CountedPaletteMusic.OutdoorMode.rolling,
            MusicPreset(MUSIC_PALETTE, {"direction": CountedPaletteMusic.Rotation.clockwise}),
            parameters={"direction": _DIRECTION},
        ),
    ),
)
