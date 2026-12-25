"""The bulb string's music modes."""

from typing import cast

from ...protocol.frame import schema_root
from ..music import day_and_night_speed, piano_off_maximum, piano_off_minimum, piano_speed
from ..vocab import (
    MUSIC_PALETTE,
    NO_COLOUR,
    STANDARD_MUSIC_MODES,
    Music,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    replace,
)

_WIRE = schema_root("h7025")


def _mode(slug: str, limits: tuple[int, int] = (1, 8), **settings: int | tuple[int, int, int]) -> MusicMode:
    return MusicMode(
        slug,
        _WIRE.ModeCode[slug],
        MusicPreset(MUSIC_PALETTE[: limits[1]], settings),
        counted_palette=True,
        palette_range=limits,
        colour_modes=(),
        default_colour_mode=None,
    )


_ROLLING = MusicParameterSpec.choice(
    _WIRE.Direction.spread, _WIRE.Direction.left, _WIRE.Direction.right, _WIRE.Direction.spread
)

_SEPARATION = MusicParameterSpec.choice(_WIRE.Direction.spread)


def _scaled(mode: MusicMode, bulbs: int) -> MusicMode:
    """Piano keys and day and night follow the installed bulbs."""
    if mode.preset is None:
        return mode
    settings = dict(mode.preset.settings)
    if mode.slug == "piano_keys":
        minimum = piano_off_minimum(bulbs)
        settings["speed"] = piano_speed(bulbs, scaled=True)
        settings["minimum_off"] = minimum
        settings["maximum_off"] = piano_off_maximum(minimum, cast(int, settings["pieces"]))
    elif mode.slug == "day_and_night":
        settings["speed"] = day_and_night_speed(bulbs, scaled=True)
    return replace(mode, preset=replace(mode.preset, settings=settings))


MUSIC = Music(
    modes=(
        *(mode for mode in STANDARD_MUSIC_MODES if mode.slug == "rhythm"),
        _mode("sway"),
        replace(
            _mode("flow", direction=_WIRE.FlowDirection.forward, groups=2, lights_per_group=5),
            parameters={
                "direction": MusicParameterSpec.choice(_WIRE.FlowDirection.forward),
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
        replace(_mode("rolling", direction=_WIRE.Direction.spread), parameters={"direction": _ROLLING}),
        replace(
            _mode("day_and_night", pieces=3, speed=10),
            parameters={"pieces": MusicParameterSpec("number", 3, 1, 3)},
        ),
        _mode("piano_keys", (1, 5), fade=0, pieces=5, speed=10, minimum_off=4, maximum_off=4),
        replace(
            _mode("separation", (2, 8), direction=_WIRE.Direction.spread),
            parameters={"direction": _SEPARATION},
        ),
    ),
    scaled=_scaled,
)
