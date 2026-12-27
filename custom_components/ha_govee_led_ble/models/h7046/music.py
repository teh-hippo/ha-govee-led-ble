"""The bulb string's music modes."""

from collections.abc import Mapping, Sequence

from ...protocol.converters import Rgb
from ...protocol.frame import schema_root
from ...protocol.writers.counted_palette_music import music_body
from ..vocab import (
    BLUE,
    GREEN,
    MUSIC_PALETTE,
    NO_COLOUR,
    RED,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    counted_palette,
)

_WIRE = schema_root("h7046")
_PRIMARY = (RED, GREEN, BLUE)

_VERTICAL = MusicParameterSpec.choice(_WIRE.Direction.down)


def _vertical(slug: str) -> MusicMode:
    return MusicMode(
        slug,
        _WIRE.ModeCode[slug],
        MusicPreset(_PRIMARY, {"direction": _WIRE.Direction.down}),
        palette_range=(2, 8),
        parameters={"direction": _VERTICAL},
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
    )


def _switched(slug: str, setting: str) -> MusicMode:
    return MusicMode(
        slug,
        _WIRE.ModeCode[slug],
        MusicPreset(MUSIC_PALETTE, {setting: 0}),
        parameters={setting: MusicParameterSpec("switch", False)},
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
    )


def _write_body(code: int, palette: Sequence[Rgb], settings: Mapping[str, int | str | Rgb]) -> list[bytes]:
    """Rhythm's switch travels before the palette."""
    if code != _WIRE.ModeCode.rhythm:
        return music_body(code, palette, settings)
    return music_body(code, palette, {}, leading=settings)


MUSIC = counted_palette(
    MusicMode(
        "cover",
        _WIRE.ModeCode.cover,
        MusicPreset(_PRIMARY, {}),
        palette_range=(2, 8),
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
    ),
    _vertical("flowing_light"),
    _switched("color_painting", "scatter"),
    MusicMode(
        "fire",
        _WIRE.ModeCode.fire,
        MusicPreset(MUSIC_PALETTE, {}),
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
    ),
    _switched("light_waves", "sync"),
    _vertical("smudge"),
    _switched("rhythm", "soft"),
    MusicMode(
        "sway",
        _WIRE.ModeCode.sway,
        MusicPreset(MUSIC_PALETTE, {}),
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
    ),
    MusicMode(
        "hopping",
        _WIRE.ModeCode.hopping,
        MusicPreset(MUSIC_PALETTE, {"background": NO_COLOUR}),
        palette_range=(4, 8),
        parameters={"background": MusicParameterSpec("colour", NO_COLOUR)},
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
    ),
    MusicMode(
        "flow",
        _WIRE.ModeCode.flow,
        MusicPreset(MUSIC_PALETTE, {"direction": _WIRE.FlowDirection.forward, "groups": 2}),
        parameters={
            "direction": MusicParameterSpec.choice(_WIRE.FlowDirection.forward),
            "groups": MusicParameterSpec("number", 2, minimum=1, maximum=3),
        },
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
    ),
    MusicMode(
        "separation",
        _WIRE.ModeCode.separation,
        MusicPreset(MUSIC_PALETTE, {"direction": _WIRE.SeparationDirection.spread}),
        palette_range=(2, 8),
        parameters={"direction": MusicParameterSpec.choice(_WIRE.SeparationDirection.spread)},
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
    ),
    MusicMode(
        "luminous",
        _WIRE.ModeCode.luminous,
        MusicPreset(MUSIC_PALETTE, {}),
        palette_range=(4, 8),
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
    ),
    upload=_write_body,
)
