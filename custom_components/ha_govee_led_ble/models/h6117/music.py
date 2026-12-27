"""Music effects that this strip takes an upload for."""

from ...protocol.writers.masked_music import Music as MaskedMusic
from ...protocol.writers.plain_music import Music as PlainMusic
from ..authoring import PALETTE_MUSIC
from ..vocab import (
    MUSIC_PALETTE,
    PALETTE_BLINKING,
    PALETTE_FADE,
    PALETTE_JUMPING,
    PALETTE_MARQUEE,
    RED,
    MusicCode,
    MusicMode,
    MusicPreset,
    PaletteSpec,
    capped_day_and_night,
    capped_piano_keys,
    fountain,
    hopping,
    separation,
)

STANDARD_MUSIC = (
    MusicMode("energetic", MusicCode.energetic, colour_modes=(), default_colour_mode=None),
    MusicMode("rhythm", MusicCode.rhythm, supports_calm=True),
    MusicMode("spectrum", MusicCode.spectrum),
    MusicMode("rolling", MusicCode.rolling),
)
MASKED_MUSIC = (
    MusicMode("energetic", MaskedMusic.MusicMode.energetic, colour_modes=(), default_colour_mode=None),
    MusicMode("rhythm", MaskedMusic.MusicMode.rhythm, supports_calm=True),
    MusicMode("spectrum", MaskedMusic.MusicMode.spectrum),
    MusicMode("rolling", MaskedMusic.MusicMode.rolling),
)
PLAIN_MUSIC = (
    MusicMode("energetic", PlainMusic.MusicMode.energetic, colour_modes=(), default_colour_mode=None),
    MusicMode("rhythm", PlainMusic.MusicMode.rhythm, colour_modes=(), default_colour_mode=None),
    MusicMode(
        "spectrum",
        PlainMusic.MusicMode.spectrum,
        colour_modes=("specified",),
        default_colour_mode="specified",
        default_colour=RED,
    ),
    MusicMode(
        "rolling",
        PlainMusic.MusicMode.rolling,
        colour_modes=("specified",),
        default_colour_mode="specified",
        default_colour=RED,
    ),
)


def uploaded_effects(lights: int) -> tuple[MusicMode, ...]:
    return (
        separation(lights),
        hopping(lights),
        capped_piano_keys(lights),
        fountain(lights, fewest_pieces=1),
        capped_day_and_night(lights),
        MusicMode(
            "bloom",
            MusicCode.bloom,
            MusicPreset(MUSIC_PALETTE, {"no_rhythm_speed": 10, "rhythm_speed": 80}),
            supports_calm=True,
            calm_settings={True: {"rhythm_speed": 20}, False: {"rhythm_speed": 80}},
        ),
        MusicMode(
            "shiny",
            MusicCode.shiny,
            MusicPreset(MUSIC_PALETTE, {"minimum_brightness": 5, "maximum_brightness": 100, "speed": 10}),
            supports_calm=True,
            calm_settings={
                True: {"minimum_brightness": 20, "maximum_brightness": 70},
                False: {"minimum_brightness": 5, "maximum_brightness": 100},
            },
        ),
    )


PALETTE = PaletteSpec(families=(PALETTE_FADE, PALETTE_JUMPING, PALETTE_BLINKING, PALETTE_MARQUEE, PALETTE_MUSIC))
