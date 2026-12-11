"""H6076 Floor Lamp Basic."""

from ..vocab import (
    COLOUR_MODE_1,
    DIY_ROUTE,
    MUSIC_PALETTE,
    MUSIC_SELECTOR_0F,
    PHYSICAL_IC_PAINT,
    Capability,
    Case,
    Control,
    EffectKind,
    KelvinRange,
    Model,
    Music,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    PaletteFamily,
    PaletteSpec,
    PaletteSubstyle,
    ProtocolId,
    Queries,
    Rule,
    Scenes,
    StandardCommands,
    StandardStatus,
    When,
    Writers,
    replace,
)

_PROTOCOL_IDS = frozenset({ProtocolId(1, 1), ProtocolId(2, 1)})
_LEGACY_MUSIC_MODES = (
    MusicMode("energetic", 0x00),
    MusicMode("rhythm", 0x04, supports_calm=True),
    MusicMode("bounce", 0x08),
    MusicMode("hopping", 0x02),
    MusicMode("beat", 0x06),
    MusicMode("spray", 0x07),
)

MODEL = Model(
    sku="H6076",
    protocol_ids=_PROTOCOL_IDS,
    capabilities=frozenset(
        {
            Capability.POWER,
            Capability.BRIGHTNESS,
            Capability.RGB,
            Capability.COLOUR_TEMP,
            Capability.SCENE,
            Capability.MUSIC,
            Capability.SEGMENT_RGB,
            Capability.SEGMENT_BRIGHTNESS,
        }
    ),
    commands=StandardCommands(
        segments=7,
        kelvin=KelvinRange(2200, 6500),
        writers=Writers(music_selector=MUSIC_SELECTOR_0F),
    ),
    status=StandardStatus(
        segment_group_size=4,
        retained_palette=True,
        queries=Queries(colour_mode=COLOUR_MODE_1),
    ),
    scenes=Scenes("h6076", scene_formats=frozenset({0, 1})),
    effects={
        EffectKind.PAINTED: replace(DIY_ROUTE, default_code=800),
        EffectKind.PALETTE: replace(DIY_ROUTE, default_code=24),
        EffectKind.PALETTE_COMBINED: replace(DIY_ROUTE, default_code=24),
    },
    paint=PHYSICAL_IC_PAINT,
    palette=PaletteSpec(
        families=(
            PaletteFamily(0, "fade", "Fade", (PaletteSubstyle(1, "1", "Fade 1"), PaletteSubstyle(0, "2", "Fade 2"))),
            PaletteFamily(
                5,
                "breathe",
                "Breathe",
                (
                    PaletteSubstyle(1, "1", "Breathe 1"),
                    PaletteSubstyle(0, "2", "Breathe 2"),
                    PaletteSubstyle(2, "3", "Breathe 3"),
                ),
            ),
            PaletteFamily(
                1,
                "jumping",
                "Jumping",
                (PaletteSubstyle(2, "1", "Jumping 1"), PaletteSubstyle(0, "2", "Jumping 2")),
            ),
            PaletteFamily(24, "accumulation", "Accumulation", (PaletteSubstyle(0, "default", "Default"),)),
            PaletteFamily(10, "chase", "Chase", (PaletteSubstyle(0, "default", "Default"),)),
            PaletteFamily(
                9,
                "stream",
                "Stream",
                (PaletteSubstyle(13, "1", "Stream 1"), PaletteSubstyle(14, "2", "Stream 2")),
            ),
            PaletteFamily(25, "jet", "Jet", (PaletteSubstyle(0, "default", "Default"),)),
            PaletteFamily(
                4,
                "music",
                "Music",
                (
                    PaletteSubstyle(8, "1", "Music 1"),
                    PaletteSubstyle(17, "2", "Music 2"),
                    PaletteSubstyle(18, "3", "Music 3"),
                    PaletteSubstyle(11, "4", "Music 4"),
                    PaletteSubstyle(16, "5", "Music 5"),
                ),
                supports_multi=False,
            ),
        ),
        basic_speed_min=0,
        combined_speed_min=0,
    ),
    lights=14,
    controls=frozenset({Control.GRADUAL}),
    rules=(
        Rule(
            "colour temperature range by protocol ID",
            cases=(
                Case((When(protocol_ids=frozenset({ProtocolId(2, 1)})),), {"commands.kelvin": KelvinRange(2700, 6500)}),
            ),
            otherwise={"commands.kelvin": KelvinRange(2200, 6500)},
        ),
        Rule(
            "extended music modes",
            cases=(
                Case(
                    (When("1.02.00", protocol_ids=_PROTOCOL_IDS),),
                    {
                        "music": Music(
                            modes=(
                                *_LEGACY_MUSIC_MODES,
                                MusicMode("skittles", 0x4D, MusicPreset(MUSIC_PALETTE, {})),
                                MusicMode("torch", 0x50, MusicPreset(MUSIC_PALETTE, {})),
                                MusicMode("candy_crush", 0x4E, MusicPreset(MUSIC_PALETTE, {})),
                                MusicMode("fusion", 0x4F, MusicPreset(MUSIC_PALETTE, {})),
                                MusicMode("shiny", 0x51, MusicPreset(MUSIC_PALETTE, {})),
                                MusicMode(
                                    "separation",
                                    0x32,
                                    MusicPreset(MUSIC_PALETTE, {"point": 2, "gradient": 0, "speed": 97}),
                                    parameters={
                                        "point": MusicParameterSpec("number", 2, 1, 3),
                                        "gradient": MusicParameterSpec("switch", False),
                                    },
                                ),
                            )
                        )
                    },
                ),
            ),
            otherwise={"music": Music(modes=_LEGACY_MUSIC_MODES)},
        ),
    ),
)
