"""The matrix's music modes."""

from ...protocol.frame import schema_root
from ..vocab import MUSIC_PALETTE, MUSIC_PALETTE_MAX, Music, MusicMode, MusicParameterSpec, MusicPreset

CompactMusic = schema_root("compact_music")

_SOFT = CompactMusic.Style.soft

_UP = CompactMusic.VerticalDirection.up

_LEFT = CompactMusic.HorizontalDirection.left

_STYLE = {"style": MusicParameterSpec.choice(_SOFT)}

_GRADIENT = {"gradient": MusicParameterSpec("switch", True)}

_VERTICAL_GRADIENT = {**_GRADIENT, "direction": MusicParameterSpec.choice(_UP)}


def _mode(slug: str, parameters: dict[str, MusicParameterSpec], minimum_colours: int = 1, **settings: int) -> MusicMode:
    return MusicMode(
        slug,
        CompactMusic.ModeCode[slug],
        MusicPreset(MUSIC_PALETTE, settings),
        colour_modes=(),
        default_colour_mode=None,
        parameters=parameters,
        palette_range=(minimum_colours, MUSIC_PALETTE_MAX),
    )


MUSIC = Music(
    body_format="counted_palette",
    modes=(
        _mode("energetic", _STYLE, style=_SOFT),
        _mode("rhythm", _STYLE, style=_SOFT),
        _mode("spectrum", _GRADIENT, 3, gradient=1),
        _mode("rolling", _VERTICAL_GRADIENT, 2, gradient=1, direction=_UP),
        _mode("separation", _GRADIENT, 2, gradient=1),
        _mode("hopping", {"gradient": MusicParameterSpec("switch", False)}, gradient=0, companion=25),
        _mode("fountain", _VERTICAL_GRADIENT, 2, gradient=1, direction=_UP),
        _mode("meteor", {"direction": MusicParameterSpec.choice(_LEFT)}, direction=_LEFT),
    ),
)
