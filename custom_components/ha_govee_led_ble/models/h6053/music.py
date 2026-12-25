"""Music for the pair of bars."""

from ...protocol.writers import paired_colour
from ..vocab import (
    BLUE,
    GREEN,
    MUSIC_PALETTE,
    RED,
    BarMask,
    EarlyBarCode,
    Music,
    MusicCode,
    MusicMode,
    MusicModeOverride,
    MusicPreset,
)

early_selector = paired_colour.legacy_music

_TARGETS = {target.name: target for target in BarMask}

_BASE_MODES = (
    MusicMode("energetic", MusicCode.energetic, colour_targets=_TARGETS),
    MusicMode("rhythm", MusicCode.rhythm, supports_calm=True, colour_targets=_TARGETS),
    MusicMode("impact", MusicCode.impact, colour_targets=_TARGETS),
    MusicMode("spray", MusicCode.spray, colour_targets=_TARGETS),
)

_EARLY_CODES = {
    "energetic": MusicModeOverride(code=EarlyBarCode.energetic),
    "rhythm": MusicModeOverride(code=EarlyBarCode.rhythm),
    "impact": MusicModeOverride(code=EarlyBarCode.impact),
    "spray": MusicModeOverride(code=EarlyBarCode.spray),
}

_EXTENDED_MODES = (
    *_BASE_MODES,
    MusicMode("beat", MusicCode.beat_palette, MusicPreset((RED, GREEN, BLUE), {}), palette_range=(2, 8)),
    MusicMode("torch", MusicCode.torch, MusicPreset(MUSIC_PALETTE, {})),
    MusicMode("rainbow_ring", MusicCode.shiny_palette, MusicPreset(MUSIC_PALETTE, {}), palette_range=(6, 8)),
    MusicMode("glitter", MusicCode.glitter_palette, MusicPreset(MUSIC_PALETTE, {})),
)


def music(*, extended: bool, early: bool) -> Music:
    return Music(modes=_EXTENDED_MODES if extended else _BASE_MODES, mode_overrides=_EARLY_CODES if early else {})
