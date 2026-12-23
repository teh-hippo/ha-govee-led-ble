"""H6072 Floor Lamp."""

from .. import scenes
from ..vocab import (
    BIG_ENDIAN_DIRECT_COLOUR,
    COLOUR_SEGMENTS,
    EDITOR_ROUTE,
    FLOOR_LAMP_MUSIC,
    PHYSICAL_IC_PAINT,
    RGB_SCENE_OPERATIONS,
    RHYTHM_FLAG_MUSIC_SELECTOR,
    WORKSHOP_ROUTE,
    Capability,
    Case,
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
    ProtocolId,
    Queries,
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
    reported_kelvin=KelvinRange(2000, 9000, display=(2200, 6500)),
    segment_group_size=3,
    section_colour=SectionColour.TINT,
    retained_palette=True,
)

MODEL = Model(
    sku="H6072",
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
            Capability.SEGMENT_COLOUR_TEMP,
        }
    ),
    geometry=Geometry(sections=8, lights=66),
    commands=StandardCommands(
        kelvin=KelvinRange(2000, 9000, display=(2200, 6500)),
        writers=Writers(music_selector=RHYTHM_FLAG_MUSIC_SELECTOR),
    ),
    status=_STATUS,
    scenes=Scenes("h6072", scene_formats=frozenset({0, 1})),
    effects={
        EffectKind.PALETTE: EDITOR_ROUTE,
        EffectKind.PALETTE_COMBINED: EDITOR_ROUTE,
        EffectKind.LAYERED: replace(WORKSHOP_ROUTE, upload_reply="status"),
    },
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
            "segmented brightness and colour layout",
            cases=(
                Case(
                    (When("1.00.11", "1.00.01"),),
                    Outcome(
                        capabilities_segment_brightness=True,
                        commands_writers_static_colour=Writers().static_colour,
                        status_queries_segments=Queries().segments,
                        effects_painted=EDITOR_ROUTE,
                        paint=PHYSICAL_IC_PAINT,
                    ),
                ),
            ),
            otherwise=Outcome(
                capabilities_segment_brightness=False,
                commands_writers_static_colour=BIG_ENDIAN_DIRECT_COLOUR,
                status_queries_segments=COLOUR_SEGMENTS,
                effects_painted=None,
                paint=None,
            ),
        ),
        Rule(
            "extended scene operations",
            cases=(Case((When("1.01.00"),), Outcome(scenes_operations=scenes.operations_with_all_layered_formats)),),
            otherwise=Outcome(scenes_operations=RGB_SCENE_OPERATIONS),
        ),
        Rule(
            "low blue light",
            cases=(Case((When("2.04.07"),), Outcome(controls_low_blue_light=True)),),
            otherwise=Outcome(controls_low_blue_light=False),
        ),
        Rule(
            "extended music modes",
            cases=(
                Case(
                    (
                        When("1.03.00", protocol_ids=frozenset({ProtocolId(1, 1)})),
                        When("2.02.00", protocol_ids=frozenset({ProtocolId(2, 1)})),
                    ),
                    Outcome(music=floor_lamp_music_with_presets(separation_speed=99)),
                ),
            ),
            otherwise=Outcome(music=FLOOR_LAMP_MUSIC),
        ),
    ),
)
