"""The lamp heads' music modes."""

from ...protocol.frame import schema_root
from ...protocol.writers import effect_bodies
from ...protocol.writers.counted_palette_music import music_body, selector
from .. import music_labels
from ..music import BY_LAMP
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

_WIRE = schema_root("h60b2")

_PALETTE = MusicPreset(MUSIC_PALETTE, {})

_STYLE = MusicPreset(MUSIC_PALETTE, {"style": _WIRE.MusicStyle.dynamic})

_STYLE_PARAMETERS = {
    "style": MusicParameterSpec.choice(
        _WIRE.MusicStyle.dynamic,
        _WIRE.MusicStyle.dynamic,
        _WIRE.MusicStyle.soft,
        labels={"dynamic": "Dynamic", "soft": "Soft"},
        label="Style",
    )
}

MUSIC = counted_palette(
    MusicMode(
        "stippling",
        _WIRE.HeadsMode.stippling,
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
        "rhythm",
        _WIRE.HeadsMode.rhythm,
        _STYLE,
        parameters=_STYLE_PARAMETERS,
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
        "hopping",
        _WIRE.HeadsMode.hopping,
        MusicPreset(MUSIC_PALETTE, {"base_colour": NO_COLOUR, "relative_brightness": 25}),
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
                minimum=1,
                maximum=100,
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
        "colourful",
        _WIRE.HeadsMode.colourful,
        _PALETTE,
        palette_range=(2, 8),
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label="Colorful",
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "luminous",
        _WIRE.HeadsMode.luminous,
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
        "rolling",
        _WIRE.HeadsMode.rolling,
        _PALETTE,
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.ROLLING,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "bloom",
        _WIRE.HeadsMode.bloom,
        _STYLE,
        parameters=_STYLE_PARAMETERS,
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
    upload=music_body,
    starts=selector,
)
