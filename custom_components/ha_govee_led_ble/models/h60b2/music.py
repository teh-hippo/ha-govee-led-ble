"""The lamp heads' music modes."""

from ...protocol.frame import schema_root
from ..vocab import MUSIC_PALETTE, NO_COLOUR, Music, MusicMode, MusicParameterSpec, MusicPreset

_WIRE = schema_root("h60b2")

_PALETTE = MusicPreset(MUSIC_PALETTE, {})

_STYLE = MusicPreset(MUSIC_PALETTE, {"style": _WIRE.MusicStyle.dynamic})

_STYLE_PARAMETERS = {"style": MusicParameterSpec.choice(_WIRE.MusicStyle.dynamic)}

MUSIC = Music(
    body_format="counted_palette",
    modes=(
        MusicMode("stippling", _WIRE.HeadsMode.stippling, _PALETTE),
        MusicMode("rhythm", _WIRE.HeadsMode.rhythm, _STYLE, parameters=_STYLE_PARAMETERS),
        MusicMode(
            "hopping",
            _WIRE.HeadsMode.hopping,
            MusicPreset(MUSIC_PALETTE, {"base_colour": NO_COLOUR, "relative_brightness": 25}),
            parameters={
                "base_colour": MusicParameterSpec("colour", NO_COLOUR),
                "relative_brightness": MusicParameterSpec("number", 25, minimum=1, maximum=100),
            },
        ),
        MusicMode("colourful", _WIRE.HeadsMode.colourful, _PALETTE, palette_range=(2, 8)),
        MusicMode("luminous", _WIRE.HeadsMode.luminous, _PALETTE, palette_range=(4, 8)),
        MusicMode("rolling", _WIRE.HeadsMode.rolling, _PALETTE),
        MusicMode(
            "bloom",
            _WIRE.HeadsMode.bloom,
            _STYLE,
            parameters=_STYLE_PARAMETERS,
            palette_range=(2, 8),
        ),
    ),
)
