"""The backlight's music modes."""

from ..vocab import MUSIC_PALETTE, CountedPaletteMusic, Music, MusicMode, MusicParameterSpec, MusicPreset

_PALETTE = MusicPreset(MUSIC_PALETTE, {})

_STYLE = {
    "style": MusicParameterSpec.choice(
        CountedPaletteMusic.BacklightStyle.soft,
        CountedPaletteMusic.BacklightStyle.dynamic,
        CountedPaletteMusic.BacklightStyle.soft,
    )
}

MUSIC = Music(
    body_format="counted_palette",
    modes=(
        MusicMode(
            "rhythm",
            CountedPaletteMusic.BacklightMode.rhythm,
            MusicPreset(MUSIC_PALETTE, {"style": CountedPaletteMusic.BacklightStyle.soft}),
            parameters=_STYLE,
        ),
        MusicMode("expansion", CountedPaletteMusic.BacklightMode.expansion, _PALETTE),
        MusicMode("piano", CountedPaletteMusic.BacklightMode.piano, _PALETTE, palette_range=(2, 8)),
        MusicMode("pulse", CountedPaletteMusic.BacklightMode.pulse, _PALETTE),
        MusicMode("flowing", CountedPaletteMusic.BacklightMode.flowing, _PALETTE, palette_range=(2, 8)),
        MusicMode("rolling", CountedPaletteMusic.BacklightMode.rolling, _PALETTE),
    ),
)
