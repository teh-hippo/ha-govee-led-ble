"""The lamp's music effects."""

from ...protocol.writers import effect_bodies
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
    FloorMusicCode,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    Rgb,
    SeparationGradient,
    replace,
)

MUSIC_PALETTE: tuple[Rgb, ...] = (RED, ORANGE, YELLOW, GREEN, BLUE, CYAN, VIOLET)

MUSIC = (
    MusicMode(
        "energetic",
        FloorMusicCode.energetic,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        style_labels=None,
        label=music_labels.ENERGIC,
        default_calm=False,
        sensitivity_alone=False,
        default_colour=RED,
        starts=BY_LAMP,
    ),
    MusicMode(
        "rhythm",
        FloorMusicCode.rhythm,
        style_labels=("Dynamic", "Soft"),
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        label=music_labels.RHYTHM,
        default_calm=False,
        sensitivity_alone=False,
        default_colour=RED,
        starts=BY_LAMP,
    ),
    MusicMode(
        "bounce",
        FloorMusicCode.bounce,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        style_labels=None,
        label=music_labels.BOUNCE,
        default_calm=False,
        sensitivity_alone=False,
        default_colour=RED,
        starts=BY_LAMP,
    ),
    MusicMode(
        "hopping",
        FloorMusicCode.hopping,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        style_labels=None,
        label=music_labels.HOPPING,
        default_calm=False,
        sensitivity_alone=False,
        default_colour=RED,
        starts=BY_LAMP,
    ),
    MusicMode(
        "beat",
        FloorMusicCode.beat,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        style_labels=None,
        label=music_labels.STRIKE,
        default_calm=False,
        sensitivity_alone=False,
        default_colour=RED,
        starts=BY_LAMP,
    ),
    MusicMode(
        "spray",
        FloorMusicCode.spray,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        style_labels=None,
        label=music_labels.VIBRATE,
        default_calm=False,
        sensitivity_alone=False,
        default_colour=RED,
        starts=BY_LAMP,
    ),
)


def _uploaded(slug: str, label: str, *, fewest_colours: int = 1) -> MusicMode:
    return MusicMode(
        slug,
        FloorMusicCode[slug],
        MusicPreset(MUSIC_PALETTE, {}),
        palette_range=(fewest_colours, 8),
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=label,
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    )


_LONG_STRIP = 30  # lights


def _separation(lights: int) -> MusicMode:
    gradient = SeparationGradient(99, 98) if lights >= _LONG_STRIP else SeparationGradient(97, 94)
    return MusicMode(
        "separation",
        FloorMusicCode.separation,
        MusicPreset(MUSIC_PALETTE, {"point": 2, **gradient(False)}),
        parameters={
            "point": MusicParameterSpec(
                "number",
                2,
                1,
                3,
                counted=True,
                allow_none=False,
                label="Separation point",
            ),
            "gradient": MusicParameterSpec(
                "switch",
                False,
                writes=gradient,
                allow_none=False,
                label="Gradient",
            ),
        },
        palette_range=(2, 8),
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.SEPARATION,
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    )


def music_with_uploaded_palettes(lights: int) -> tuple[MusicMode, ...]:
    energetic, *inline = MUSIC
    return (
        replace(energetic, default_colour_mode="specified"),
        *inline,
        _uploaded("skittles", music_labels.SKITTLES, fewest_colours=2),
        _uploaded("torch", music_labels.TORCH),
        _uploaded("candy_crush", music_labels.CANDY_CRUSH, fewest_colours=3),
        _uploaded("fusion", music_labels.FUSION, fewest_colours=2),
        _uploaded("shiny", music_labels.LUMINOUS, fewest_colours=4),
        _separation(lights),
    )
