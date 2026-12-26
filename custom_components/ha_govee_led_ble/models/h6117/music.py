"""Music effects that this strip's later firmware takes an upload for."""

from ..vocab import (
    BLOOM,
    SHINY,
    MusicMode,
    capped_day_and_night,
    capped_piano_keys,
    fountain,
    hopping,
    separation,
)


def uploaded_effects(lights: int) -> tuple[MusicMode, ...]:
    return (
        separation(lights),
        hopping(lights),
        capped_piano_keys(lights),
        fountain(lights, fewest_pieces=1),
        capped_day_and_night(lights),
        BLOOM,
        SHINY,
    )
