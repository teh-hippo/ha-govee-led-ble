"""The strip's music effects, for its light count."""

from .. import music_labels
from ..vocab import (
    LONG_STRIP_LIGHTS,
    MUSIC_PALETTE,
    RED,
    MusicCode,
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

# The energetic editor chooses automatic or one colour, of which the lamp is sent only the low byte.
_ENERGETIC_COLOUR = {
    "colour_mode": MusicParameterSpec(
        "select",
        "specified",
        options=("auto", "specified"),
        writes=lambda choice: {"fixed_colour": int(choice == "specified")},
    ),
    "colour": MusicParameterSpec("colour", RED, writes=lambda colour: {"colour_low_byte": colour[2]}),
}


def _piano_keys(lights: int) -> MusicMode:
    """Long strips start with more keys the longer they are."""
    if lights >= LONG_STRIP_LIGHTS:
        keys = Span(low=9, high=(lights * 3 + 4) // 5, start=(lights * 3 + 9) // 10)
    else:
        keys = Span(low=(lights + 1) // 2, high=lights, start=(lights * 3 + 3) // 4)
    speed = 35 if lights >= LONG_STRIP_LIGHTS else 10
    return piano_keys(lights, keys=keys, gradient=False, speed=speed, palette=MUSIC_PALETTE, colours=(1, 8))


def _day_and_night(lights: int) -> MusicMode:
    """The piece count is fixed by the strip and sets the starting speed, which alone can be changed."""
    pieces = max(1, (lights * 7 + 49) // 50 if lights >= LONG_STRIP_LIGHTS else lights // 2)
    most = (lights + 4) // 5 if lights >= LONG_STRIP_LIGHTS else lights // 2
    fastest = min(max(1, most), 50)
    speed = Span(1, fastest, min(pieces, fastest))
    return day_and_night(pieces, count=None, speed=speed, gradient=False, palette=MUSIC_PALETTE, colours=(1, 8))


def music(lights: int) -> tuple[MusicMode, ...]:
    return (
        *sensitivity_alone(
            MusicMode(
                "energetic",
                MusicCode.energetic,
                MusicPreset(MUSIC_PALETTE, {"fixed_colour": 1, "colour_low_byte": RED[2]}),
                parameters=_ENERGETIC_COLOUR,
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
        *sensitivity_alone(
            separation(lights, point=Span(1, 5, 3), gradient=False, palette=MUSIC_PALETTE, colours=(1, 8)),
            hopping(lights, background=None, brightness=Span(0, 50, 25), palette=MUSIC_PALETTE, colours=(1, 8)),
            _piano_keys(lights),
            fountain(
                lights,
                fewest_pieces=0,
                direction="two_way",
                palette=MUSIC_PALETTE,
                directions=FOUNTAIN_DIRECTIONS,
                direction_labels={"two_way": "Two-way"},
                colours=(1, 8),
            ),
            _day_and_night(lights),
            MusicMode(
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
                colour_modes=(),
                default_colour_mode=None,
                label=music_labels.SHINY,
                palette_range=(1, 8),
                default_calm=False,
                sensitivity_alone=False,
            ),
        ),
    )
