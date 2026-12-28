"""The strip's music effects, for its light count."""

from .. import music_labels
from ..vocab import (
    MUSIC_PALETTE,
    MusicCode,
    MusicMode,
    MusicPreset,
    Span,
    day_and_night,
    fountain,
    hopping,
    piano_keys,
    sensitivity_alone,
    separation,
)


def music(lights: int) -> tuple[MusicMode, ...]:
    return (
        MusicMode(
            "energetic",
            MusicCode.energetic,
            colour_modes=(),
            default_colour_mode=None,
            supports_calm=False,
            label=music_labels.ENERGIC,
        ),
        MusicMode(
            "rhythm",
            MusicCode.rhythm,
            supports_calm=True,
            colour_modes=("auto", "specified"),
            default_colour_mode="auto",
            label=music_labels.RHYTHM,
        ),
        MusicMode(
            "spectrum",
            MusicCode.spectrum,
            colour_modes=("auto", "specified"),
            default_colour_mode="auto",
            supports_calm=False,
            label=music_labels.SPECTRUM,
        ),
        MusicMode(
            "rolling",
            MusicCode.rolling,
            colour_modes=("auto", "specified"),
            default_colour_mode="auto",
            supports_calm=False,
            label=music_labels.ROLLING,
        ),
        *sensitivity_alone(
            separation(lights, point=Span(1, 5, 3), gradient=False, colours=(1, 8)),
            hopping(lights, background=None, brightness=Span(0, 50, 25), colours=(1, 8)),
            piano_keys(lights, keys=Span(10, 20, 15), gradient=False, speed=10, colours=(1, 8)),
            fountain(lights, fewest_pieces=1, direction="two_way", colours=(1, 8)),
            day_and_night(10, count=Span(1, 10, 10), speed=Span(1, 100, 20), gradient=False, colours=(1, 8)),
            MusicMode(
                "bloom",
                MusicCode.bloom,
                MusicPreset(MUSIC_PALETTE, {"no_rhythm_speed": 10, "rhythm_speed": 80}),
                supports_calm=True,
                calm_settings={True: {"rhythm_speed": 20}, False: {"rhythm_speed": 80}},
                colour_modes=(),
                default_colour_mode=None,
                label=music_labels.BLOOM,
                palette_range=(1, 8),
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
                colour_modes=(),
                default_colour_mode=None,
                label=music_labels.SHINY,
                palette_range=(1, 8),
            ),
        ),
    )
