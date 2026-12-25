"""The curtain's music modes."""

from ..vocab import BLUE, MUSIC_PALETTE, CountedPaletteMusic, Music, MusicMode, MusicParameterSpec, MusicPreset

_MODE = CountedPaletteMusic.CurtainMode

_LEFT = CountedPaletteMusic.FlowDirection.left

_MIXED = CountedPaletteMusic.Outline.mixed

_RANDOM = CountedPaletteMusic.MistPosition.random

_UP = CountedPaletteMusic.VerticalDirection.up

_MODES = (
    MusicMode(
        "meteor_shower",
        _MODE.meteor_shower,
        MusicPreset(MUSIC_PALETTE, {"direction": _LEFT}),
        parameters={"direction": MusicParameterSpec.choice(_LEFT)},
    ),
    MusicMode("cross_star", _MODE.cross_star, MusicPreset(MUSIC_PALETTE, {})),
    MusicMode(
        "dream_colour",
        _MODE.dream_colour,
        MusicPreset(MUSIC_PALETTE, {"shape": _MIXED}),
        parameters={"shape": MusicParameterSpec.choice(_MIXED)},
    ),
    MusicMode(
        "floating_mist",
        _MODE.floating_mist,
        MusicPreset(MUSIC_PALETTE, {"position": _RANDOM}),
        parameters={"position": MusicParameterSpec.choice(_RANDOM)},
    ),
    MusicMode(
        "spectrum",
        _MODE.spectrum,
        MusicPreset(MUSIC_PALETTE, {"ball_colour": (255, 255, 255), "direction": _UP, "colourful_effect": 1}),
        parameters={
            "direction": MusicParameterSpec.choice(_UP),
            "colourful_effect": MusicParameterSpec("switch", True),
            "ball_colour": MusicParameterSpec("colour", (255, 255, 255)),
        },
    ),
    MusicMode("falling_sand", _MODE.falling_sand, MusicPreset(MUSIC_PALETTE, {})),
)

_EXTENDED = (
    *_MODES,
    MusicMode("colour_flip", _MODE.colour_flip, MusicPreset(MUSIC_PALETTE, {})),
    MusicMode(
        "christmas_night",
        _MODE.christmas_night,
        MusicPreset(MUSIC_PALETTE, {"base_colour": BLUE}),
        parameters={"base_colour": MusicParameterSpec("colour", BLUE)},
    ),
)

MUSIC = Music(body_format="counted_palette", modes=_MODES)
EXTENDED_MUSIC = Music(body_format="counted_palette", modes=_EXTENDED)
