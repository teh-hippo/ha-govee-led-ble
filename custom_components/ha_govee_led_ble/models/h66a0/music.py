"""The camera backlight's music modes."""

from ...protocol.frame import schema_root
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
    scaled_day_and_night,
    scaled_piano_keys,
    sensitivity_alone,
    separation,
)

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
    ),
    MusicMode(
        "rhythm",
        MusicCode.rhythm,
        supports_calm=True,
        default_calm=True,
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
_OWN = counted_palette(
    MusicMode(
        "splash",
        _WIRE.CameraMode.splash,
        MusicPreset(MUSIC_PALETTE, {}),
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.SPLASH,
    ),
    MusicMode(
        "spring",
        _WIRE.CameraMode.spring,
        MusicPreset(MUSIC_PALETTE, {}),
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.SPRING,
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
    ),
    MusicMode(
        "beat",
        _WIRE.CameraMode.beat,
        MusicPreset(MUSIC_PALETTE, {"direction": _WIRE.BeatDirection.clockwise}),
        parameters={"direction": MusicParameterSpec.choice(_WIRE.BeatDirection.clockwise)},
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.BEAT,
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
    ),
    MusicMode(
        "flowing_light",
        _WIRE.CameraMode.flowing_light,
        MusicPreset(MUSIC_PALETTE, {"direction": _WIRE.FlowDirection.right}),
        parameters={"direction": MusicParameterSpec.choice(_WIRE.FlowDirection.right)},
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.FLOWING_LIGHT,
    ),
)


def music(lights: int) -> tuple[MusicMode, ...]:
    return (
        *_LIVE,
        *sensitivity_alone(
            separation(lights),
            hopping(lights),
            scaled_piano_keys(lights),
            fountain(lights, fewest_pieces=0),
            scaled_day_and_night(lights),
            _BLOOM,
        ),
        *_OWN,
    )
