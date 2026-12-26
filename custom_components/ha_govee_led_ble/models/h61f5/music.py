"""The strip's music effects, for its light count."""

from ...protocol.frame import schema_root
from ..vocab import (
    BLOOM,
    MUSIC_PALETTE,
    SHINY,
    STANDARD_MUSIC_MODES,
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
    _energetic, *inline = STANDARD_MUSIC_MODES
    return (
        MusicMode("energetic", MusicCode.energetic),
        *inline,
        *sensitivity_alone(
            separation(lights),
            hopping(lights),
            scaled_piano_keys(lights),
            fountain(lights, fewest_pieces=1),
            scaled_day_and_night(lights),
            BLOOM,
            SHINY,
        ),
        *_OWN,
    )
