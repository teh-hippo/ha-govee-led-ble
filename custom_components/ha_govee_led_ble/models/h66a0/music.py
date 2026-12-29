"""The camera backlight's music modes."""

from ...protocol.frame import schema_root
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
    piano_keys,
    sensitivity_alone,
    separation,
)

FOUNTAIN_DIRECTIONS = ("clockwise", "counterclockwise", "two_way")

_WIRE = schema_root("h66a0")

_BLOOM = MusicMode(
    "bloom",
    MusicCode.bloom,
    MusicPreset(MUSIC_PALETTE, {"no_rhythm_speed": 10, "rhythm_speed": 80}),
    supports_calm=True,
    default_calm=True,
    calm_settings={True: {"rhythm_speed": 20}, False: {"rhythm_speed": 80}},
    colour_modes=(),
    default_colour_mode=None,
    label=music_labels.BLOOM,
    palette_range=(1, 8),
    sensitivity_alone=False,
)

_CHANGE = _WIRE.ColourChange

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
        default_calm=True,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        label=music_labels.RHYTHM,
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
_OWN = counted_palette(
    MusicMode(
        "splash",
        _WIRE.CameraMode.splash,
        MusicPreset(MUSIC_PALETTE, {}),
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.SPLASH,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "spring",
        _WIRE.CameraMode.spring,
        MusicPreset(MUSIC_PALETTE, {}),
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.SPRING,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "painting",
        _WIRE.CameraMode.painting,
        MusicPreset(MUSIC_PALETTE, {"colour_change": _CHANGE.multi}),
        parameters={"colour_change": MusicParameterSpec.choice(_CHANGE.multi, _CHANGE.single, _CHANGE.multi)},
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.COLOR_PAINTING,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "beat",
        _WIRE.CameraMode.beat,
        MusicPreset(MUSIC_PALETTE, {"direction": _WIRE.BeatDirection.clockwise}),
        parameters={
            "direction": MusicParameterSpec.choice(
                _WIRE.BeatDirection.clockwise,
                _WIRE.BeatDirection.clockwise,
                _WIRE.BeatDirection.counterclockwise,
                _WIRE.BeatDirection.centre,
            )
        },
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.BEAT,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "windmill",
        _WIRE.CameraMode.windmill,
        MusicPreset(MUSIC_PALETTE, {}),
        palette_range=(2, 8),
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.WINDMILL,
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "flowing_light",
        _WIRE.CameraMode.flowing_light,
        MusicPreset(MUSIC_PALETTE, {"direction": _WIRE.FlowDirection.right}),
        parameters={
            "direction": MusicParameterSpec.choice(
                _WIRE.FlowDirection.right, _WIRE.FlowDirection.left, _WIRE.FlowDirection.right
            )
        },
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.FLOWING_LIGHT,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=False,
    ),
    upload=music_body,
    starts=selector,
)


def _piano_keys(lights: int) -> MusicMode:
    """Long strips start with more keys the longer they are."""
    if lights >= LONG_STRIP_LIGHTS:
        keys = Span(low=9, high=(lights * 3 + 4) // 5, start=(lights * 3 + 9) // 10)
    else:
        keys = Span(low=(lights + 1) // 2, high=lights, start=(lights * 3 + 3) // 4)
    speed = 35 if lights >= LONG_STRIP_LIGHTS else 10
    return piano_keys(lights, keys=keys, gradient=False, speed=speed, palette=MUSIC_PALETTE, colours=(1, 8))


def _day_and_night(lights: int) -> MusicMode:
    """Long strips start with more pieces the longer they are."""
    pieces = (lights * 7 + 49) // 50 if lights >= LONG_STRIP_LIGHTS else lights // 2
    most = (lights + 4) // 5 if lights >= LONG_STRIP_LIGHTS else lights // 2
    count = Span(low=min(pieces, 1), high=most, start=min(pieces, most))
    speed = Span(1, 50, 20 if lights >= LONG_STRIP_LIGHTS else 10)
    return day_and_night(pieces, count=count, speed=speed, gradient=False, palette=MUSIC_PALETTE, colours=(1, 8))


def music(lights: int) -> tuple[MusicMode, ...]:
    return (
        *_LIVE,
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
            _BLOOM,
        ),
        *_OWN,
    )
