"""The backlight's music modes."""

from ...protocol.frame import schema_root
from ..vocab import MUSIC_PALETTE, Music, MusicMode, MusicParameterSpec, MusicPreset

_WIRE = schema_root("h1771")

_PALETTE = MusicPreset(MUSIC_PALETTE, {})

_STYLE = {
    "style": MusicParameterSpec.choice(
        _WIRE.BacklightStyle.soft,
        _WIRE.BacklightStyle.dynamic,
        _WIRE.BacklightStyle.soft,
    )
}

MUSIC = Music(
    body_format="counted_palette",
    modes=(
        MusicMode(
            "rhythm",
            _WIRE.BacklightMode.rhythm,
            MusicPreset(MUSIC_PALETTE, {"style": _WIRE.BacklightStyle.soft}),
            parameters=_STYLE,
        ),
        MusicMode("expansion", _WIRE.BacklightMode.expansion, _PALETTE),
        MusicMode("piano", _WIRE.BacklightMode.piano, _PALETTE, palette_range=(2, 8)),
        MusicMode("pulse", _WIRE.BacklightMode.pulse, _PALETTE),
        MusicMode("flowing", _WIRE.BacklightMode.flowing, _PALETTE, palette_range=(2, 8)),
        MusicMode("rolling", _WIRE.BacklightMode.rolling, _PALETTE),
    ),
)
