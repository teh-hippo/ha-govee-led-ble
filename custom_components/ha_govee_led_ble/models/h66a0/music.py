"""The camera backlight's music modes."""

from ...protocol.frame import schema_root
from ..vocab import (
    MUSIC_PALETTE,
    STANDARD_MUSIC_MODES,
    Music,
    MusicMode,
    MusicModeOverride,
    MusicParameterSpec,
    MusicPreset,
    Recipe,
    RgbicMusicOptions,
)

_WIRE = schema_root("h66a0")

_CHANGE = _WIRE.ColourChange

MUSIC = Music(
    companion_sensitivity_only=True,
    modes=(
        *STANDARD_MUSIC_MODES,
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
    ),
    recipe=Recipe.RGBIC,
    rgbic=RgbicMusicOptions(
        scaled_piano=True,
        scaled_day_and_night=True,
        zero_fountain_pieces=True,
        include_shiny=False,
        soft_start=True,
    ),
    mode_overrides={"energetic": MusicModeOverride(colour_modes=("auto", "specified"), default_colour_mode="auto")},
)
