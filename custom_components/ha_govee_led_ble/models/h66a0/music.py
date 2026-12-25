"""The camera backlight's music modes."""

from ..vocab import (
    MUSIC_PALETTE,
    STANDARD_MUSIC_MODES,
    CountedPaletteMusic,
    Music,
    MusicMode,
    MusicModeOverride,
    MusicParameterSpec,
    MusicPreset,
    Recipe,
    RgbicMusicOptions,
)

_CHANGE = CountedPaletteMusic.ColourChange

MUSIC = Music(
    companion_sensitivity_only=True,
    modes=(
        *STANDARD_MUSIC_MODES,
        MusicMode(
            "splash", CountedPaletteMusic.CameraMode.splash, MusicPreset(MUSIC_PALETTE, {}), counted_palette=True
        ),
        MusicMode(
            "spring", CountedPaletteMusic.CameraMode.spring, MusicPreset(MUSIC_PALETTE, {}), counted_palette=True
        ),
        MusicMode(
            "painting",
            CountedPaletteMusic.CameraMode.painting,
            MusicPreset(MUSIC_PALETTE, {"colour_change": _CHANGE.multi}),
            parameters={"colour_change": MusicParameterSpec.choice(_CHANGE.multi, _CHANGE.single, _CHANGE.multi)},
            counted_palette=True,
        ),
        MusicMode(
            "beat",
            CountedPaletteMusic.CameraMode.beat,
            MusicPreset(MUSIC_PALETTE, {"direction": CountedPaletteMusic.BeatDirection.clockwise}),
            parameters={"direction": MusicParameterSpec.choice(CountedPaletteMusic.BeatDirection.clockwise)},
            counted_palette=True,
        ),
        MusicMode(
            "windmill",
            CountedPaletteMusic.CameraMode.windmill,
            MusicPreset(MUSIC_PALETTE, {}),
            palette_range=(2, 8),
            counted_palette=True,
        ),
        MusicMode(
            "flowing_light",
            CountedPaletteMusic.CameraMode.flowing_light,
            MusicPreset(MUSIC_PALETTE, {"direction": CountedPaletteMusic.FlowDirection.right}),
            parameters={"direction": MusicParameterSpec.choice(CountedPaletteMusic.FlowDirection.right)},
            counted_palette=True,
        ),
    ),
    recipe=Recipe.RGBIC,
    rgbic=RgbicMusicOptions(
        scaled_piano=True,
        scaled_day_and_night=True,
        zero_fountain_pieces=True,
        include_shiny=False,
        soft_start=True,
    ),
    mode_overrides={"energetic": MusicModeOverride(colour_modes=("auto", "specified"), default_colour_mode="auto")},
)
