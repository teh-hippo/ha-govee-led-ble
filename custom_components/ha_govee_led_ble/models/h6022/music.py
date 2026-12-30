"""The matrix's music modes."""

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

_WIRE = schema_root("h6022")

_SOFT = _WIRE.Style.soft

_UP = _WIRE.VerticalDirection.up

_LEFT = _WIRE.HorizontalDirection.left

_STYLE = {
    "style": MusicParameterSpec.choice(
        _SOFT,
        _WIRE.Style.dynamic,
        _WIRE.Style.soft,
        labels={"dynamic": "Dynamic", "soft": "Soft"},
        label="Style",
    )
}


def _gradient(label: str, *, start: bool) -> dict[str, MusicParameterSpec]:
    return {"gradient": MusicParameterSpec("switch", start, allow_none=False, label=label)}


_VERTICAL = {
    "direction": MusicParameterSpec.choice(
        _UP,
        _WIRE.VerticalDirection.up,
        _WIRE.VerticalDirection.down,
        labels={"up": "Up", "down": "Down"},
        label="Direction",
    )
}


def _mode(
    slug: str, label: str, parameters: dict[str, MusicParameterSpec], minimum_colours: int = 1, **settings: int
) -> MusicMode:
    return MusicMode(
        slug,
        _WIRE.ModeCode[slug],
        MusicPreset(MUSIC_PALETTE, settings),
        colour_modes=(),
        default_colour_mode=None,
        parameters=parameters,
        palette_range=(minimum_colours, 8),
        style_labels=None,
        label=label,
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    )


MUSIC = counted_palette(
    _mode("energetic", music_labels.ENERGIC, _STYLE, style=_SOFT),
    _mode("rhythm", music_labels.RHYTHM, _STYLE, style=_SOFT),
    _mode("spectrum", music_labels.SPECTRUM, _gradient("Colourful Effects", start=True), 3, gradient=1),
    _mode(
        "rolling",
        music_labels.LIGHT_WAVES,
        _gradient("Fault Effect", start=True) | _VERTICAL,
        2,
        gradient=1,
        direction=_UP,
    ),
    _mode("separation", music_labels.COLOR_PAINTING, _gradient("Disperse Effect", start=True), 2, gradient=1),
    _mode(
        "hopping",
        music_labels.HOPPING,
        _gradient("Colourful Effects", start=False),
        gradient=0,
        companion=25,
    ),
    _mode(
        "fountain",
        music_labels.DANDELION,
        _gradient("Colourful Effects", start=True) | _VERTICAL,
        2,
        gradient=1,
        direction=_UP,
    ),
    _mode(
        "meteor",
        music_labels.METEOR_SHOWER,
        {
            "direction": MusicParameterSpec.choice(
                _LEFT,
                _WIRE.HorizontalDirection.left,
                _WIRE.HorizontalDirection.right,
                labels={"left": "Left", "right": "Right"},
                label="Direction",
            )
        },
        direction=_LEFT,
    ),
    upload=music_body,
    starts=selector,
)
