"""The side and top music modes."""

from ...protocol.frame import schema_root
from ..music import music_for_parts
from ..vocab import MUSIC_PALETTE, NO_COLOUR, MusicMode, MusicParameterSpec, MusicPreset, counted_palette

_WIRE = schema_root("h60b0")

_CODE = _WIRE.SideMode

_PALETTE = MusicPreset(MUSIC_PALETTE, {})

_CALM = MusicPreset(MUSIC_PALETTE, {"style": _WIRE.MusicStyle.soft})

_STYLE = {"style": MusicParameterSpec.choice(_WIRE.MusicStyle.soft)}

_MODES = (
    MusicMode(
        "stippling",
        _CODE.stippling,
        _PALETTE,
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label="Stippling",
    ),
    MusicMode(
        "bloom",
        _CODE.bloom,
        _CALM,
        parameters=_STYLE,
        palette_range=(2, 8),
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label="Bloom",
    ),
    MusicMode(
        "shiny",
        _CODE.shiny,
        _CALM,
        parameters=_STYLE,
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label="Shiny",
    ),
    MusicMode(
        "rhythm",
        _CODE.rhythm,
        MusicPreset(MUSIC_PALETTE, {"gradient": 1}),
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label="Rhythm",
    ),
    MusicMode(
        "flowing_light",
        _CODE.flowing_light,
        _PALETTE,
        palette_range=(2, 8),
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label="Flowing Light",
    ),
    MusicMode(
        "luminous",
        _CODE.luminous,
        _PALETTE,
        palette_range=(4, 8),
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label="Luminous",
    ),
    MusicMode(
        "hopping",
        _CODE.hopping,
        MusicPreset(
            MUSIC_PALETTE,
            {
                "base_colour": NO_COLOUR,
                "relative_brightness": 25,
                "speed": 98,
                "length_min": 1,
                "length_max": 3,
                "count_min": 2,
                "count_max": 4,
            },
        ),
        parameters={
            "base_colour": MusicParameterSpec("colour", NO_COLOUR),
            "relative_brightness": MusicParameterSpec("number", 25, minimum=0, maximum=50),
        },
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label="Hopping",
    ),
)

_NONE = MusicMode(
    "none",
    _CODE.none,
    _PALETTE,
    colour_modes=(),
    default_colour_mode=None,
    supports_calm=False,
    label="None",
)

_TOP = (*(mode for mode in _MODES if mode.slug in {"bloom", "rhythm", "shiny"}), _NONE)

_SIDE = (
    *_MODES,
    MusicMode(
        "whirlwind",
        _CODE.whirlwind,
        _PALETTE,
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label="Whirlwind",
    ),
    _NONE,
)

MUSIC = counted_palette(
    *_MODES,
    music_for_parts(
        "combined",
        _CODE.combined,
        {"top": _TOP, "side": _SIDE},
        top="bloom",
        side="stippling",
        label="Combined",
    ),
)
