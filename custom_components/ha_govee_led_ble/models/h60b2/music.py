"""The lamp heads' music modes."""

from ...protocol.frame import schema_root
from ..vocab import MUSIC_PALETTE, NO_COLOUR, MusicMode, MusicParameterSpec, MusicPreset, counted_palette

_WIRE = schema_root("h60b2")

_PALETTE = MusicPreset(MUSIC_PALETTE, {})

_STYLE = MusicPreset(MUSIC_PALETTE, {"style": _WIRE.MusicStyle.dynamic})

_STYLE_PARAMETERS = {"style": MusicParameterSpec.choice(_WIRE.MusicStyle.dynamic)}

MUSIC = counted_palette(
    MusicMode(
        "stippling",
        _WIRE.HeadsMode.stippling,
        _PALETTE,
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label="Stippling",
    ),
    MusicMode(
        "rhythm",
        _WIRE.HeadsMode.rhythm,
        _STYLE,
        parameters=_STYLE_PARAMETERS,
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label="Rhythm",
    ),
    MusicMode(
        "hopping",
        _WIRE.HeadsMode.hopping,
        MusicPreset(MUSIC_PALETTE, {"base_colour": NO_COLOUR, "relative_brightness": 25}),
        parameters={
            "base_colour": MusicParameterSpec("colour", NO_COLOUR),
            "relative_brightness": MusicParameterSpec("number", 25, minimum=1, maximum=100),
        },
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label="Hopping",
    ),
    MusicMode(
        "colourful",
        _WIRE.HeadsMode.colourful,
        _PALETTE,
        palette_range=(2, 8),
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label="Colourful",
    ),
    MusicMode(
        "luminous",
        _WIRE.HeadsMode.luminous,
        _PALETTE,
        palette_range=(4, 8),
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label="Luminous",
    ),
    MusicMode(
        "rolling",
        _WIRE.HeadsMode.rolling,
        _PALETTE,
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label="Rolling",
    ),
    MusicMode(
        "bloom",
        _WIRE.HeadsMode.bloom,
        _STYLE,
        parameters=_STYLE_PARAMETERS,
        palette_range=(2, 8),
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label="Bloom",
    ),
)
