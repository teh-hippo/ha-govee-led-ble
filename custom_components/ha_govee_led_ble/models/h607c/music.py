"""The pole and base music modes."""

from dataclasses import replace

from ...protocol.frame import schema_root
from ..music import music_for_parts
from ..vocab import MUSIC_PALETTE, NO_COLOUR, Music, MusicMode, MusicParameterSpec, MusicPreset

_CODE = schema_root("h607c").PoleMode

_PALETTE = MusicPreset(MUSIC_PALETTE, {})

_SOFT_PALETTE = MusicPreset(
    (
        (255, 100, 100),
        (255, 125, 10),
        (255, 255, 10),
        (30, 255, 30),
        (10, 255, 255),
        (5, 10, 255),
        (200, 20, 255),
    ),
    {},
)

_MODES = (
    MusicMode(
        "touching",
        _CODE.touching,
        MusicPreset(MUSIC_PALETTE, {"style": 1}),
        palette_range=(2, 8),
    ),
    MusicMode(
        "rhythm",
        _CODE.rhythm,
        MusicPreset(MUSIC_PALETTE, {"style": 0, "gradient": 1, "colour": 0}),
        palette_range=(2, 8),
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
                "count_min": 18,
                "count_max": 58,
            },
        ),
        parameters={
            "base_colour": MusicParameterSpec("colour", NO_COLOUR),
            "relative_brightness": MusicParameterSpec("number", 25, minimum=0, maximum=50),
        },
    ),
    MusicMode("fusion", _CODE.fusion, _PALETTE, palette_range=(2, 8)),
    MusicMode(
        "luminous",
        _CODE.luminous,
        MusicPreset(MUSIC_PALETTE, {"point": 3, "gradient": 0}),
        palette_range=(4, 8),
    ),
    MusicMode("fantasy", _CODE.fantasy, _PALETTE),
    MusicMode("stippling", _CODE.stippling, _SOFT_PALETTE),
    MusicMode("splash", _CODE.splash, _SOFT_PALETTE),
    MusicMode("spring", _CODE.spring, _PALETTE, palette_range=(2, 8)),
)

_STEADY_RHYTHM = MusicPreset(MUSIC_PALETTE, {"style": 0, "gradient": 0, "colour": 0})

_PART_MODES = (
    *(replace(mode, preset=_STEADY_RHYTHM) if mode.slug == "rhythm" else mode for mode in _MODES),
    MusicMode("strike", _CODE.strike, _PALETTE, palette_range=(2, 8)),
)

_NONE = MusicMode("none", _CODE.none, _PALETTE)

_POLE = (*_PART_MODES, MusicMode("torch", _CODE.torch, _SOFT_PALETTE), _NONE)

_BASE = (
    *(replace(mode, preset=_PALETTE) if mode.slug == "splash" else mode for mode in _PART_MODES),
    MusicMode("whirlwind", _CODE.torch, _SOFT_PALETTE),
    _NONE,
)

MUSIC = Music(
    body_format="counted_palette",
    modes=(
        music_for_parts("paired", _CODE.paired, {"pole": _POLE, "base": _BASE}, pole="hopping", base="rhythm"),
        *_MODES,
    ),
)
