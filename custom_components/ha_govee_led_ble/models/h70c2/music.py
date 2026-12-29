"""The string light's music effects, for its light count."""

from .. import music_labels
from ..music import MusicCode
from ..vocab import (
    MUSIC_PALETTE,
    RED,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    Span,
    day_and_night,
    fountain,
    hopping,
    piano_keys,
    sensitivity_alone,
    separation,
)

FOUNTAIN_DIRECTIONS = ("clockwise", "counterclockwise", "two_way")

_SPRAWL = MusicMode(
    "sprawl",
    MusicCode.sprawl,
    MusicPreset(MUSIC_PALETTE, {"start_point": "down"}),
    parameters={"start_point": MusicParameterSpec("select", "down", options=("up", "out", "down"))},
    palette_range=(2, 8),
    colour_modes=(),
    default_colour_mode=None,
    supports_calm=False,
    label="Sprawl",
    default_calm=False,
    sensitivity_alone=False,
)
_GRAFFITI = MusicMode(
    "graffiti",
    MusicCode.graffiti,
    MusicPreset(MUSIC_PALETTE, {}),
    palette_range=(2, 8),
    colour_modes=(),
    default_colour_mode=None,
    supports_calm=False,
    label="Graffiti",
    default_calm=False,
    sensitivity_alone=False,
)
_INLINE = (
    *sensitivity_alone(
        MusicMode(
            "energetic",
            MusicCode.energetic,
            MusicPreset(MUSIC_PALETTE, {"fixed_colour": 1, "colour_low_byte": RED[2]}),
            colour_modes=(),
            default_colour_mode=None,
            supports_calm=False,
            label=music_labels.ENERGIC,
            palette_range=(1, 8),
            default_calm=False,
            sensitivity_alone=False,
        )
    ),
    MusicMode(
        "rhythm",
        MusicCode.rhythm,
        supports_calm=True,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        label=music_labels.RHYTHM,
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "spectrum",
        MusicCode.spectrum,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label=music_labels.SPECTRUM,
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "rolling",
        MusicCode.rolling,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label=music_labels.ROLLING,
        default_calm=False,
        sensitivity_alone=False,
    ),
)
_BLOOM = MusicMode(
    "bloom",
    MusicCode.bloom,
    MusicPreset(MUSIC_PALETTE, {"no_rhythm_speed": 10, "rhythm_speed": 80}),
    supports_calm=True,
    calm_settings={True: {"rhythm_speed": 20}, False: {"rhythm_speed": 80}},
    colour_modes=(),
    default_colour_mode=None,
    label=music_labels.BLOOM,
    palette_range=(1, 8),
    default_calm=False,
    sensitivity_alone=False,
)
_SHINY = MusicMode(
    "shiny",
    MusicCode.shiny,
    MusicPreset(MUSIC_PALETTE, {"minimum_brightness": 5, "maximum_brightness": 100, "speed": 10}),
    supports_calm=True,
    calm_settings={
        True: {"minimum_brightness": 20, "maximum_brightness": 70},
        False: {"minimum_brightness": 5, "maximum_brightness": 100},
    },
    colour_modes=(),
    default_colour_mode=None,
    label=music_labels.SHINY,
    palette_range=(1, 8),
    default_calm=False,
    sensitivity_alone=False,
)


def music(lights: int) -> tuple[MusicMode, ...]:
    return (
        *_INLINE,
        *sensitivity_alone(
            separation(lights, point=Span(1, 5, 3), gradient=False, palette=MUSIC_PALETTE, colours=(1, 8)),
            hopping(lights, background=None, brightness=Span(0, 50, 25), palette=MUSIC_PALETTE, colours=(1, 8)),
            piano_keys(lights, keys=Span(9, 120, 60), gradient=False, speed=35, palette=MUSIC_PALETTE, colours=(1, 8)),
            fountain(
                lights,
                fewest_pieces=0,
                direction="two_way",
                palette=MUSIC_PALETTE,
                directions=FOUNTAIN_DIRECTIONS,
                direction_labels={"two_way": "Two-way"},
                colours=(1, 8),
            ),
            # The piece count is fixed by the strip; only the speed can be changed.
            day_and_night(28, count=None, speed=Span(1, 40, 28), gradient=False, palette=MUSIC_PALETTE, colours=(1, 8)),
            _BLOOM,
            _SHINY,
        ),
    )


def music_with_sprawl_and_graffiti(lights: int) -> tuple[MusicMode, ...]:
    return *music(lights), *sensitivity_alone(_SPRAWL, _GRAFFITI)
