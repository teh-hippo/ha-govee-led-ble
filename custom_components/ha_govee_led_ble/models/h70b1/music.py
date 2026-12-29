"""The curtain's music modes."""

from collections.abc import Mapping, Sequence

from ...protocol.converters import Rgb
from ...protocol.frame import schema_root
from ...protocol.writers.counted_palette_music import music_body, selector
from .. import music_labels
from ..vocab import BLUE, MUSIC_PALETTE, MusicMode, MusicParameterSpec, MusicPreset, counted_palette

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
        parameters={"direction": MusicParameterSpec.choice(_LEFT, _WIRE.FlowDirection.left, _WIRE.FlowDirection.right)},
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.METEOR_SHOWER,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "cross_star",
        _MODE.cross_star,
        MusicPreset(MUSIC_PALETTE, {}),
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label="Crossing",
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "dream_colour",
        _MODE.dream_colour,
        MusicPreset(MUSIC_PALETTE, {"shape": _MIXED}),
        parameters={
            "shape": MusicParameterSpec.choice(
                _MIXED, _WIRE.Outline.circle, _WIRE.Outline.rectangle, _WIRE.Outline.diamond, _WIRE.Outline.mixed
            )
        },
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label="Dream color",
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=False,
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
            )
        },
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label="Floating Mist",
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "spectrum",
        _MODE.spectrum,
        MusicPreset(MUSIC_PALETTE, {"ball_colour": (255, 255, 255), "direction": _UP, "colourful_effect": 1}),
        parameters={
            "direction": MusicParameterSpec.choice(_UP, _WIRE.VerticalDirection.up, _WIRE.VerticalDirection.down),
            "colourful_effect": MusicParameterSpec("switch", True),
            "ball_colour": MusicParameterSpec("colour", (255, 255, 255)),
        },
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.SPECTRUM,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "falling_sand",
        _MODE.falling_sand,
        MusicPreset(MUSIC_PALETTE, {}),
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label="Falling Sand",
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=False,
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
        supports_calm=False,
        label="Color Flip",
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "christmas_night",
        _MODE.christmas_night,
        MusicPreset(MUSIC_PALETTE, {"base_colour": BLUE}),
        parameters={"base_colour": MusicParameterSpec("colour", BLUE)},
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label="Christmas Night",
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=False,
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
