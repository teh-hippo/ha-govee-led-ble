"""The matrix's music modes."""

from ...protocol.frame import schema_root
from ..vocab import MUSIC_PALETTE, MUSIC_PALETTE_MAX, MusicMode, MusicParameterSpec, MusicPreset, counted_palette

_WIRE = schema_root("h6022")

_SOFT = _WIRE.Style.soft

_UP = _WIRE.VerticalDirection.up

_LEFT = _WIRE.HorizontalDirection.left

_STYLE = {"style": MusicParameterSpec.choice(_SOFT)}

_GRADIENT = {"gradient": MusicParameterSpec("switch", True)}

_VERTICAL_GRADIENT = {**_GRADIENT, "direction": MusicParameterSpec.choice(_UP)}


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
        palette_range=(minimum_colours, MUSIC_PALETTE_MAX),
        supports_calm=False,
        label=label,
    )


MUSIC = counted_palette(
    _mode("energetic", "Energetic", _STYLE, style=_SOFT),
    _mode("rhythm", "Rhythm", _STYLE, style=_SOFT),
    _mode("spectrum", "Spectrum", _GRADIENT, 3, gradient=1),
    _mode("rolling", "Rolling", _VERTICAL_GRADIENT, 2, gradient=1, direction=_UP),
    _mode("separation", "Separation", _GRADIENT, 2, gradient=1),
    _mode(
        "hopping",
        "Hopping",
        {"gradient": MusicParameterSpec("switch", False)},
        gradient=0,
        companion=25,
    ),
    _mode("fountain", "Fountain", _VERTICAL_GRADIENT, 2, gradient=1, direction=_UP),
    _mode(
        "meteor",
        "Meteor",
        {"direction": MusicParameterSpec.choice(_LEFT)},
        direction=_LEFT,
    ),
)
