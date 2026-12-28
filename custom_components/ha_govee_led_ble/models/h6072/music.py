"""The lamp's music effects."""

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
        label="Energetic",
    ),
    MusicMode(
        "rhythm",
        FloorMusicCode.rhythm,
        supports_calm=True,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        label="Rhythm",
    ),
    MusicMode(
        "bounce",
        FloorMusicCode.bounce,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label="Bounce",
    ),
    MusicMode(
        "hopping",
        FloorMusicCode.hopping,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label="Hopping",
    ),
    MusicMode(
        "beat",
        FloorMusicCode.beat,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label="Beat",
    ),
    MusicMode(
        "spray",
        FloorMusicCode.spray,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label="Spray",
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
    )


def _separation(lights: int) -> MusicMode:
    gradient = SeparationGradient(lights)
    return MusicMode(
        "separation",
        FloorMusicCode.separation,
        MusicPreset(MUSIC_PALETTE, {"point": 2, **gradient(False)}),
        parameters={
            "point": MusicParameterSpec("number", 2, 1, 3),
            "gradient": MusicParameterSpec("switch", False, writes=gradient),
        },
        palette_range=(2, MUSIC_PALETTE_MAX),
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label="Separation",
    )


def music_with_uploaded_palettes(lights: int) -> tuple[MusicMode, ...]:
    energetic, *inline = MUSIC
    return (
        replace(energetic, default_colour=RED),
        *inline,
        *sensitivity_alone(
            _uploaded("skittles", "Skittles", fewest_colours=2),
            _uploaded("torch", "Torch"),
            _uploaded("candy_crush", "Candy Crush", fewest_colours=3),
            _uploaded("fusion", "Fusion", fewest_colours=2),
            _uploaded("shiny", "Shiny", fewest_colours=4),
            _separation(lights),
        ),
    )
