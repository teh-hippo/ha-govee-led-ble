"""Music modes whose rhythm carries no style, and the effects the lamp takes an upload for."""

from ..vocab import (
    BLOOM,
    SHINY,
    EarlyMusicCode,
    MusicMode,
    capped_day_and_night,
    capped_piano_keys,
    fountain,
    hopping,
    separation,
)

RHYTHM_WITHOUT_STYLE_MUSIC = (
    MusicMode("energetic", EarlyMusicCode.energetic, colour_modes=(), default_colour_mode=None),
    MusicMode("rhythm", EarlyMusicCode.rhythm_without_style),
    MusicMode("spectrum", EarlyMusicCode.spectrum),
    MusicMode("rolling", EarlyMusicCode.rolling),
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
