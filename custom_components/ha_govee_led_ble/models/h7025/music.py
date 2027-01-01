"""The bulb string's music modes."""

from ...protocol.frame import schema_root
from ...protocol.writers import effect_bodies
from ...protocol.writers.counted_palette_music import music_body, selector
from .. import music_labels
from ..music import BY_LAMP, MusicCode
from ..vocab import (
    BLUE,
    CYAN,
    GREEN,
    NO_COLOUR,
    ORANGE,
    RED,
    VIOLET,
    YELLOW,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    Rgb,
    counted_palette,
    replace,
)

MUSIC_PALETTE: tuple[Rgb, ...] = (RED, ORANGE, YELLOW, GREEN, BLUE, CYAN, VIOLET)

_WIRE = schema_root("h7025")


def _mode(slug: str, label: str, limits: tuple[int, int] = (1, 8), **settings: int | tuple[int, int, int]) -> MusicMode:
    return MusicMode(
        slug,
        _WIRE.ModeCode[slug],
        MusicPreset(MUSIC_PALETTE[: limits[1]], settings),
        palette_range=limits,
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=label,
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    )


_ROLLING = MusicParameterSpec.choice(
    _WIRE.Direction.spread,
    _WIRE.Direction.left,
    _WIRE.Direction.right,
    _WIRE.Direction.spread,
    labels={"left": "Left", "right": "Right", "spread": "Spread"},
    label="Direction",
)

_SEPARATION = MusicParameterSpec.choice(
    _WIRE.Direction.spread,
    _WIRE.Direction.left,
    _WIRE.Direction.right,
    _WIRE.Direction.spread,
    _WIRE.Direction.inward,
    labels={"left": "Left", "right": "Right", "spread": "Spread", "inward": "Inward"},
    label="Direction",
)


_PIANO_KEYS = 5
_FEWEST_OFF = 4  # a quarter of the bulbs, rounded up
_DAY_AND_NIGHT_SPEED = 10
_PIANO_SPEED = 10


MUSIC = (
    MusicMode(
        "rhythm",
        MusicCode.rhythm,
        style_labels=("Dynamic", "Soft"),
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        label=music_labels.RHYTHM,
        default_calm=False,
        sensitivity_alone=False,
        default_colour=RED,
        starts=BY_LAMP,
    ),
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
                "direction": MusicParameterSpec.choice(
                    _WIRE.FlowDirection.forward,
                    _WIRE.FlowDirection.forward,
                    _WIRE.FlowDirection.reverse,
                    labels={"forward": "Clockwise", "reverse": "Counterclockwise"},
                    label="Direction",
                ),
                "groups": MusicParameterSpec(
                    "number",
                    2,
                    1,
                    3,
                    counted=True,
                    allow_none=False,
                    label="Group Number",
                ),
            },
        ),
        replace(
            _mode("star", "Star", base_colour=(0, 0, 255), distance=3),
            parameters={
                "base_colour": MusicParameterSpec(
                    "colour",
                    (0, 0, 255),
                    allow_none=False,
                    label="Background colour",
                )
            },
        ),
        _mode("twinkle", "Twinkle"),
        replace(
            _mode("hopping", music_labels.HOPPING, background=NO_COLOUR, brightness=3),
            parameters={
                "background": MusicParameterSpec(
                    "colour",
                    NO_COLOUR,
                    allow_none=False,
                    label="Background colour",
                )
            },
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
                speed=_DAY_AND_NIGHT_SPEED,
            ),
            parameters={
                "pieces": MusicParameterSpec(
                    "number",
                    3,
                    1,
                    3,
                    counted=True,
                    allow_none=False,
                    label="Number of segments",
                )
            },
        ),
        _mode(
            "piano_keys",
            music_labels.PIANO_KEYS,
            (1, 5),
            fade=0,
            pieces=_PIANO_KEYS,
            speed=_PIANO_SPEED,
            minimum_off=_FEWEST_OFF,
            maximum_off=_FEWEST_OFF,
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
        upload=music_body,
        starts=selector,
    ),
)
