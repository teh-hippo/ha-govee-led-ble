"""H6144 RGBIC Strip Lights: two 5 m strips with 50 lights and 15 colour sections."""

from .. import capabilities, scenes
from ..vocab import (
    COLOUR_SEGMENTS,
    EARLY_COMMANDS,
    EARLY_EDITOR_ROUTE,
    EDITOR_ROUTE,
    FLAGGED_COLOUR_QUERY,
    MASKED_COLOUR,
    MASKED_MUSIC_MODES,
    PHYSICAL_IC_PAINT,
    SHORT_ENERGETIC_MUSIC,
    STANDARD_MUSIC_MODES,
    STANDARD_PALETTE,
    WORKSHOP_ROUTE,
    BrightnessRegister,
    Capability,
    Case,
    Control,
    EffectRoute,
    Geometry,
    IdentityPolicy,
    KelvinRange,
    Model,
    Music,
    Outcome,
    Pacing,
    ProtocolId,
    Queries,
    Recipe,
    Rule,
    Scenes,
    SectionColour,
    StandardCommands,
    StandardStatus,
    Start,
    Transfer,
    When,
)

_TELINK = frozenset({ProtocolId(1, 1), ProtocolId(1, 2)})
_BK = frozenset({ProtocolId(2, 1)})
_SECTION_LEVELS = (
    When("0.00.01", "0.00.01", hardware_below="1.00.00"),
    When("1.06.00", "1.00.01", hardware_below="2.00.00"),
    When("0.00.01", "2.00.00"),
)
_SCENE_GATE = (When("1.04.00"), When(protocol_ids=frozenset({ProtocolId(1, 2)})))
_NORMAL_DIY = (*_SCENE_GATE, *_SECTION_LEVELS)
_BRIGHTNESS = BrightnessRegister(20, 254)
_COMMANDS = StandardCommands(kelvin=KelvinRange(2000, 9000), repeats_section_levels=False)

MODEL = Model(
    sku="H6144",
    identity=IdentityPolicy(
        protocol_ids=_TELINK | _BK,
        require_listed_protocol_id=True,
    ),
    capabilities=capabilities.segmented_rgbic - {Capability.SEGMENT_BRIGHTNESS},
    geometry=Geometry(sections=15, lights=50),
    commands=_COMMANDS,
    status=StandardStatus(section_colour=SectionColour.TINT, queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY)),
    music=Music(),
    scenes=Scenes("h6144"),
    palette=STANDARD_PALETTE,
    rules=(
        Rule(
            "colour controller and part brightness",
            cases=(
                Case(
                    _SECTION_LEVELS,
                    Outcome(
                        commands_writers_static_colour=_COMMANDS.writers.static_colour,
                        capabilities_segment_brightness=True,
                        status_segment_group_size=3,
                        status_queries_segments=Queries().segments,
                        effects_painted=EffectRoute(Transfer.BYTE_INDEX, Start.DIY, default_code=800),
                        paint=PHYSICAL_IC_PAINT,
                    ),
                ),
            ),
            otherwise=Outcome(
                commands_writers_static_colour=MASKED_COLOUR,
                capabilities_segment_brightness=False,
                status_segment_group_size=4,
                status_queries_segments=COLOUR_SEGMENTS,
                effects_painted=None,
                paint=None,
            ),
        ),
        Rule(
            "brightness register on Telink controllers",
            cases=(
                Case(
                    (When(protocol_ids=_TELINK),),
                    Outcome(
                        commands_brightness=_BRIGHTNESS.to_wire,
                        status_brightness_reply=_BRIGHTNESS.from_wire,
                        commands_writers_brightness=EARLY_COMMANDS.brightness,
                    ),
                ),
            ),
            otherwise=Outcome(
                commands_brightness=_COMMANDS.brightness,
                status_brightness_reply=StandardStatus.brightness_reply,
                commands_writers_brightness=_COMMANDS.writers.brightness,
            ),
        ),
        Rule(
            "music selector on Telink controllers",
            cases=(
                Case(
                    (When(protocol_ids=_TELINK),),
                    Outcome(commands_writers_music_selector=SHORT_ENERGETIC_MUSIC, music_modes=MASKED_MUSIC_MODES),
                ),
            ),
            otherwise=Outcome(
                commands_writers_music_selector=_COMMANDS.writers.music_selector, music_modes=STANDARD_MUSIC_MODES
            ),
        ),
        Rule(
            "companion music",
            cases=(
                Case(
                    (
                        When("1.07.00", "1.00.00", hardware_below="2.00.00", protocol_ids=_TELINK),
                        When("2.04.00", "2.01.00", hardware_below="2.02.00", protocol_ids=_BK),
                    ),
                    Outcome(music_recipe=Recipe.RGBIC),
                ),
            ),
            otherwise=Outcome(music_recipe=None),
        ),
        Rule(
            "palette transfer",
            cases=(
                Case(
                    (When(protocol_ids=_BK),),
                    Outcome(effects_palette=EDITOR_ROUTE, effects_palette_combined=EDITOR_ROUTE),
                ),
            ),
            otherwise=Outcome(effects_palette=EARLY_EDITOR_ROUTE, effects_palette_combined=EARLY_EDITOR_ROUTE),
        ),
        Rule(
            "normal template DIY version",
            cases=(
                Case(
                    _NORMAL_DIY,
                    Outcome(effects_layered=WORKSHOP_ROUTE, layered_recipe=Recipe.NORMAL),
                ),
            ),
            otherwise=Outcome(effects_layered=None, layered_recipe=None),
        ),
        Rule(
            "catalogue scene format",
            cases=(
                Case(
                    _SECTION_LEVELS,
                    Outcome(scenes_scene_formats=frozenset({0, 1})),
                ),
            ),
            otherwise=Outcome(scenes_scene_formats=frozenset({0})),
        ),
        Rule(
            "catalogue scene upload admission",
            cases=(Case(_SCENE_GATE, Outcome(scenes_uploads=True)),),
            otherwise=Outcome(scenes_uploads=False),
        ),
        Rule(
            "local scene roster",
            cases=(Case(_SCENE_GATE, Outcome(scenes_selector_codes=frozenset())),),
            otherwise=Outcome(scenes_selector_codes=scenes.RGBIC_LOCAL_SCENES),
        ),
    ),
    controls=frozenset({Control.GRADUAL}),
    pacing=Pacing(byte_index_upload_interval=0.12),
)
