"""The pole and base music modes."""

from dataclasses import replace

from ...protocol.frame import schema_root
from ...protocol.writers import effect_bodies
from ...protocol.writers.counted_palette_music import music_body, selector
from .. import music_labels
from ..music import BY_LAMP, music_for_parts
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
)

MUSIC_PALETTE: tuple[Rgb, ...] = (RED, ORANGE, YELLOW, GREEN, BLUE, CYAN, VIOLET)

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

_PALETTE_MODES = (
    MusicMode(
        "touching",
        _CODE.touching,
        MusicPreset(MUSIC_PALETTE, {"style": 1}),
        palette_range=(2, 8),
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label="Touching",
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "rhythm",
        _CODE.rhythm,
        MusicPreset(MUSIC_PALETTE, {"style": 0, "gradient": 1, "colour": 0}),
        palette_range=(2, 8),
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.RHYTHM,
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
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
            "base_colour": MusicParameterSpec(
                "colour",
                NO_COLOUR,
                allow_none=False,
                label="Background colour",
            ),
            "relative_brightness": MusicParameterSpec(
                "number",
                25,
                minimum=0,
                maximum=50,
                counted=False,
                allow_none=False,
                label="Relative brightness",
            ),
        },
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.HOPPING,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "fusion",
        _CODE.fusion,
        _PALETTE,
        palette_range=(2, 8),
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.FUSION,
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "luminous",
        _CODE.luminous,
        MusicPreset(MUSIC_PALETTE, {"point": 3, "gradient": 0}),
        palette_range=(4, 8),
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.LUMINOUS,
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "fantasy",
        _CODE.fantasy,
        _PALETTE,
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label="Fantasy",
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
)

_SOFT_AND_SPRING_MODES = (
    MusicMode(
        "stippling",
        _CODE.stippling,
        _SOFT_PALETTE,
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.STIPPLING,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "splash",
        _CODE.splash,
        _SOFT_PALETTE,
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.SPLASH,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "spring",
        _CODE.spring,
        _PALETTE,
        palette_range=(2, 8),
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.SPRING,
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
)

_STEADY_RHYTHM = MusicPreset(MUSIC_PALETTE, {"style": 0, "gradient": 0, "colour": 0})

_PART_PALETTE_MODES = tuple(
    replace(mode, preset=_STEADY_RHYTHM, upload=effect_bodies.music_body, colour_modes=(), default_colour_mode=None)
    if mode.slug == "rhythm"
    else mode
    for mode in _PALETTE_MODES
)

_PART_SOFT_AND_SPRING_MODES = (
    *_SOFT_AND_SPRING_MODES,
    MusicMode(
        "strike",
        _CODE.strike,
        _PALETTE,
        palette_range=(2, 8),
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.STRIKE,
        default_calm=False,
        sensitivity_alone=False,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
)

_NONE = MusicMode(
    "none",
    _CODE.none,
    _PALETTE,
    colour_modes=(),
    default_colour_mode=None,
    style_labels=None,
    label=music_labels.NONE,
    palette_range=(1, 8),
    default_calm=False,
    sensitivity_alone=False,
    upload=effect_bodies.music_body,
    starts=BY_LAMP,
)

_POLE = (
    *_PART_PALETTE_MODES,
    MusicMode(
        "torch",
        _CODE.torch,
        _SOFT_PALETTE,
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.TORCH,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=False,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    *_PART_SOFT_AND_SPRING_MODES,
    _NONE,
)

_BASE = (
    *_PART_PALETTE_MODES,
    MusicMode(
        "whirlwind",
        _CODE.torch,
        _SOFT_PALETTE,
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.WHIRLWIND,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=False,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    *(
        replace(mode, preset=_PALETTE, upload=effect_bodies.music_body, colour_modes=(), default_colour_mode=None)
        if mode.slug == "splash"
        else mode
        for mode in _PART_SOFT_AND_SPRING_MODES
    ),
    _NONE,
)

MUSIC = counted_palette(
    music_for_parts(
        "paired",
        _CODE.paired,
        {"pole": _POLE, "base": _BASE},
        pole="hopping",
        base="rhythm",
        label=music_labels.CUSTOM,
        part_labels={"pole": "Light Body", "base": "Base"},
        palette=MUSIC_PALETTE,
        colours=(1, 8),
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    *_PALETTE_MODES,
    *_SOFT_AND_SPRING_MODES,
    upload=music_body,
    starts=selector,
)
