"""Music modes on the original controller."""

from ..vocab import EarlyMusicCode, Music, MusicMode, Recipe

_ORIGINAL = (
    MusicMode("energetic", EarlyMusicCode.energetic, colour_modes=(), default_colour_mode=None),
    MusicMode("rhythm", EarlyMusicCode.rhythm_without_style),
    MusicMode("spectrum", EarlyMusicCode.spectrum),
    MusicMode("rolling", EarlyMusicCode.rolling),
)


def original(*, uploaded: bool) -> Music:
    return Music(modes=_ORIGINAL, recipe=Recipe.RGBIC if uploaded else None)
