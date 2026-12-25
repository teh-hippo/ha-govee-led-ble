"""Music modes beyond the standard strip set."""

from ...protocol.frame import schema_root
from ..vocab import (
    MUSIC_PALETTE,
    Music,
    MusicMode,
    MusicModeOverride,
    MusicPreset,
    Recipe,
    RgbicMusicOptions,
)

_WIRE = schema_root("h61f5")

MUSIC = Music(
    modes=(
        MusicMode("splash", _WIRE.StripMode.splash, MusicPreset(MUSIC_PALETTE, {}), counted_palette=True),
        MusicMode("orbit", _WIRE.StripMode.orbit, MusicPreset(MUSIC_PALETTE, {}), counted_palette=True),
        MusicMode("ripple", _WIRE.StripMode.ripple, MusicPreset(MUSIC_PALETTE, {}), counted_palette=True),
        MusicMode(
            "spring",
            _WIRE.StripMode.spring,
            MusicPreset(MUSIC_PALETTE, {}),
            counted_palette=True,
            palette_range=(2, 8),
        ),
        MusicMode(
            "meteor",
            _WIRE.StripMode.meteor,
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
