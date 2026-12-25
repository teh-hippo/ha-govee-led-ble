"""The curtain's music modes."""

from collections.abc import Mapping, Sequence

from ...protocol.converters import Rgb
from ...protocol.frame import schema_root
from ...protocol.writers.counted_palette_music import music_body
from ..vocab import BLUE, MUSIC_PALETTE, Music, MusicMode, MusicParameterSpec, MusicPreset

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


MUSIC = Music(body_format="counted_palette", modes=_MODES, write_body=_write_body)
EXTENDED_MUSIC = Music(body_format="counted_palette", modes=_EXTENDED, write_body=_write_body)
