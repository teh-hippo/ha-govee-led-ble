"""H6102 RGBIC TV strip."""

from .. import status
from ..vocab import (
    BRANDED_AND_GBK_NAMES,
    COLOUR_SEGMENTS,
    EARLY_COMMANDS,
    EARLY_EDITOR_ROUTE,
    EARLY_GRADUAL_FACETS,
    EDITOR_ROUTE,
    FLAGGED_COLOUR_QUERY,
    FLAGGED_WHOLE_COLOUR,
    MASKED_COLOUR,
    MASKED_MUSIC,
    MASKED_MUSIC_MODES,
    PHYSICAL_IC_PAINT,
    PLAIN_MUSIC_MODES,
    RETAINED_MUSIC,
    RGB_LOCAL_SCENES,
    RGBIC_LOCAL_SCENES,
    STANDARD_GRADUAL_FACETS,
    STANDARD_MUSIC_MODES,
    STANDARD_PALETTE,
    STANDARD_POLLED,
    STANDARD_READS,
    WORKSHOP_ROUTE,
    BrightnessRegister,
    Capability,
    Case,
    Clock,
    EffectRoute,
    Geometry,
    IdentityPolicy,
    KelvinRange,
    Model,
    Music,
    Outcome,
    Pacing,
    PolledRead,
    ProtocolId,
    Queries,
    Read,
    Recipe,
    Rule,
    Scenes,
    StandardCommands,
    StandardStatus,
    Start,
    Transfer,
    When,
    WholeColourLayout,
    replace,
)

_LATER = frozenset({ProtocolId(10, 1), ProtocolId(10, 2)})
_EARLY = frozenset({ProtocolId(1, 1), ProtocolId(1, 2)})
_REMAPPED = When("1.03.01")
_UPLOADS = (When("1.04.00"), When("1.03.01", protocol_ids=frozenset({ProtocolId(1, 2), ProtocolId(10, 2)})))
_EXTENDED = (When("1.06.00", "1.00.03"), When("1.03.01", protocol_ids=_LATER))
_BRIGHTNESS_REGISTER = BrightnessRegister(20, 254)
_COMMANDS = StandardCommands(kelvin=KelvinRange(2000, 9000))
_EARLY_SLOT_UPLOAD = replace(EARLY_EDITOR_ROUTE, upload_destination=True)

MODEL = Model(
    sku="H6102",
    identity=IdentityPolicy(
        protocol_ids=_EARLY | _LATER,
        protocol_id_names=BRANDED_AND_GBK_NAMES,
        configured_identity_keys=("h6102_app_firmware", "h6102_app_hardware", "h6102_pact"),
        synthetic_hardware_before="1.01.20",
    ),
    capabilities=frozenset(
        {
            Capability.POWER,
            Capability.BRIGHTNESS,
            Capability.RGB,
            Capability.COLOUR_TEMP,
            Capability.SCENE,
            Capability.MUSIC,
        }
    ),
    geometry=Geometry(sections=1, lights=60),
    commands=_COMMANDS,
    status=StandardStatus(queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY), companion_kelvin=KelvinRange(2000, 9000)),
    music=Music(),
    scenes=Scenes("h6102"),
    palette=STANDARD_PALETTE,
    rules=(
        Rule(
            "sectioned colour controller",
            cases=(
                Case(
                    (_REMAPPED,),
                    Outcome(
                        geometry_sections=15,
                        capabilities_segment_rgb=True,
                        capabilities_segment_colour_temp=True,
                        status_connect=STANDARD_READS,
                        status_polled=STANDARD_POLLED,
                        status_mode_colour=False,
                        status_mode_colour_layout=None,
                        status_legacy_scene_id=False,
                        status_remapped_mode=True,
                    ),
                ),
            ),
            otherwise=Outcome(
                geometry_sections=1,
                capabilities_segment_rgb=False,
                capabilities_segment_colour_temp=False,
                status_connect=status.connection_reads,
                status_polled=(
                    PolledRead(Read.POWER, Clock.EVERY_POLL),
                    PolledRead(Read.BRIGHTNESS, Clock.STATE),
                    PolledRead(Read.COLOUR_MODE, Clock.STATE),
                ),
                status_mode_colour=True,
                status_mode_colour_layout=WholeColourLayout.FLAGGED,
                status_legacy_scene_id=True,
                status_remapped_mode=False,
            ),
        ),
        Rule(
            "colour selector",
            cases=(
                Case(_EXTENDED, Outcome(commands_writers_static_colour=_COMMANDS.writers.static_colour)),
                Case((_REMAPPED,), Outcome(commands_writers_static_colour=MASKED_COLOUR)),
            ),
            otherwise=Outcome(commands_writers_static_colour=FLAGGED_WHOLE_COLOUR),
        ),
        Rule(
            "section brightness and page format",
            cases=(
                Case(
                    _EXTENDED,
                    Outcome(
                        capabilities_segment_brightness=True,
                        status_segment_group_size=3,
                        status_queries_segments=Queries().segments,
                        effects_painted=EffectRoute(Transfer.BYTE_INDEX, Start.DIY, default_code=800),
                        paint=PHYSICAL_IC_PAINT,
                    ),
                ),
                Case(
                    (_REMAPPED,),
                    Outcome(
                        capabilities_segment_brightness=False,
                        status_segment_group_size=4,
                        status_queries_segments=COLOUR_SEGMENTS,
                        effects_painted=None,
                        paint=None,
                    ),
                ),
            ),
            otherwise=Outcome(
                capabilities_segment_brightness=False,
                status_segment_group_size=None,
                status_queries_segments=Queries().segments,
                effects_painted=None,
                paint=None,
            ),
        ),
        Rule(
            "brightness register",
            cases=(
                Case(
                    (When("1.03.01", protocol_ids=_LATER),),
                    Outcome(
                        commands_brightness=_COMMANDS.brightness,
                        status_brightness_reply=StandardStatus.brightness_reply,
                        commands_writers_brightness=_COMMANDS.writers.brightness,
                    ),
                ),
            ),
            otherwise=Outcome(
                commands_brightness=_BRIGHTNESS_REGISTER.to_wire,
                status_brightness_reply=_BRIGHTNESS_REGISTER.from_wire,
                commands_writers_brightness=EARLY_COMMANDS.brightness,
            ),
        ),
        Rule(
            "music controller",
            cases=(
                Case(
                    (When("1.03.01", protocol_ids=_LATER),),
                    Outcome(
                        commands_writers_music_selector=_COMMANDS.writers.music_selector,
                        status_reuse_music_colour=False,
                        music_modes=STANDARD_MUSIC_MODES,
                        music_sensitivity_max=99,
                    ),
                ),
                Case(
                    (_REMAPPED,),
                    Outcome(
                        commands_writers_music_selector=MASKED_MUSIC,
                        status_reuse_music_colour=False,
                        music_modes=MASKED_MUSIC_MODES,
                        music_sensitivity_max=99,
                    ),
                ),
            ),
            otherwise=Outcome(
                commands_writers_music_selector=RETAINED_MUSIC,
                status_reuse_music_colour=True,
                music_modes=PLAIN_MUSIC_MODES,
                music_sensitivity_max=0,
            ),
        ),
        Rule(
            "companion music",
            cases=(
                Case(
                    (
                        When("1.07.00", protocol_ids=_EARLY),
                        When("2.04.00", "2.01.00", hardware_below="2.02.00", protocol_ids=_LATER),
                        When("3.01.00", "3.00.00", hardware_below="3.04.00", protocol_ids=_LATER),
                        When("3.01.00", "3.05.00", hardware_below="4.00.00", protocol_ids=_LATER),
                    ),
                    Outcome(music_recipe=Recipe.RGBIC),
                ),
            ),
            otherwise=Outcome(music_recipe=None),
        ),
        Rule(
            "section blending",
            cases=(Case((_REMAPPED,), Outcome(controls_gradual=True)),),
            otherwise=Outcome(controls_gradual=False),
        ),
        Rule(
            "section blending register",
            cases=(Case((When(protocol_ids=_EARLY),), EARLY_GRADUAL_FACETS),),
            otherwise=STANDARD_GRADUAL_FACETS,
        ),
        Rule(
            "current limit",
            cases=(Case((When("1.01.20", "1.00.02"),), Outcome(controls_current_limit=True)),),
            otherwise=Outcome(controls_current_limit=False),
        ),
        Rule(
            "palette roster",
            cases=(
                Case((_REMAPPED,), Outcome(palette_families=STANDARD_PALETTE.families)),
                Case((When("1.01.20"),), Outcome(palette_families=STANDARD_PALETTE.families[:5])),
            ),
            otherwise=Outcome(
                palette_families=tuple(
                    replace(family, supports_multi=False, palette_max=4)
                    for family in STANDARD_PALETTE.families
                    if family.code in {0, 1, 2, 3, 4}
                )
            ),
        ),
        Rule(
            "palette transfer",
            cases=(
                Case(
                    (When("1.03.01", protocol_ids=_LATER),),
                    Outcome(effects_palette=EDITOR_ROUTE, effects_palette_combined=EDITOR_ROUTE),
                ),
                Case(
                    (_REMAPPED,),
                    Outcome(effects_palette=EARLY_EDITOR_ROUTE, effects_palette_combined=EARLY_EDITOR_ROUTE),
                ),
                Case(
                    (When("1.01.20"),),
                    Outcome(effects_palette=_EARLY_SLOT_UPLOAD, effects_palette_combined=_EARLY_SLOT_UPLOAD),
                ),
            ),
            otherwise=Outcome(effects_palette=_EARLY_SLOT_UPLOAD, effects_palette_combined=None),
        ),
        Rule(
            "mixed palette roster",
            cases=(Case((When("1.01.20"),), Outcome(palette_multi_families=frozenset({0, 1, 2, 3}))),),
            otherwise=Outcome(palette_multi_families=frozenset()),
        ),
        Rule(
            "direct catalogue scene format",
            cases=(
                Case(
                    (
                        When("1.06.00", "1.00.03"),
                        When("1.06.00", "1.00.02", protocol_ids=_LATER | {ProtocolId(1, 2)}),
                    ),
                    Outcome(scenes_scene_formats=frozenset({0, 1})),
                ),
            ),
            otherwise=Outcome(scenes_scene_formats=frozenset({0})),
        ),
        Rule(
            "scene uploads",
            cases=(
                Case(
                    _UPLOADS,
                    Outcome(scenes_uploads=True),
                ),
            ),
            otherwise=Outcome(scenes_uploads=False),
        ),
        Rule(
            "layered editor",
            cases=(
                Case(
                    (*_UPLOADS, When("1.03.01", protocol_ids=_LATER)),
                    Outcome(
                        effects_layered=WORKSHOP_ROUTE,
                        layered_recipe=Recipe.NORMAL,
                    ),
                ),
            ),
            otherwise=Outcome(effects_layered=None, layered_recipe=None),
        ),
        Rule(
            "local scenes",
            cases=(Case((_REMAPPED,), Outcome(scenes_selector_codes=RGBIC_LOCAL_SCENES)),),
            otherwise=Outcome(scenes_selector_codes=RGB_LOCAL_SCENES),
        ),
    ),
    pacing=Pacing(byte_index_upload_interval=0.12),
)
