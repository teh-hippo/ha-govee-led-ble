"""The strip's music effects, for its light count."""

from ..vocab import (
    MUSIC_PALETTE,
    MusicCode,
    MusicMode,
    MusicPreset,
    capped_day_and_night,
    capped_piano_keys,
    fountain,
    hopping,
    separation,
)


def music(lights: int) -> tuple[MusicMode, ...]:
    return (
        MusicMode("energetic", MusicCode.energetic, colour_modes=(), default_colour_mode=None),
        MusicMode("rhythm", MusicCode.rhythm, supports_calm=True),
        MusicMode("spectrum", MusicCode.spectrum),
        MusicMode("rolling", MusicCode.rolling),
        separation(lights),
        hopping(lights),
        capped_piano_keys(lights),
        fountain(lights, fewest_pieces=0),
        capped_day_and_night(lights),
        MusicMode(
            "bloom",
            MusicCode.bloom,
            MusicPreset(MUSIC_PALETTE, {"no_rhythm_speed": 10, "rhythm_speed": 80}),
            supports_calm=True,
            calm_settings={True: {"rhythm_speed": 20}, False: {"rhythm_speed": 80}},
        ),
        MusicMode(
            "shiny",
            MusicCode.shiny,
            MusicPreset(MUSIC_PALETTE, {"minimum_brightness": 5, "maximum_brightness": 100, "speed": 10}),
            supports_calm=True,
            calm_settings={
                True: {"minimum_brightness": 20, "maximum_brightness": 70},
                False: {"minimum_brightness": 5, "maximum_brightness": 100},
            },
        ),
    )
