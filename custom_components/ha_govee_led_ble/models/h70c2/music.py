"""The curtain strip's music effects, for its light count."""

from ..music import MusicCode
from ..vocab import (
    MUSIC_PALETTE,
    RED,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    fountain,
    hopping,
    scaled_day_and_night,
    scaled_piano_keys,
    sensitivity_alone,
    separation,
)

_SPRAWL = MusicMode(
    "sprawl",
    MusicCode.sprawl,
    MusicPreset(MUSIC_PALETTE, {"start_point": "down"}),
    parameters={"start_point": MusicParameterSpec("select", "down", options=("up", "out", "down"))},
    palette_range=(2, 8),
)
_GRAFFITI = MusicMode("graffiti", MusicCode.graffiti, MusicPreset(MUSIC_PALETTE, {}), palette_range=(2, 8))
_INLINE = (
    *sensitivity_alone(
        MusicMode(
            "energetic", MusicCode.energetic, MusicPreset(MUSIC_PALETTE, {"fixed_colour": 1, "colour_low_byte": RED[2]})
        )
    ),
    MusicMode("rhythm", MusicCode.rhythm, supports_calm=True),
    MusicMode("spectrum", MusicCode.spectrum),
    MusicMode("rolling", MusicCode.rolling),
)
_BLOOM = MusicMode(
    "bloom",
    MusicCode.bloom,
    MusicPreset(MUSIC_PALETTE, {"no_rhythm_speed": 10, "rhythm_speed": 80}),
    supports_calm=True,
    calm_settings={True: {"rhythm_speed": 20}, False: {"rhythm_speed": 80}},
)
_SHINY = MusicMode(
    "shiny",
    MusicCode.shiny,
    MusicPreset(MUSIC_PALETTE, {"minimum_brightness": 5, "maximum_brightness": 100, "speed": 10}),
    supports_calm=True,
    calm_settings={
        True: {"minimum_brightness": 20, "maximum_brightness": 70},
        False: {"minimum_brightness": 5, "maximum_brightness": 100},
    },
)


def music(lights: int) -> tuple[MusicMode, ...]:
    return (
        *_INLINE,
        *sensitivity_alone(
            separation(lights),
            hopping(lights),
            scaled_piano_keys(lights),
            fountain(lights, fewest_pieces=1),
            scaled_day_and_night(lights),
            _BLOOM,
            _SHINY,
        ),
    )


def music_with_sprawl_and_graffiti(lights: int) -> tuple[MusicMode, ...]:
    return *music(lights), *sensitivity_alone(_SPRAWL, _GRAFFITI)
