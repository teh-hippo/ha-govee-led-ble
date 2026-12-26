"""The strip's music effects, for its light count."""

from ..vocab import (
    BLOOM,
    ENERGETIC_WITH_PALETTE,
    SHINY,
    STANDARD_MUSIC_MODES,
    MusicMode,
    day_and_night_by_speed,
    fountain,
    hopping,
    scaled_piano_keys,
    sensitivity_alone,
    separation,
)


def music(lights: int) -> tuple[MusicMode, ...]:
    _energetic, *inline = STANDARD_MUSIC_MODES
    return (
        *sensitivity_alone(ENERGETIC_WITH_PALETTE),
        *inline,
        *sensitivity_alone(
            separation(lights),
            hopping(lights),
            scaled_piano_keys(lights),
            fountain(lights, fewest_pieces=0),
            day_and_night_by_speed(lights),
            BLOOM,
            SHINY,
        ),
    )
