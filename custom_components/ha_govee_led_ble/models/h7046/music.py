"""The bulb string's music modes."""

from ..vocab import (
    BLUE,
    GREEN,
    MUSIC_PALETTE,
    NO_COLOUR,
    RED,
    BulbMusic,
    ChromaticMusic,
    Music,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
)

_PRIMARY = (RED, GREEN, BLUE)

_VERTICAL = MusicParameterSpec.choice(ChromaticMusic.Direction.down)


def _vertical(slug: str) -> MusicMode:
    return MusicMode(
        slug,
        ChromaticMusic.ModeCode[slug],
        MusicPreset(_PRIMARY, {"direction": ChromaticMusic.Direction.down}),
        palette_range=(2, 8),
        parameters={"direction": _VERTICAL},
    )


def _switched(slug: str, setting: str) -> MusicMode:
    return MusicMode(
        slug,
        ChromaticMusic.ModeCode[slug],
        MusicPreset(MUSIC_PALETTE, {setting: 0}),
        parameters={setting: MusicParameterSpec("switch", False)},
    )


MUSIC = Music(
    body_format="counted_palette",
    modes=(
        MusicMode("cover", ChromaticMusic.ModeCode.cover, MusicPreset(_PRIMARY, {}), palette_range=(2, 8)),
        _vertical("flowing_light"),
        _switched("color_painting", "scatter"),
        MusicMode("fire", ChromaticMusic.ModeCode.fire, MusicPreset(MUSIC_PALETTE, {})),
        _switched("light_waves", "sync"),
        _vertical("smudge"),
        _switched("rhythm", "soft"),
        MusicMode("sway", ChromaticMusic.ModeCode.sway, MusicPreset(MUSIC_PALETTE, {})),
        MusicMode(
            "hopping",
            ChromaticMusic.ModeCode.hopping,
            MusicPreset(MUSIC_PALETTE, {"background": NO_COLOUR}),
            palette_range=(4, 8),
            parameters={"background": MusicParameterSpec("colour", NO_COLOUR)},
        ),
        MusicMode(
            "flow",
            ChromaticMusic.ModeCode.flow,
            MusicPreset(MUSIC_PALETTE, {"direction": BulbMusic.FlowDirection.forward, "groups": 2}),
            parameters={
                "direction": MusicParameterSpec.choice(BulbMusic.FlowDirection.forward),
                "groups": MusicParameterSpec("number", 2, minimum=1, maximum=3),
            },
        ),
        MusicMode(
            "separation",
            ChromaticMusic.ModeCode.separation,
            MusicPreset(MUSIC_PALETTE, {"direction": BulbMusic.Direction.spread}),
            palette_range=(2, 8),
            parameters={"direction": MusicParameterSpec.choice(BulbMusic.Direction.spread)},
        ),
        MusicMode("luminous", ChromaticMusic.ModeCode.luminous, MusicPreset(MUSIC_PALETTE, {}), palette_range=(4, 8)),
    ),
)
