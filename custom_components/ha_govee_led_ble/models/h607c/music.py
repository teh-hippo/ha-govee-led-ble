"""The pole and base music modes."""

from ..vocab import MUSIC_PALETTE, NO_COLOUR, CountedPaletteMusic, Music, MusicMode, MusicParameterSpec, MusicPreset

_PALETTE = MusicPreset(MUSIC_PALETTE, {})

_SOFT_PALETTE = MusicPreset(
    (
        (255, 100, 100),
        (255, 125, 10),
        (255, 255, 10),
        (30, 255, 30),
        (10, 255, 255),
        (5, 10, 255),
        (200, 20, 255),
    ),
    {},
)

_PART_MODES = ("touching", "rhythm", "hopping", "fusion", "luminous", "fantasy", "stippling", "splash", "spring")

_PART_CODES = tuple(CountedPaletteMusic.PoleMode[slug] for slug in _PART_MODES)

MUSIC = Music(
    body_format="counted_palette",
    modes=(
        MusicMode(
            "paired",
            CountedPaletteMusic.PoleMode.paired,
            MusicPreset(
                MUSIC_PALETTE,
                {"pole": CountedPaletteMusic.PoleMode.hopping, "base": CountedPaletteMusic.PoleMode.rhythm},
            ),
            paired=True,
            parameters={
                "pole": MusicParameterSpec.choice(CountedPaletteMusic.PoleMode.hopping, *_PART_CODES),
                "base": MusicParameterSpec.choice(CountedPaletteMusic.PoleMode.rhythm, *_PART_CODES),
            },
        ),
        MusicMode(
            "touching",
            CountedPaletteMusic.PoleMode.touching,
            MusicPreset(MUSIC_PALETTE, {"style": 1}),
            palette_range=(2, 8),
        ),
        MusicMode(
            "rhythm",
            CountedPaletteMusic.PoleMode.rhythm,
            MusicPreset(MUSIC_PALETTE, {"style": 0, "gradient": 1, "colour": 0}),
            paired_preset=MusicPreset(MUSIC_PALETTE, {"style": 0, "gradient": 0, "colour": 0}),
            palette_range=(2, 8),
        ),
        MusicMode(
            "hopping",
            CountedPaletteMusic.PoleMode.hopping,
            MusicPreset(
                MUSIC_PALETTE,
                {
                    "base_colour": NO_COLOUR,
                    "relative_brightness": 25,
                    "speed": 98,
                    "length_min": 1,
                    "length_max": 3,
                    "count_min": 18,
                    "count_max": 58,
                },
            ),
            parameters={
                "base_colour": MusicParameterSpec("colour", NO_COLOUR),
                "relative_brightness": MusicParameterSpec("number", 25, minimum=0, maximum=50),
            },
        ),
        MusicMode("fusion", CountedPaletteMusic.PoleMode.fusion, _PALETTE, palette_range=(2, 8)),
        MusicMode(
            "luminous",
            CountedPaletteMusic.PoleMode.luminous,
            MusicPreset(MUSIC_PALETTE, {"point": 3, "gradient": 0}),
            palette_range=(4, 8),
        ),
        MusicMode("fantasy", CountedPaletteMusic.PoleMode.fantasy, _PALETTE),
        MusicMode("stippling", CountedPaletteMusic.PoleMode.stippling, _SOFT_PALETTE),
        MusicMode("splash", CountedPaletteMusic.PoleMode.splash, _SOFT_PALETTE),
        MusicMode("spring", CountedPaletteMusic.PoleMode.spring, _PALETTE, palette_range=(2, 8)),
    ),
)
