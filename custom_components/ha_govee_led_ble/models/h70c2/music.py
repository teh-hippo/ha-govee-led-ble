"""The curtain strip's music effects, for its light count."""

from ..vocab import (
    BLOOM,
    ENERGETIC_WITH_PALETTE,
    GRAFFITI,
    SHINY,
    SPRAWL,
    STANDARD_MUSIC_MODES,
    MusicMode,
    fountain,
    hopping,
    scaled_day_and_night,
    scaled_piano_keys,
    sensitivity_alone,
    separation,
)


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
    return *music(lights), *sensitivity_alone(SPRAWL, GRAFFITI)
