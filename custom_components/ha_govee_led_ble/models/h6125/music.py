"""Music modes whose rhythm carries no style, and the effects the lamp takes an upload for."""

from ...protocol.writers.masked_music import Music as MaskedMusic
from .. import music_labels
from ..vocab import (
    MUSIC_PALETTE,
    Mode0cMusicCode,
    MusicCode,
    MusicMode,
    MusicPreset,
    capped_day_and_night,
    capped_piano_keys,
    fountain,
    hopping,
    sensitivity_alone,
    separation,
)

STANDARD_MUSIC = (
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
)
MASKED_MUSIC = (
    MusicMode(
        "energetic",
        MaskedMusic.MusicMode.energetic,
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.ENERGIC,
    ),
    MusicMode(
        "rhythm",
        MaskedMusic.MusicMode.rhythm,
        supports_calm=True,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        label=music_labels.RHYTHM,
    ),
    MusicMode(
        "spectrum",
        MaskedMusic.MusicMode.spectrum,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label=music_labels.SPECTRUM,
    ),
    MusicMode(
        "rolling",
        MaskedMusic.MusicMode.rolling,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label=music_labels.ROLLING,
    ),
)

RHYTHM_WITHOUT_STYLE_MUSIC = (
    MusicMode(
        "energetic",
        Mode0cMusicCode.energetic,
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.ENERGIC,
    ),
    MusicMode(
        "rhythm",
        Mode0cMusicCode.rhythm_without_style,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label=music_labels.RHYTHM,
    ),
    MusicMode(
        "spectrum",
        Mode0cMusicCode.spectrum,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label=music_labels.SPECTRUM,
    ),
    MusicMode(
        "rolling",
        Mode0cMusicCode.rolling,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label=music_labels.ROLLING,
    ),
)


def uploaded_effects(lights: int) -> tuple[MusicMode, ...]:
    return sensitivity_alone(
        separation(lights),
        hopping(lights),
        capped_piano_keys(lights),
        fountain(lights, fewest_pieces=1),
        capped_day_and_night(lights),
        MusicMode(
            "bloom",
            MusicCode.bloom,
            MusicPreset(MUSIC_PALETTE, {"no_rhythm_speed": 10, "rhythm_speed": 80}),
            supports_calm=True,
            calm_settings={True: {"rhythm_speed": 20}, False: {"rhythm_speed": 80}},
            colour_modes=(),
            default_colour_mode=None,
            label=music_labels.BLOOM,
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
        ),
    )
