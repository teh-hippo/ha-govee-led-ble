"""The strip's music effects, for its light count."""

from ..vocab import (
    MUSIC_PALETTE,
    RED,
    MusicCode,
    MusicMode,
    MusicPreset,
    day_and_night_by_speed,
    fountain,
    hopping,
    scaled_piano_keys,
    sensitivity_alone,
    separation,
)


def music(lights: int) -> tuple[MusicMode, ...]:
    return (
        *sensitivity_alone(
            MusicMode(
                "energetic",
                MusicCode.energetic,
                MusicPreset(MUSIC_PALETTE, {"fixed_colour": 1, "colour_low_byte": RED[2]}),
            )
        ),
        MusicMode("rhythm", MusicCode.rhythm, supports_calm=True),
        MusicMode("spectrum", MusicCode.spectrum),
        MusicMode("rolling", MusicCode.rolling),
        *sensitivity_alone(
            separation(lights),
            hopping(lights),
            scaled_piano_keys(lights),
            fountain(lights, fewest_pieces=0),
            day_and_night_by_speed(lights),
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
        ),
    )
