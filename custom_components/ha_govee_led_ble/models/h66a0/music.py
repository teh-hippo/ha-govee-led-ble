"""The camera backlight's music modes."""

from ...protocol.frame import schema_root
from ..vocab import (
    BLOOM,
    MUSIC_PALETTE,
    MusicCode,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    fountain,
    hopping,
    replace,
    scaled_day_and_night,
    scaled_piano_keys,
    sensitivity_alone,
    separation,
)

_WIRE = schema_root("h66a0")

_CHANGE = _WIRE.ColourChange

_LIVE = (
    MusicMode("energetic", MusicCode.energetic),
    MusicMode("rhythm", MusicCode.rhythm, supports_calm=True, default_calm=True),
    MusicMode("spectrum", MusicCode.spectrum),
    MusicMode("rolling", MusicCode.rolling),
)
_OWN = (
    MusicMode("splash", _WIRE.CameraMode.splash, MusicPreset(MUSIC_PALETTE, {}), counted_palette=True),
    MusicMode("spring", _WIRE.CameraMode.spring, MusicPreset(MUSIC_PALETTE, {}), counted_palette=True),
    MusicMode(
        "painting",
        _WIRE.CameraMode.painting,
        MusicPreset(MUSIC_PALETTE, {"colour_change": _CHANGE.multi}),
        parameters={"colour_change": MusicParameterSpec.choice(_CHANGE.multi, _CHANGE.single, _CHANGE.multi)},
        counted_palette=True,
    ),
    MusicMode(
        "beat",
        _WIRE.CameraMode.beat,
        MusicPreset(MUSIC_PALETTE, {"direction": _WIRE.BeatDirection.clockwise}),
        parameters={"direction": MusicParameterSpec.choice(_WIRE.BeatDirection.clockwise)},
        counted_palette=True,
    ),
    MusicMode(
        "windmill",
        _WIRE.CameraMode.windmill,
        MusicPreset(MUSIC_PALETTE, {}),
        palette_range=(2, 8),
        counted_palette=True,
    ),
    MusicMode(
        "flowing_light",
        _WIRE.CameraMode.flowing_light,
        MusicPreset(MUSIC_PALETTE, {"direction": _WIRE.FlowDirection.right}),
        parameters={"direction": MusicParameterSpec.choice(_WIRE.FlowDirection.right)},
        counted_palette=True,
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
            replace(BLOOM, default_calm=True),
        ),
        *_OWN,
    )
