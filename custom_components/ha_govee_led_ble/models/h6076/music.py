"""The lamp's music effects."""

from .. import music_labels
from ..vocab import (
    MUSIC_PALETTE,
    MUSIC_PALETTE_MAX,
    RED,
    FloorMusicCode,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    SeparationGradient,
    replace,
    sensitivity_alone,
)

MUSIC = (
    MusicMode(
        "energetic",
        FloorMusicCode.energetic,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label=music_labels.ENERGIC,
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "rhythm",
        FloorMusicCode.rhythm,
        supports_calm=True,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        label=music_labels.RHYTHM,
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "bounce",
        FloorMusicCode.bounce,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label=music_labels.BOUNCE,
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "hopping",
        FloorMusicCode.hopping,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label=music_labels.HOPPING,
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "beat",
        FloorMusicCode.beat,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label=music_labels.STRIKE,
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "spray",
        FloorMusicCode.spray,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label=music_labels.VIBRATE,
        default_calm=False,
        sensitivity_alone=False,
    ),
)


def _uploaded(slug: str, label: str, *, fewest_colours: int = 1) -> MusicMode:
    return MusicMode(
        slug,
        FloorMusicCode[slug],
        MusicPreset(MUSIC_PALETTE, {}),
        palette_range=(fewest_colours, MUSIC_PALETTE_MAX),
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=label,
        default_calm=False,
        sensitivity_alone=False,
    )


def _separation(lights: int) -> MusicMode:
    gradient = SeparationGradient(lights)
    return MusicMode(
        "separation",
        FloorMusicCode.separation,
        MusicPreset(MUSIC_PALETTE, {"point": 2, **gradient(False)}),
        parameters={
            "point": MusicParameterSpec("number", 2, 1, 3, counted=True),
            "gradient": MusicParameterSpec("switch", False, writes=gradient),
        },
        palette_range=(2, MUSIC_PALETTE_MAX),
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.SEPARATION,
        default_calm=False,
        sensitivity_alone=False,
    )


def music_with_uploaded_palettes(lights: int) -> tuple[MusicMode, ...]:
    energetic, *inline = MUSIC
    return (
        replace(energetic, default_colour=RED),
        *inline,
        *sensitivity_alone(
            _uploaded("skittles", music_labels.SKITTLES, fewest_colours=2),
            _uploaded("torch", music_labels.TORCH),
            _uploaded("candy_crush", music_labels.CANDY_CRUSH, fewest_colours=3),
            _uploaded("fusion", music_labels.FUSION, fewest_colours=2),
            _uploaded("shiny", music_labels.LUMINOUS, fewest_colours=4),
            _separation(lights),
        ),
    )
