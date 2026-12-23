"""H6076 Floor Lamp Basic."""

from ..vocab import (
    EDITOR_ROUTE,
    FLAGGED_COLOUR_QUERY,
    FLOOR_LAMP_MUSIC,
    PHYSICAL_IC_PAINT,
    RHYTHM_FLAG_MUSIC_SELECTOR,
    STANDARD_CONFIRM,
    Capability,
    Case,
    Clock,
    ConnectRead,
    Control,
    EffectKind,
    Geometry,
    IdentityPolicy,
    KelvinRange,
    Model,
    Outcome,
    PaletteFamily,
    PaletteSpec,
    PaletteSubstyle,
    PolledRead,
    ProtocolId,
    Queries,
    Read,
    Rule,
    Scenes,
    SectionColour,
    StandardCommands,
    StandardStatus,
    When,
    Writers,
    floor_lamp_music_with_presets,
    replace,
)

_PROTOCOL_IDS = frozenset({ProtocolId(1, 1), ProtocolId(2, 1)})
_STATUS = StandardStatus(
    segment_group_size=4,
    section_colour=SectionColour.TINT,
    retained_palette=True,
    queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY),
)

MODEL = Model(
    sku="H6076",
    identity=IdentityPolicy(protocol_ids=_PROTOCOL_IDS),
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
    geometry=Geometry(sections=7, lights=14),
    commands=StandardCommands(
        kelvin=KelvinRange(2200, 6500),
        writers=Writers(music_selector=RHYTHM_FLAG_MUSIC_SELECTOR),
    ),
    status=_STATUS,
    scenes=Scenes("h6076", scene_formats=frozenset({0, 1})),
    effects={
        EffectKind.PAINTED: EDITOR_ROUTE,
        EffectKind.PALETTE: EDITOR_ROUTE,
        EffectKind.PALETTE_COMBINED: EDITOR_ROUTE,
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
    controls=frozenset({Control.GRADUAL}),
    rules=(
        Rule(
            "combined status by protocol ID",
            cases=(
                Case(
                    (When(protocol_ids=frozenset({ProtocolId(2, 1)})),),
                    Outcome(
                        status=replace(
                            _STATUS,
                            connect=(ConnectRead(Read.COLOUR_MODE),),
                            polled=(
                                PolledRead(Read.POWER, Clock.EVERY_POLL),
                                PolledRead(Read.COLOUR_MODE, Clock.STATE),
                            ),
                            bulk=frozenset({Read.SEGMENTS, Read.GRADUAL}),
                            bulk_partial=True,
                        ),
                        confirm={**STANDARD_CONFIRM, Capability.BRIGHTNESS: Read.COLOUR_MODE},
                    ),
                ),
            ),
            otherwise=Outcome(status=_STATUS, confirm=STANDARD_CONFIRM),
        ),
        Rule(
            "colour temperature range by protocol ID",
            cases=(
                Case(
                    (When(protocol_ids=frozenset({ProtocolId(2, 1)})),),
                    Outcome(commands_kelvin=KelvinRange(2700, 6500)),
                ),
            ),
            otherwise=Outcome(commands_kelvin=KelvinRange(2200, 6500)),
        ),
        Rule(
            "extended music modes",
            cases=(
                Case(
                    (When("1.02.00", protocol_ids=_PROTOCOL_IDS),),
                    Outcome(music=floor_lamp_music_with_presets(separation_speed=97)),
                ),
            ),
            otherwise=Outcome(music=FLOOR_LAMP_MUSIC),
        ),
    ),
)
