"""Music modes with their heavy bass switch."""

from ..vocab import (
    BLUE,
    GREEN,
    MUSIC_PALETTE,
    RED,
    CountedPaletteMusic,
    Music,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
)

_BASS = {"heavy_bass": MusicParameterSpec("switch", False)}

_PALETTE = MusicPreset(MUSIC_PALETTE, {"heavy_bass": 0})

_DYNAMIC = CountedPaletteMusic.MusicStyle.dynamic

_MODES = CountedPaletteMusic.BarMode

MUSIC = Music(
    body_format="counted_palette",
    modes=(
        MusicMode("energetic", _MODES.energetic, _PALETTE, parameters=_BASS),
        MusicMode(
            "rhythm",
            _MODES.rhythm,
            MusicPreset(MUSIC_PALETTE, {"style": _DYNAMIC, "heavy_bass": 0}),
            parameters={"style": MusicParameterSpec.choice(_DYNAMIC), **_BASS},
        ),
        MusicMode("jumping_ball", _MODES.jumping_ball, _PALETTE, parameters=_BASS, palette_range=(3, 8)),
        MusicMode("luminous", _MODES.luminous, _PALETTE, parameters=_BASS),
        MusicMode("beat", _MODES.beat, MusicPreset((RED, GREEN, BLUE), {"heavy_bass": 0}), parameters=_BASS),
        MusicMode("torch", _MODES.torch, _PALETTE, parameters=_BASS),
        MusicMode("rainbow_ring", _MODES.rainbow_ring, _PALETTE, parameters=_BASS),
        MusicMode("glitter", _MODES.glitter, _PALETTE, parameters=_BASS),
    ),
)
