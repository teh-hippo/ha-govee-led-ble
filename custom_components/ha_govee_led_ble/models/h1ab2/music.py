"""The strip's music effects, for its light count."""

from ...protocol.writers.counted_palette_music import music_body, selector
from .. import music_labels
from ..vocab import (
    LONG_STRIP_LIGHTS,
    MUSIC_PALETTE,
    MusicCode,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    Span,
    counted_palette,
    day_and_night,
    fountain,
    hopping,
    panel_effect,
    piano_keys,
    replace,
    sensitivity_alone,
    separation,
)

FOUNTAIN_DIRECTIONS = ("clockwise", "counterclockwise", "two_way")

_LIVE = (
    MusicMode(
        "energetic",
        MusicCode.energetic,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label=music_labels.ENERGIC,
        default_calm=False,
        sensitivity_alone=False,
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


def _strip_day_and_night(lights: int) -> MusicMode:
    """Long strips start with more pieces the longer they are."""
    pieces = (lights * 7 + 49) // 50 if lights >= LONG_STRIP_LIGHTS else lights // 2
    most = (lights + 4) // 5 if lights >= LONG_STRIP_LIGHTS else lights // 2
    count = Span(low=min(pieces, 1), high=most, start=min(pieces, most))
    speed = Span(1, 50, 20 if lights >= LONG_STRIP_LIGHTS else 10)
    return day_and_night(pieces, count=count, speed=speed, gradient=False, palette=MUSIC_PALETTE, colours=(1, 8))


def _day_and_night(lights: int) -> MusicMode:
    """It starts faster than on other strips and takes a wider speed range."""
    mode = _strip_day_and_night(lights)
    assert mode.preset
    return replace(
        mode,
        preset=MusicPreset(mode.preset.palette, {**mode.preset.settings, "speed": 50}),
        parameters={**mode.parameters, "speed": MusicParameterSpec("number", 50, 1, 100, counted=False)},
    )


def _piano_keys(lights: int) -> MusicMode:
    """Long strips start with more keys the longer they are."""
    if lights >= LONG_STRIP_LIGHTS:
        keys = Span(low=9, high=(lights * 3 + 4) // 5, start=(lights * 3 + 9) // 10)
    else:
        keys = Span(low=(lights + 1) // 2, high=lights, start=(lights * 3 + 3) // 4)
    speed = 35 if lights >= LONG_STRIP_LIGHTS else 10
    return piano_keys(lights, keys=keys, gradient=False, speed=speed, palette=MUSIC_PALETTE, colours=(1, 8))


def music(lights: int) -> tuple[MusicMode, ...]:
    return (
        *_LIVE,
        *sensitivity_alone(
            separation(lights, point=Span(1, 5, 3), gradient=False, palette=MUSIC_PALETTE, colours=(1, 8)),
            hopping(lights, background=None, brightness=Span(0, 50, 25), palette=MUSIC_PALETTE, colours=(1, 8)),
            replace(_piano_keys(lights), code=MusicCode.piano_keys_alternate),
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
            _BLOOM,
            _SHINY,
        ),
        *counted_palette(
            panel_effect("splash", music_labels.SPLASH, palette=MUSIC_PALETTE, colours=(1, 8)),
            panel_effect("orbit", music_labels.ORBIT, palette=MUSIC_PALETTE, colours=(1, 8)),
            panel_effect("ripple", music_labels.UFO, palette=MUSIC_PALETTE, colours=(1, 8)),
            panel_effect("spring", music_labels.SPRING, palette=MUSIC_PALETTE, colours=(1, 8)),
            panel_effect("meteor", music_labels.LUMINOUS, palette=MUSIC_PALETTE, colours=(1, 8)),
            upload=music_body,
            starts=selector,
        ),
    )
