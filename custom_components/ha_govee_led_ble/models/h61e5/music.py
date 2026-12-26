"""The strip's music effects, for its light count."""

from ..vocab import (
    BLOOM,
    SHINY,
    STANDARD_MUSIC_MODES,
    MusicMode,
    fountain,
    hopping,
    scaled_day_and_night,
    scaled_piano_keys,
    separation,
)


def music(lights: int) -> tuple[MusicMode, ...]:
    return (
        *STANDARD_MUSIC_MODES,
        separation(lights),
        hopping(lights),
        scaled_piano_keys(lights),
        fountain(lights, fewest_pieces=1),
        scaled_day_and_night(lights),
        BLOOM,
        SHINY,
    )
