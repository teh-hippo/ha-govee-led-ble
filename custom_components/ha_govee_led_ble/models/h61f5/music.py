"""The strip's music effects, for its light count."""

from ...protocol.frame import schema_root
from ..vocab import (
    MUSIC_PALETTE,
    MusicCode,
    MusicMode,
    MusicPreset,
    counted_palette,
    fountain,
    hopping,
    scaled_day_and_night,
    scaled_piano_keys,
    sensitivity_alone,
    separation,
)

_LIVE = (
    MusicMode(
        "energetic",
        MusicCode.energetic,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label="Energetic",
    ),
    MusicMode(
        "rhythm",
        MusicCode.rhythm,
        supports_calm=True,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        label="Rhythm",
    ),
    MusicMode(
        "spectrum",
        MusicCode.spectrum,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label="Spectrum",
    ),
    MusicMode(
        "rolling",
        MusicCode.rolling,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label="Rolling",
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
    label="Bloom",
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
    label="Shiny",
)

_CODE = schema_root("h61f5").StripMode
_PALETTE = MusicPreset(MUSIC_PALETTE, {})

_OWN = counted_palette(
    MusicMode(
        "splash",
        _CODE.splash,
        _PALETTE,
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label="Splash",
    ),
    MusicMode(
        "orbit",
        _CODE.orbit,
        _PALETTE,
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label="Orbit",
    ),
    MusicMode(
        "ripple",
        _CODE.ripple,
        _PALETTE,
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label="Ripple",
    ),
    MusicMode(
        "spring",
        _CODE.spring,
        _PALETTE,
        palette_range=(2, 8),
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label="Spring",
    ),
    MusicMode(
        "meteor",
        _CODE.meteor,
        _PALETTE,
        palette_range=(4, 8),
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label="Meteor",
    ),
)


def music(lights: int) -> tuple[MusicMode, ...]:
    return (
        *_LIVE,
        *sensitivity_alone(
            separation(lights),
            hopping(lights),
            scaled_piano_keys(lights),
            fountain(lights, fewest_pieces=1),
            scaled_day_and_night(lights),
            _BLOOM,
            _SHINY,
        ),
        *_OWN,
    )
