"""The panel's music effects, for its light count."""

from .. import music_labels
from ..vocab import (
    MUSIC_PALETTE,
    MusicCode,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    counted_palette,
    fountain,
    hopping,
    panel_effect,
    replace,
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
        label=music_labels.ENERGIC,
    ),
    MusicMode(
        "rhythm",
        MusicCode.rhythm,
        supports_calm=True,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        label=music_labels.RHYTHM,
    ),
    MusicMode(
        "spectrum",
        MusicCode.spectrum,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label=music_labels.SPECTRUM,
    ),
    MusicMode(
        "rolling",
        MusicCode.rolling,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label=music_labels.ROLLING,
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
)


def _day_and_night(lights: int) -> MusicMode:
    """It starts faster than on other strips and takes a wider speed range."""
    mode = scaled_day_and_night(lights)
    assert mode.preset
    return replace(
        mode,
        preset=MusicPreset(mode.preset.palette, {**mode.preset.settings, "speed": 50}),
        parameters={**mode.parameters, "speed": MusicParameterSpec("number", 50, 1, 100)},
    )


def music(lights: int) -> tuple[MusicMode, ...]:
    return (
        *_LIVE,
        *sensitivity_alone(
            separation(lights),
            hopping(lights),
            replace(scaled_piano_keys(lights), code=MusicCode.piano_keys_alternate),
            fountain(lights, fewest_pieces=0),
            _day_and_night(lights),
            _BLOOM,
            _SHINY,
        ),
        *counted_palette(
            panel_effect("splash", music_labels.SPLASH),
            panel_effect("orbit", music_labels.ORBIT),
            panel_effect("ripple", music_labels.UFO),
            panel_effect("spring", music_labels.SPRING),
            panel_effect("meteor", music_labels.LUMINOUS),
        ),
    )
