"""Music effects for made-up strips."""

from dataclasses import replace

from custom_components.ha_govee_led_ble.models.vocab import (
    LONG_STRIP_LIGHTS,
    MUSIC_PALETTE,
    RED,
    MusicCode,
    MusicMode,
    MusicPreset,
    Span,
    day_and_night,
    fountain,
    hopping,
    piano_keys,
    separation,
)

FOUNTAIN_DIRECTIONS = ("clockwise", "counterclockwise", "two_way")

STANDARD_MUSIC_MODES = (
    MusicMode(
        "energetic",
        MusicCode.energetic,
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label="Energic",
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "rhythm",
        MusicCode.rhythm,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=True,
        label="Rhythm",
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "spectrum",
        MusicCode.spectrum,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label="Spectrum",
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "rolling",
        MusicCode.rolling,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label="Rolling",
        default_calm=False,
        sensitivity_alone=False,
    ),
)
BLOOM = MusicMode(
    "bloom",
    MusicCode.bloom,
    MusicPreset(MUSIC_PALETTE, {"no_rhythm_speed": 10, "rhythm_speed": 80}),
    palette_range=(1, 8),
    supports_calm=True,
    calm_settings={True: {"rhythm_speed": 20}, False: {"rhythm_speed": 80}},
    colour_modes=(),
    default_colour_mode=None,
    label="Bloom",
    default_calm=False,
    sensitivity_alone=False,
)
SHINY = MusicMode(
    "shiny",
    MusicCode.shiny,
    MusicPreset(MUSIC_PALETTE, {"minimum_brightness": 5, "maximum_brightness": 100, "speed": 10}),
    palette_range=(1, 8),
    supports_calm=True,
    calm_settings={
        True: {"minimum_brightness": 20, "maximum_brightness": 70},
        False: {"minimum_brightness": 5, "maximum_brightness": 100},
    },
    colour_modes=(),
    default_colour_mode=None,
    label="Shiny",
    default_calm=False,
    sensitivity_alone=False,
)

ENERGETIC_WITH_PALETTE = MusicMode(
    "energetic",
    MusicCode.energetic,
    MusicPreset(MUSIC_PALETTE, {"fixed_colour": 1, "colour_low_byte": RED[2]}),
    colour_modes=(),
    default_colour_mode=None,
    supports_calm=False,
    label="Energic",
    palette_range=(1, 8),
    default_calm=False,
    sensitivity_alone=False,
)


# Named like one of the made-up strip's scenes, so the effect list has to tell the two apart.
_STANDARD = tuple(
    replace(mode, label="Energetic") if mode.slug == "energetic" else mode for mode in STANDARD_MUSIC_MODES
)


def _piano_keys(lights: int) -> MusicMode:
    """Long strips all start with the same number of keys."""
    if lights >= LONG_STRIP_LIGHTS:
        keys = Span(low=9, high=(lights * 3 + 4) // 5, start=15)
    else:
        keys = Span(low=(lights + 1) // 2, high=lights, start=lights * 3 // 4)
    speed = 35 if lights > LONG_STRIP_LIGHTS else 10
    return piano_keys(lights, keys=keys, gradient=False, speed=speed, palette=MUSIC_PALETTE, colours=(1, 8))


def _day_and_night(lights: int) -> MusicMode:
    """Long strips all start with the same number of pieces."""
    pieces = 7 if lights >= LONG_STRIP_LIGHTS else lights // 2
    most = (lights + 4) // 5 if lights >= LONG_STRIP_LIGHTS else lights // 2
    count = Span(low=min(pieces, 1), high=most, start=min(pieces, most))
    return day_and_night(
        pieces, count=count, speed=Span(1, 100, 20), gradient=False, palette=MUSIC_PALETTE, colours=(1, 8)
    )


def strip_music(lights: int) -> tuple[MusicMode, ...]:
    return (
        *_STANDARD,
        separation(lights, point=Span(1, 5, 3), gradient=False, palette=MUSIC_PALETTE, colours=(1, 8)),
        hopping(lights, background=None, brightness=Span(0, 50, 25), palette=MUSIC_PALETTE, colours=(1, 8)),
        _piano_keys(lights),
        fountain(
            lights,
            fewest_pieces=1,
            direction="two_way",
            palette=MUSIC_PALETTE,
            directions=FOUNTAIN_DIRECTIONS,
            colours=(1, 8),
            direction_labels={"two_way": "Two-way"},
        ),
        _day_and_night(lights),
        BLOOM,
        SHINY,
    )
