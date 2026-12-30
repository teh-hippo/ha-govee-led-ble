"""The side and top music modes."""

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

_WIRE = schema_root("h60b0")

_CODE = _WIRE.SideMode

_PALETTE = MusicPreset(MUSIC_PALETTE, {})

_CALM = MusicPreset(MUSIC_PALETTE, {"style": _WIRE.MusicStyle.soft})

_STYLE = {
    "style": MusicParameterSpec.choice(
        _WIRE.MusicStyle.soft,
        _WIRE.MusicStyle.dynamic,
        _WIRE.MusicStyle.soft,
        labels={"dynamic": "Dynamic", "soft": "Soft"},
        label="Style",
    )
}

_MODES = (
    MusicMode(
        "stippling",
        _CODE.stippling,
        _PALETTE,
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
        "bloom",
        _CODE.bloom,
        _CALM,
        parameters=_STYLE,
        palette_range=(2, 8),
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.BLOOM,
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "shiny",
        _CODE.shiny,
        _CALM,
        parameters=_STYLE,
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.SHINY,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "rhythm",
        _CODE.rhythm,
        MusicPreset(MUSIC_PALETTE, {"gradient": 1}),
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.RHYTHM,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "flowing_light",
        _CODE.flowing_light,
        _PALETTE,
        palette_range=(2, 8),
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.FLOWING_LIGHT,
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "luminous",
        _CODE.luminous,
        _PALETTE,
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

_TOP = (*(mode for mode in _MODES if mode.slug in {"bloom", "rhythm", "shiny"}), _NONE)

_SIDE = (
    *_MODES,
    MusicMode(
        "whirlwind",
        _CODE.whirlwind,
        _PALETTE,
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
    _NONE,
)


def _with_custom(top_part: str) -> tuple[MusicMode, ...]:
    return counted_palette(
        *_MODES,
        music_for_parts(
            "combined",
            _CODE.combined,
            {"top": _TOP, "side": _SIDE},
            top="bloom",
            side="stippling",
            label=music_labels.CUSTOM,
            part_labels={"top": top_part, "side": "Sidelight"},
            palette=MUSIC_PALETTE,
            colours=(1, 8),
            sensitivity_alone=True,
            upload=effect_bodies.music_body,
            starts=BY_LAMP,
        ),
        upload=music_body,
        starts=selector,
    )


MUSIC = _with_custom("Ripple Light")
NEBULA_MUSIC = _with_custom("Nebula Light")
