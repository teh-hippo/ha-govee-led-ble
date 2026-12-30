"""Music effects for made-up strips."""

from dataclasses import replace

from custom_components.ha_govee_led_ble.models.music import BY_LAMP
from custom_components.ha_govee_led_ble.models.vocab import (
    RED,
    MusicCode,
    MusicMode,
    MusicPreset,
    Span,
)
from custom_components.ha_govee_led_ble.protocol.writers import effect_bodies
from tests.lamps.recipes import (
    LONG_STRIP,
    MUSIC_PALETTE,
    day_and_night_mode,
    fountain_mode,
    hopping_mode,
    piano_mode,
    separation_mode,
)

STANDARD_MUSIC_MODES = (
    MusicMode(
        "energetic",
        MusicCode.energetic,
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label="Energic",
        default_calm=False,
        sensitivity_alone=False,
        starts=BY_LAMP,
    ),
    MusicMode(
        "rhythm",
        MusicCode.rhythm,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        style_labels=("Dynamic", "Soft"),
        label="Rhythm",
        default_calm=False,
        sensitivity_alone=False,
        default_colour=RED,
        starts=BY_LAMP,
    ),
    MusicMode(
        "spectrum",
        MusicCode.spectrum,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        style_labels=None,
        label="Spectrum",
        default_calm=False,
        sensitivity_alone=False,
        default_colour=RED,
        starts=BY_LAMP,
    ),
    MusicMode(
        "rolling",
        MusicCode.rolling,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        style_labels=None,
        label="Rolling",
        default_calm=False,
        sensitivity_alone=False,
        default_colour=RED,
        starts=BY_LAMP,
    ),
)
BLOOM = MusicMode(
    "bloom",
    MusicCode.bloom,
    MusicPreset(MUSIC_PALETTE, {"no_rhythm_speed": 10, "rhythm_speed": 80}),
    palette_range=(1, 8),
    style_labels=("Dynamic", "Soft"),
    calm_settings={True: {"rhythm_speed": 20}, False: {"rhythm_speed": 80}},
    colour_modes=(),
    default_colour_mode=None,
    label="Bloom",
    default_calm=False,
    sensitivity_alone=False,
    upload=effect_bodies.music_body,
    starts=BY_LAMP,
)
SHINY = MusicMode(
    "shiny",
    MusicCode.shiny,
    MusicPreset(MUSIC_PALETTE, {"minimum_brightness": 5, "maximum_brightness": 100, "speed": 10}),
    palette_range=(1, 8),
    style_labels=("Dynamic", "Soft"),
    calm_settings={
        True: {"minimum_brightness": 20, "maximum_brightness": 70},
        False: {"minimum_brightness": 5, "maximum_brightness": 100},
    },
    colour_modes=(),
    default_colour_mode=None,
    label="Shiny",
    default_calm=False,
    sensitivity_alone=False,
    upload=effect_bodies.music_body,
    starts=BY_LAMP,
)

ENERGETIC_WITH_PALETTE = MusicMode(
    "energetic",
    MusicCode.energetic,
    MusicPreset(MUSIC_PALETTE, {"fixed_colour": 1, "colour_low_byte": RED[2]}),
    colour_modes=(),
    default_colour_mode=None,
    style_labels=None,
    label="Energic",
    palette_range=(1, 8),
    default_calm=False,
    sensitivity_alone=False,
    upload=effect_bodies.music_body,
    starts=BY_LAMP,
)


# Named like one of the made-up strip's scenes, so the effect list has to tell the two apart.
_STANDARD = tuple(
    replace(mode, label="Energetic") if mode.slug == "energetic" else mode for mode in STANDARD_MUSIC_MODES
)


def _piano_keys(lights: int) -> MusicMode:
    """Long strips all start with the same number of keys."""
    if lights >= LONG_STRIP:
        keys = Span(low=9, high=(lights * 3 + 4) // 5, start=15)
    else:
        keys = Span(low=(lights + 1) // 2, high=lights, start=lights * 3 // 4)
    speed = 35 if lights > LONG_STRIP else 10
    return piano_mode(lights, keys=keys, speed=speed)


def _day_and_night(lights: int) -> MusicMode:
    """Long strips all start with the same number of pieces."""
    pieces = 7 if lights >= LONG_STRIP else lights // 2
    most = (lights + 4) // 5 if lights >= LONG_STRIP else lights // 2
    count = Span(low=min(pieces, 1), high=most, start=min(pieces, most))
    return day_and_night_mode(pieces, count=count, speed=Span(1, 100, 20))


def strip_music(lights: int) -> tuple[MusicMode, ...]:
    return (
        *_STANDARD,
        separation_mode(lights),
        hopping_mode(lights),
        _piano_keys(lights),
        fountain_mode(lights),
        _day_and_night(lights),
        BLOOM,
        SHINY,
    )
