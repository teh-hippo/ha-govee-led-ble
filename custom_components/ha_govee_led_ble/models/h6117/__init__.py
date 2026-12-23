"""H6117 strip."""

from .. import status
from ..vocab import (
    BRANDED_AND_GBK_NAMES,
    COLOUR_SEGMENTS,
    EARLY_COMMANDS,
    EARLY_EDITOR_ROUTE,
    EDITOR_ROUTE,
    FLAGGED_COLOUR_QUERY,
    FLAGGED_WHOLE_COLOUR,
    MASKED_COLOUR,
    MASKED_MUSIC,
    MASKED_MUSIC_MODES,
    PHYSICAL_IC_PAINT,
    PLAIN_MUSIC,
    PLAIN_MUSIC_MODES,
    RGB_LOCAL_SCENES,
    RGBIC_LOCAL_SCENES,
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
    normal_presets,
    replace,
)

_EARLY_IDS = frozenset({ProtocolId(1, 1), ProtocolId(1, 2)})
_LATER_IDS = frozenset({ProtocolId(2, 1), ProtocolId(2, 2), ProtocolId(3, 1)})
_LIGHTS = 50
_COMMANDS = StandardCommands(kelvin=KelvinRange(2000, 9000))
_BRIGHTNESS = BrightnessRegister(6, 254)

MODEL = Model(
    sku="H6117",
    identity=IdentityPolicy(
        protocol_ids=_EARLY_IDS | _LATER_IDS,
        protocol_id_names=BRANDED_AND_GBK_NAMES,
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
    geometry=Geometry(sections=1, lights=_LIGHTS),
    commands=_COMMANDS,
    status=StandardStatus(queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY), companion_kelvin=KelvinRange(2000, 9000)),
    music=Music(),
    scenes=Scenes("h6117"),
    palette=STANDARD_PALETTE,
    rules=(
        Rule(
            "mode reply controller",
            cases=(Case((When(hardware_at_least="1.00.02"),), Outcome(status_remapped_mode=True)),),
            otherwise=Outcome(status_remapped_mode=False),
        ),
        Rule(
            "local scene controller roster",
            cases=(Case((When(hardware_at_least="1.00.02"),), Outcome(scenes_selector_codes=RGBIC_LOCAL_SCENES)),),
            otherwise=Outcome(scenes_selector_codes=RGB_LOCAL_SCENES),
        ),
        Rule(
            "logical colour sections and their read-back",
            cases=(
                Case(
                    (When(hardware_at_least="1.00.02"), When(firmware_at_least="1.03.18")),
                    Outcome(
                        geometry_sections=15,
                        capabilities_segment_rgb=True,
                        capabilities_segment_colour_temp=True,
                        status_connect=STANDARD_READS,
                        status_polled=STANDARD_POLLED,
                        status_mode_colour=False,
                        status_mode_colour_layout=None,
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
            ),
        ),
        Rule(
            "colour screen gradual switching",
            cases=(
                Case(
                    (When(hardware_at_least="1.00.02"), When(firmware_at_least="1.03.18")),
                    Outcome(controls_gradual=True),
                ),
            ),
            otherwise=Outcome(controls_gradual=False),
        ),
        Rule(
            "normal colour controller",
            cases=(
                Case(
                    (When("1.06.00", "1.00.02"),),
                    Outcome(commands_writers_static_colour=_COMMANDS.writers.static_colour),
                ),
                Case(
                    (When(hardware_at_least="1.00.02"), When(firmware_at_least="1.03.18")),
                    Outcome(commands_writers_static_colour=MASKED_COLOUR),
                ),
            ),
            otherwise=Outcome(commands_writers_static_colour=FLAGGED_WHOLE_COLOUR),
        ),
        Rule(
            "Telink brightness register",
            cases=(
                Case(
                    (When(protocol_ids=_EARLY_IDS),),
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
            "part-brightness support",
            cases=(
                Case(
                    (
                        When("1.06.00", "1.00.02"),
                        When(hardware_at_least="1.00.02", protocol_ids=_LATER_IDS),
                    ),
                    Outcome(
                        capabilities_segment_brightness=True,
                        status_segment_group_size=3,
                        status_queries_segments=Queries().segments,
                        effects_painted=EffectRoute(Transfer.BYTE_INDEX, Start.DIY, default_code=800),
                        paint=PHYSICAL_IC_PAINT,
                    ),
                ),
            ),
            otherwise=Outcome(
                capabilities_segment_brightness=False,
                status_segment_group_size=4,
                status_queries_segments=COLOUR_SEGMENTS,
                effects_painted=None,
                paint=None,
            ),
        ),
        Rule(
            "active music controller",
            cases=(
                Case(
                    (When(hardware_at_least="1.00.02", protocol_ids=_EARLY_IDS),),
                    Outcome(
                        commands_writers_music_selector=MASKED_MUSIC,
                        music_modes=MASKED_MUSIC_MODES,
                    ),
                ),
                Case(
                    (When(hardware_at_least="1.00.02", protocol_ids=_LATER_IDS),),
                    Outcome(
                        commands_writers_music_selector=_COMMANDS.writers.music_selector,
                        music_modes=STANDARD_MUSIC_MODES,
                    ),
                ),
            ),
            otherwise=Outcome(
                commands_writers_music_selector=PLAIN_MUSIC,
                music_modes=PLAIN_MUSIC_MODES,
            ),
        ),
        Rule(
            "companion music admission",
            cases=(
                Case(
                    (
                        When("1.07.00", "1.00.02", protocol_ids=_EARLY_IDS),
                        When("2.04.00", "2.01.00", hardware_below="2.02.00", protocol_ids=_LATER_IDS),
                        When("3.01.00", "3.00.00", hardware_below="3.04.00", protocol_ids=_LATER_IDS),
                        When("3.01.00", "3.05.00", hardware_below="4.00.00", protocol_ids=_LATER_IDS),
                    ),
                    Outcome(music_recipe=Recipe.RGBIC),
                ),
            ),
            otherwise=Outcome(music_recipe=None),
        ),
        Rule(
            "hardware screen palette roster",
            cases=(Case((When(hardware_at_least="1.00.02"),), Outcome(palette_families=STANDARD_PALETTE.families)),),
            otherwise=Outcome(
                palette_families=tuple(
                    replace(family, supports_multi=None) if family.supports_multi else family
                    for family in STANDARD_PALETTE.families
                    if family.code in {0, 1, 2, 3, 4}
                ),
            ),
        ),
        Rule(
            "legacy mixed palette admission",
            cases=(
                Case((When(firmware_at_least="1.02.03"),), Outcome(palette_multi_families=frozenset({0, 1, 2, 3}))),
            ),
            otherwise=Outcome(palette_multi_families=frozenset()),
        ),
        Rule(
            "normal palette upload transport",
            cases=(
                Case(
                    (When(protocol_ids=_LATER_IDS),),
                    Outcome(effects_palette=EDITOR_ROUTE, effects_palette_combined=EDITOR_ROUTE),
                ),
            ),
            otherwise=Outcome(effects_palette=EARLY_EDITOR_ROUTE, effects_palette_combined=EARLY_EDITOR_ROUTE),
        ),
        Rule(
            "normal template DIY version",
            cases=(
                Case(
                    (When("1.04.00", "1.00.02"), When(hardware_at_least="1.00.02", protocol_ids=_LATER_IDS)),
                    Outcome(
                        effects_layered=WORKSHOP_ROUTE,
                        layered_presets=normal_presets(_LIGHTS),
                    ),
                ),
            ),
            otherwise=Outcome(effects_layered=None, layered_presets=()),
        ),
        Rule(
            "layered scene format 1",
            cases=(Case((When("1.06.00", "1.00.02"),), Outcome(scenes_scene_formats=frozenset({0, 1}))),),
            otherwise=Outcome(scenes_scene_formats=frozenset({0})),
        ),
        Rule(
            "BLE scene upload admission",
            cases=(Case((When("1.04.00", "1.00.02"),), Outcome(scenes_uploads=True)),),
            otherwise=Outcome(scenes_uploads=False),
        ),
        Rule(
            "RGBIC power-off memory setting admission",
            cases=(
                Case(
                    (When(hardware_at_least="1.00.02", protocol_ids=frozenset({ProtocolId(3, 1)})),),
                    Outcome(controls_power_on_behaviour=True),
                ),
            ),
            otherwise=Outcome(controls_power_on_behaviour=False),
        ),
    ),
    pacing=Pacing(byte_index_upload_interval=0.12, identity_interval=0.12),
)
