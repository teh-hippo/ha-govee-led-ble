"""The matrix's music modes."""

from ...protocol.frame import schema_root
from ...protocol.writers.counted_palette_music import music_body, selector
from .. import music_labels
from ..vocab import MUSIC_PALETTE, MusicMode, MusicParameterSpec, MusicPreset, counted_palette

_WIRE = schema_root("h6022")

_SOFT = _WIRE.Style.soft

_UP = _WIRE.VerticalDirection.up

_LEFT = _WIRE.HorizontalDirection.left

_STYLE = {"style": MusicParameterSpec.choice(_SOFT, _WIRE.Style.dynamic, _WIRE.Style.soft)}

_GRADIENT = {"gradient": MusicParameterSpec("switch", True)}

_VERTICAL_GRADIENT = {
    **_GRADIENT,
    "direction": MusicParameterSpec.choice(_UP, _WIRE.VerticalDirection.up, _WIRE.VerticalDirection.down),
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
        supports_calm=False,
        label=label,
        default_calm=False,
        sensitivity_alone=False,
    )


MUSIC = counted_palette(
    _mode("energetic", music_labels.ENERGIC, _STYLE, style=_SOFT),
    _mode("rhythm", music_labels.RHYTHM, _STYLE, style=_SOFT),
    _mode("spectrum", music_labels.SPECTRUM, _GRADIENT, 3, gradient=1),
    _mode("rolling", music_labels.LIGHT_WAVES, _VERTICAL_GRADIENT, 2, gradient=1, direction=_UP),
    _mode("separation", music_labels.COLOR_PAINTING, _GRADIENT, 2, gradient=1),
    _mode(
        "hopping",
        music_labels.HOPPING,
        {"gradient": MusicParameterSpec("switch", False)},
        gradient=0,
        companion=25,
    ),
    _mode("fountain", music_labels.DANDELION, _VERTICAL_GRADIENT, 2, gradient=1, direction=_UP),
    _mode(
        "meteor",
        music_labels.METEOR_SHOWER,
        {
            "direction": MusicParameterSpec.choice(
                _LEFT, _WIRE.HorizontalDirection.left, _WIRE.HorizontalDirection.right
            )
        },
        direction=_LEFT,
    ),
    upload=music_body,
    starts=selector,
)
