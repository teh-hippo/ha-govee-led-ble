"""The bulb string's music modes."""

from ..vocab import (
    MUSIC_PALETTE,
    NO_COLOUR,
    STANDARD_MUSIC_MODES,
    BulbMusic,
    Music,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    Recipe,
    replace,
)


def _mode(slug: str, limits: tuple[int, int] = (1, 8), **settings: int | tuple[int, int, int]) -> MusicMode:
    return MusicMode(
        slug,
        BulbMusic.ModeCode[slug],
        MusicPreset(MUSIC_PALETTE[: limits[1]], settings),
        counted_palette=True,
        palette_range=limits,
        colour_modes=(),
        default_colour_mode=None,
    )


_ROLLING = MusicParameterSpec.choice(
    BulbMusic.Direction.spread, BulbMusic.Direction.left, BulbMusic.Direction.right, BulbMusic.Direction.spread
)

_SEPARATION = MusicParameterSpec.choice(BulbMusic.Direction.spread)

MUSIC = Music(
    modes=(
        *(mode for mode in STANDARD_MUSIC_MODES if mode.slug == "rhythm"),
        _mode("sway"),
        replace(
            _mode("flow", direction=BulbMusic.FlowDirection.forward, groups=2, lights_per_group=5),
            parameters={
                "direction": MusicParameterSpec.choice(BulbMusic.FlowDirection.forward),
                "groups": MusicParameterSpec("number", 2, 1, 3),
            },
        ),
        replace(
            _mode("star", base_colour=(0, 0, 255), distance=3),
            parameters={"base_colour": MusicParameterSpec("colour", (0, 0, 255))},
        ),
        _mode("twinkle"),
        replace(
            _mode("hopping", background=NO_COLOUR, brightness=3),
            parameters={"background": MusicParameterSpec("colour", NO_COLOUR)},
        ),
        replace(_mode("rolling", direction=BulbMusic.Direction.spread), parameters={"direction": _ROLLING}),
        replace(
            _mode("day_and_night", pieces=3, speed=10),
            parameters={"pieces": MusicParameterSpec("number", 3, 1, 3)},
        ),
        _mode("piano_keys", (1, 5), fade=0, pieces=5, speed=10, minimum_off=4, maximum_off=4),
        replace(
            _mode("separation", (2, 8), direction=BulbMusic.Direction.spread),
            parameters={"direction": _SEPARATION},
        ),
    ),
    recipe=Recipe.BULB,
)
