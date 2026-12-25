"""The lamp heads' music modes."""

from ..vocab import MUSIC_PALETTE, NO_COLOUR, CountedPaletteMusic, Music, MusicMode, MusicParameterSpec, MusicPreset

_PALETTE = MusicPreset(MUSIC_PALETTE, {})

_STYLE = MusicPreset(MUSIC_PALETTE, {"style": CountedPaletteMusic.MusicStyle.dynamic})

_STYLE_PARAMETERS = {"style": MusicParameterSpec.choice(CountedPaletteMusic.MusicStyle.dynamic)}

MUSIC = Music(
    body_format="counted_palette",
    modes=(
        MusicMode("stippling", CountedPaletteMusic.HeadsMode.stippling, _PALETTE),
        MusicMode("rhythm", CountedPaletteMusic.HeadsMode.rhythm, _STYLE, parameters=_STYLE_PARAMETERS),
        MusicMode(
            "hopping",
            CountedPaletteMusic.HeadsMode.hopping,
            MusicPreset(MUSIC_PALETTE, {"base_colour": NO_COLOUR, "relative_brightness": 25}),
            parameters={
                "base_colour": MusicParameterSpec("colour", NO_COLOUR),
                "relative_brightness": MusicParameterSpec("number", 25, minimum=1, maximum=100),
            },
        ),
        MusicMode("colourful", CountedPaletteMusic.HeadsMode.colourful, _PALETTE, palette_range=(2, 8)),
        MusicMode("luminous", CountedPaletteMusic.HeadsMode.luminous, _PALETTE, palette_range=(4, 8)),
        MusicMode("rolling", CountedPaletteMusic.HeadsMode.rolling, _PALETTE),
        MusicMode(
            "bloom",
            CountedPaletteMusic.HeadsMode.bloom,
            _STYLE,
            parameters=_STYLE_PARAMETERS,
            palette_range=(2, 8),
        ),
    ),
)
