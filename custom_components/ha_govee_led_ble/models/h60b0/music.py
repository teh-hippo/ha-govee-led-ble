"""The side and top music modes."""

from ..vocab import MUSIC_PALETTE, CountedPaletteMusic, Music, MusicMode, MusicParameterSpec, MusicPreset

_PALETTE = MusicPreset(MUSIC_PALETTE, {})

_CALM = MusicPreset(MUSIC_PALETTE, {"style": CountedPaletteMusic.MusicStyle.soft})

_STYLE = {"style": MusicParameterSpec.choice(CountedPaletteMusic.MusicStyle.soft)}

MUSIC = Music(
    body_format="counted_palette",
    modes=(
        MusicMode("stippling", CountedPaletteMusic.SideMode.stippling, _PALETTE),
        MusicMode("bloom", CountedPaletteMusic.SideMode.bloom, _CALM, parameters=_STYLE, palette_range=(2, 8)),
        MusicMode("shiny", CountedPaletteMusic.SideMode.shiny, _CALM, parameters=_STYLE),
        MusicMode("rhythm", CountedPaletteMusic.SideMode.rhythm, MusicPreset(MUSIC_PALETTE, {"gradient": 1})),
        MusicMode("flowing_light", CountedPaletteMusic.SideMode.flowing_light, _PALETTE, palette_range=(2, 8)),
        MusicMode("luminous", CountedPaletteMusic.SideMode.luminous, _PALETTE, palette_range=(4, 8)),
        MusicMode(
            "hopping",
            CountedPaletteMusic.SideMode.hopping,
            MusicPreset(
                MUSIC_PALETTE,
                {
                    "base_colour": (0, 0, 0),
                    "relative_brightness": 25,
                    "speed": 98,
                    "length_min": 1,
                    "length_max": 3,
                    "count_min": 2,
                    "count_max": 4,
                },
            ),
        ),
        MusicMode(
            "combined",
            CountedPaletteMusic.SideMode.combined,
            MusicPreset(
                MUSIC_PALETTE,
                {"side": CountedPaletteMusic.SideMode.bloom, "top": CountedPaletteMusic.SideMode.stippling},
            ),
            paired=True,
        ),
    ),
)
