"""The curtain strip's music effects, for its light count."""

from ..music import MusicCode
from ..vocab import (
    BLOOM,
    ENERGETIC_WITH_PALETTE,
    MUSIC_PALETTE,
    SHINY,
    STANDARD_MUSIC_MODES,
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
    MusicPreset(MUSIC_PALETTE, {"start_point": "out"}),
    parameters={"start_point": MusicParameterSpec("select", "out", options=("up", "out", "down"))},
    palette_range=(2, 8),
)
_GRAFFITI = MusicMode("graffiti", MusicCode.graffiti, MusicPreset(MUSIC_PALETTE, {}), palette_range=(2, 8))


def music(lights: int) -> tuple[MusicMode, ...]:
    _energetic, *inline = STANDARD_MUSIC_MODES
    return (
        ENERGETIC_WITH_PALETTE,
        *inline,
        *sensitivity_alone(
            separation(lights),
            hopping(lights),
            scaled_piano_keys(lights),
            fountain(lights, fewest_pieces=1),
            scaled_day_and_night(lights),
            BLOOM,
            SHINY,
        ),
    )


def extended_music(lights: int) -> tuple[MusicMode, ...]:
    return *music(lights), *sensitivity_alone(_SPRAWL, _GRAFFITI)
