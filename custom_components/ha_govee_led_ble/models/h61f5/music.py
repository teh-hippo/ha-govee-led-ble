"""Music modes beyond the standard strip set."""

from ..vocab import (
    MUSIC_PALETTE,
    CountedPaletteMusic,
    Music,
    MusicMode,
    MusicModeOverride,
    MusicPreset,
    Recipe,
    RgbicMusicOptions,
)

MUSIC = Music(
    modes=(
        MusicMode("splash", CountedPaletteMusic.StripMode.splash, MusicPreset(MUSIC_PALETTE, {}), counted_palette=True),
        MusicMode("orbit", CountedPaletteMusic.StripMode.orbit, MusicPreset(MUSIC_PALETTE, {}), counted_palette=True),
        MusicMode("ripple", CountedPaletteMusic.StripMode.ripple, MusicPreset(MUSIC_PALETTE, {}), counted_palette=True),
        MusicMode(
            "spring",
            CountedPaletteMusic.StripMode.spring,
            MusicPreset(MUSIC_PALETTE, {}),
            counted_palette=True,
            palette_range=(2, 8),
        ),
        MusicMode(
            "meteor",
            CountedPaletteMusic.StripMode.meteor,
            MusicPreset(MUSIC_PALETTE, {}),
            counted_palette=True,
            palette_range=(4, 8),
        ),
    ),
    recipe=Recipe.RGBIC,
    mode_overrides={"energetic": MusicModeOverride(colour_modes=("auto", "specified"), default_colour_mode="auto")},
    rgbic=RgbicMusicOptions(scaled_piano=True, scaled_day_and_night=True),
    companion_sensitivity_only=True,
)
