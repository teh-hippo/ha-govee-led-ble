"""The backlight's music modes."""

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
    Rgb,
    counted_palette,
)

MUSIC_PALETTE: tuple[Rgb, ...] = (RED, ORANGE, YELLOW, GREEN, BLUE, CYAN, VIOLET)

_WIRE = schema_root("h1771")

_PALETTE = MusicPreset(MUSIC_PALETTE, {})

_STYLE = {
    "style": MusicParameterSpec.choice(
        _WIRE.BacklightStyle.soft,
        _WIRE.BacklightStyle.dynamic,
        _WIRE.BacklightStyle.soft,
        labels={"dynamic": "Dynamic", "soft": "Soft"},
        label="Style",
    )
}

MUSIC = counted_palette(
    MusicMode(
        "rhythm",
        _WIRE.BacklightMode.rhythm,
        MusicPreset(MUSIC_PALETTE, {"style": _WIRE.BacklightStyle.soft}),
        parameters=_STYLE,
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
        "expansion",
        _WIRE.BacklightMode.expansion,
        _PALETTE,
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.FLEXING,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "piano",
        _WIRE.BacklightMode.piano,
        _PALETTE,
        palette_range=(2, 8),
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.PIANO_KEYS,
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "pulse",
        _WIRE.BacklightMode.pulse,
        _PALETTE,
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
        "flowing",
        _WIRE.BacklightMode.flowing,
        _PALETTE,
        palette_range=(2, 8),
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
        _WIRE.BacklightMode.rolling,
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
    upload=music_body,
    starts=selector,
)
