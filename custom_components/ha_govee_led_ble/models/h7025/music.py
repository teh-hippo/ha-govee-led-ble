"""The bulb string's music modes."""

from ...protocol.frame import schema_root
from .. import music_labels
from ..music_effects import day_and_night_speed, piano_off_maximum, piano_off_minimum, scaled_piano_speed
from ..vocab import (
    MUSIC_PALETTE,
    NO_COLOUR,
    STANDARD_MUSIC_MODES,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    counted_palette,
    replace,
)

_WIRE = schema_root("h7025")


def _mode(slug: str, label: str, limits: tuple[int, int] = (1, 8), **settings: int | tuple[int, int, int]) -> MusicMode:
    return MusicMode(
        slug,
        _WIRE.ModeCode[slug],
        MusicPreset(MUSIC_PALETTE[: limits[1]], settings),
        palette_range=limits,
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=label,
    )


_ROLLING = MusicParameterSpec.choice(
    _WIRE.Direction.spread, _WIRE.Direction.left, _WIRE.Direction.right, _WIRE.Direction.spread
)

_SEPARATION = MusicParameterSpec.choice(_WIRE.Direction.spread)


_PIANO_KEYS = 5


def music(bulbs: int) -> tuple[MusicMode, ...]:
    """Piano keys and day and night follow the installed bulbs."""
    fewest_off = piano_off_minimum(bulbs)
    return (
        *(mode for mode in STANDARD_MUSIC_MODES if mode.slug == "rhythm"),
        *counted_palette(
            _mode("sway", music_labels.SWAY),
            replace(
                _mode(
                    "flow",
                    music_labels.FLOW,
                    direction=_WIRE.FlowDirection.forward,
                    groups=2,
                    lights_per_group=5,
                ),
                parameters={
                    "direction": MusicParameterSpec.choice(_WIRE.FlowDirection.forward),
                    "groups": MusicParameterSpec("number", 2, 1, 3),
                },
            ),
            replace(
                _mode("star", "Star", base_colour=(0, 0, 255), distance=3),
                parameters={"base_colour": MusicParameterSpec("colour", (0, 0, 255))},
            ),
            _mode("twinkle", "Twinkle"),
            replace(
                _mode("hopping", music_labels.HOPPING, background=NO_COLOUR, brightness=3),
                parameters={"background": MusicParameterSpec("colour", NO_COLOUR)},
            ),
            replace(
                _mode("rolling", music_labels.ROLLING, direction=_WIRE.Direction.spread),
                parameters={"direction": _ROLLING},
            ),
            replace(
                _mode(
                    "day_and_night",
                    music_labels.DAY_AND_NIGHT,
                    pieces=3,
                    speed=day_and_night_speed(bulbs),
                ),
                parameters={"pieces": MusicParameterSpec("number", 3, 1, 3)},
            ),
            _mode(
                "piano_keys",
                music_labels.PIANO_KEYS,
                (1, 5),
                fade=0,
                pieces=_PIANO_KEYS,
                speed=scaled_piano_speed(bulbs),
                minimum_off=fewest_off,
                maximum_off=piano_off_maximum(fewest_off, _PIANO_KEYS),
            ),
            replace(
                _mode(
                    "separation",
                    music_labels.SEPARATION,
                    (2, 8),
                    direction=_WIRE.Direction.spread,
                ),
                parameters={"direction": _SEPARATION},
            ),
        ),
    )
