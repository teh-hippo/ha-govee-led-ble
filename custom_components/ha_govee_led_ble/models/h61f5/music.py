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
    MusicMode("energetic", MusicCode.energetic),
    MusicMode("rhythm", MusicCode.rhythm, supports_calm=True),
    MusicMode("spectrum", MusicCode.spectrum),
    MusicMode("rolling", MusicCode.rolling),
)

_BLOOM = MusicMode(
    "bloom",
    MusicCode.bloom,
    MusicPreset(MUSIC_PALETTE, {"no_rhythm_speed": 10, "rhythm_speed": 80}),
    supports_calm=True,
    calm_settings={True: {"rhythm_speed": 20}, False: {"rhythm_speed": 80}},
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
)

_CODE = schema_root("h61f5").StripMode
_PALETTE = MusicPreset(MUSIC_PALETTE, {})

_OWN = counted_palette(
    MusicMode("splash", _CODE.splash, _PALETTE),
    MusicMode("orbit", _CODE.orbit, _PALETTE),
    MusicMode("ripple", _CODE.ripple, _PALETTE),
    MusicMode("spring", _CODE.spring, _PALETTE, palette_range=(2, 8)),
    MusicMode("meteor", _CODE.meteor, _PALETTE, palette_range=(4, 8)),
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
