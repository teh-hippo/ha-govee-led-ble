"""The curtain's music modes."""

from collections.abc import Mapping, Sequence

from ...protocol.converters import Rgb
from ...protocol.frame import schema_root
from ...protocol.writers import effect_bodies
from ...protocol.writers.counted_palette_music import music_body, selector
from .. import music_labels
from ..music import BY_LAMP
from ..vocab import (
    BLUE,
    CYAN,
    GREEN,
    ORANGE,
    RED,
    VIOLET,
    YELLOW,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    counted_palette,
)

MUSIC_PALETTE: tuple[Rgb, ...] = (RED, ORANGE, YELLOW, GREEN, BLUE, CYAN, VIOLET)

_WIRE = schema_root("h70b1")

_MODE = _WIRE.CurtainMode

_LEFT = _WIRE.FlowDirection.left

_MIXED = _WIRE.Outline.mixed

_RANDOM = _WIRE.MistPosition.random

_UP = _WIRE.VerticalDirection.up

_MODES = (
    MusicMode(
        "meteor_shower",
        _MODE.meteor_shower,
        MusicPreset(MUSIC_PALETTE, {"direction": _LEFT}),
        parameters={
            "direction": MusicParameterSpec.choice(
                _LEFT,
                _WIRE.FlowDirection.left,
                _WIRE.FlowDirection.right,
                labels={"left": "Left", "right": "Right"},
                label="Direction",
            )
        },
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.METEOR_SHOWER,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "cross_star",
        _MODE.cross_star,
        MusicPreset(MUSIC_PALETTE, {}),
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label="Crossing",
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "dream_colour",
        _MODE.dream_colour,
        MusicPreset(MUSIC_PALETTE, {"shape": _MIXED}),
        parameters={
            "shape": MusicParameterSpec.choice(
                _MIXED,
                _WIRE.Outline.circle,
                _WIRE.Outline.rectangle,
                _WIRE.Outline.diamond,
                _WIRE.Outline.mixed,
                labels={"circle": "Round", "rectangle": "Rectangle", "diamond": "Rhomb", "mixed": "Individual"},
                label="Shape",
            )
        },
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label="Dream color",
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "floating_mist",
        _MODE.floating_mist,
        MusicPreset(MUSIC_PALETTE, {"position": _RANDOM}),
        parameters={
            "position": MusicParameterSpec.choice(
                _RANDOM,
                _WIRE.MistPosition.top_left,
                _WIRE.MistPosition.middle_left,
                _WIRE.MistPosition.bottom_left,
                _WIRE.MistPosition.top_centre,
                _WIRE.MistPosition.centre,
                _WIRE.MistPosition.bottom_centre,
                _WIRE.MistPosition.top_right,
                _WIRE.MistPosition.middle_right,
                _WIRE.MistPosition.bottom_right,
                _WIRE.MistPosition.random,
                labels={
                    "top_left": "Upper left",
                    "middle_left": "Left center",
                    "bottom_left": "Bottom left",
                    "top_centre": "Top center",
                    "centre": "Center",
                    "bottom_centre": "Bottom center",
                    "top_right": "Upper right",
                    "middle_right": "Right center",
                    "bottom_right": "Bottom right",
                    "random": "Random",
                },
                label="Effect Center Point",
            )
        },
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label="Floating Mist",
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "spectrum",
        _MODE.spectrum,
        MusicPreset(MUSIC_PALETTE, {"ball_colour": (255, 255, 255), "direction": _UP, "colourful_effect": 1}),
        parameters={
            "direction": MusicParameterSpec.choice(
                _UP,
                _WIRE.VerticalDirection.up,
                _WIRE.VerticalDirection.down,
                labels={"up": "Up", "down": "Down"},
                label="Direction",
            ),
            "colourful_effect": MusicParameterSpec(
                "switch",
                True,
                allow_none=False,
                label="Colourful Effect",
            ),
            "ball_colour": MusicParameterSpec(
                "colour",
                (255, 255, 255),
                allow_none=False,
                label="Dot Colours",
            ),
        },
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.SPECTRUM,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "falling_sand",
        _MODE.falling_sand,
        MusicPreset(MUSIC_PALETTE, {}),
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label="Falling Sand",
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
)

_EXTENDED = (
    *_MODES,
    MusicMode(
        "colour_flip",
        _MODE.colour_flip,
        MusicPreset(MUSIC_PALETTE, {}),
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label="Color Flip",
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "christmas_night",
        _MODE.christmas_night,
        MusicPreset(MUSIC_PALETTE, {"base_colour": BLUE}),
        parameters={
            "base_colour": MusicParameterSpec(
                "colour",
                BLUE,
                allow_none=False,
                label="Background colour",
            )
        },
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label="Christmas Night",
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
)

_COLUMNS = (_WIRE.MistColumn.left, _WIRE.MistColumn.centre, _WIRE.MistColumn.right)
_ROWS = (_WIRE.MistRow.top, _WIRE.MistRow.middle, _WIRE.MistRow.bottom)


def _write_body(code: int, palette: Sequence[Rgb], settings: Mapping[str, int | str | Rgb]) -> list[bytes]:
    if code == _MODE.floating_mist:
        position = _WIRE.MistPosition(settings["position"])
        if position is _RANDOM:
            settings = {"column": _WIRE.MistColumn.random, "row": _WIRE.MistRow.random}
        else:
            column, row = divmod(position, len(_ROWS))
            settings = {"column": _COLUMNS[column], "row": _ROWS[row]}
    return music_body(code, palette, settings)


MUSIC = counted_palette(*_MODES, upload=_write_body, starts=selector)
EXTENDED_MUSIC = counted_palette(*_EXTENDED, upload=_write_body, starts=selector)
