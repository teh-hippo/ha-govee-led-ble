"""The lamp's music effects."""

from ..vocab import MusicCode, MusicMode

MUSIC = (
    MusicMode("energetic", MusicCode.energetic, colour_modes=(), default_colour_mode=None, supports_calm=False),
    MusicMode(
        "rhythm", MusicCode.rhythm, supports_calm=True, colour_modes=("auto", "specified"), default_colour_mode="auto"
    ),
    MusicMode(
        "spectrum",
        MusicCode.spectrum,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
    ),
    MusicMode(
        "rolling",
        MusicCode.rolling,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
    ),
)
