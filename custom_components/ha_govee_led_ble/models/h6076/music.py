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
    ),
    MusicMode(
        "rhythm",
        FloorMusicCode.rhythm,
        supports_calm=True,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
    ),
    MusicMode(
        "bounce",
        FloorMusicCode.bounce,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
    ),
    MusicMode(
        "hopping",
        FloorMusicCode.hopping,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
    ),
    MusicMode(
        "beat", FloorMusicCode.beat, colour_modes=("auto", "specified"), default_colour_mode="auto", supports_calm=False
    ),
    MusicMode(
        "spray",
        FloorMusicCode.spray,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
    ),
)


def _uploaded(slug: str, *, fewest_colours: int = 1) -> MusicMode:
    return MusicMode(
        slug,
        FloorMusicCode[slug],
        MusicPreset(MUSIC_PALETTE, {}),
        palette_range=(fewest_colours, MUSIC_PALETTE_MAX),
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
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
    )


def music_with_uploaded_palettes(lights: int) -> tuple[MusicMode, ...]:
    energetic, *inline = MUSIC
    return (
        replace(energetic, default_colour=RED),
        *inline,
        *sensitivity_alone(
            _uploaded("skittles", fewest_colours=2),
            _uploaded("torch"),
            _uploaded("candy_crush", fewest_colours=3),
            _uploaded("fusion", fewest_colours=2),
            _uploaded("shiny", fewest_colours=4),
            _separation(lights),
        ),
    )
