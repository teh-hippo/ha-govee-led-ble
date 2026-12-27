"""The lamp's music effects."""

from ..vocab import MusicCode, MusicMode

MUSIC = (
    MusicMode("energetic", MusicCode.energetic, colour_modes=(), default_colour_mode=None),
    MusicMode("rhythm", MusicCode.rhythm, supports_calm=True),
    MusicMode("spectrum", MusicCode.spectrum),
    MusicMode("rolling", MusicCode.rolling),
)
