"""H6125 LED Strip."""

from .. import effects
from ..vocab import (
    BRANDED_AND_GBK_NAMES,
    COLOUR_SEGMENTS,
    EARLY_COMMANDS,
    EARLY_EDITOR_ROUTE,
    EARLY_GRADUAL_FACETS,
    FLAGGED_COLOUR_QUERY,
    MASKED_COLOUR,
    MASKED_MUSIC,
    MASKED_MUSIC_MODES,
    PHYSICAL_IC_PAINT,
    RGBIC_LOCAL_SCENES,
    STANDARD_CONFIRM,
    STANDARD_GRADUAL_FACETS,
    STANDARD_MUSIC_MODES,
    STANDARD_PALETTE,
    BrightnessRegister,
    Capability,
    Case,
    Control,
    EarlyMusicCode,
    EffectKind,
    Geometry,
    IdentityPolicy,
    KelvinRange,
    Model,
    Music,
    MusicMode,
    Outcome,
    ProtocolId,
    Queries,
    Read,
    Recipe,
    Rule,
    Scenes,
    StandardCommands,
    StandardStatus,
    When,
    Writers,
)

_ONE_X = frozenset({ProtocolId(1, 1), ProtocolId(1, 2)})
_TEN_X = frozenset({ProtocolId(10, 1), ProtocolId(10, 2), ProtocolId(10, 3)})
_PROTOCOL_IDS = _ONE_X | _TEN_X
_EARLY_CATALOGUE_IDS = frozenset({ProtocolId(1, 2), ProtocolId(10, 2)})
_WIDE_KELVIN_RANGE = (When("1.03.01"), When(protocol_ids=frozenset({ProtocolId(10, 3)})))
_BUILT_IN_SCENES = RGBIC_LOCAL_SCENES - {0, 1}
_BUILT_IN_MUSIC_MODES = (
    MusicMode("energetic", EarlyMusicCode.energetic, colour_modes=(), default_colour_mode=None),
    MusicMode("rhythm", EarlyMusicCode.rhythm_without_style),
    MusicMode("spectrum", EarlyMusicCode.spectrum),
    MusicMode("rolling", EarlyMusicCode.rolling),
)
_CATALOGUE = (When("1.04.00"), When("1.03.01", protocol_ids=_EARLY_CATALOGUE_IDS))
_STANDARD_COMMAND_VERSIONS = (When("1.03.01", protocol_ids=_TEN_X), When(protocol_ids=frozenset({ProtocolId(10, 3)})))
_BRIGHTNESS_REGISTER = BrightnessRegister(6, 254)
_REVISED_BRIGHTNESS_REGISTER = BrightnessRegister(20, 254)
_COMMANDS = StandardCommands(
    kelvin=KelvinRange(2700, 6500),
)

MODEL = Model(
    sku="H6125",
    identity=IdentityPolicy(
        protocol_ids=_PROTOCOL_IDS,
        protocol_id_names=BRANDED_AND_GBK_NAMES,
    ),
    capabilities=frozenset(
        {
            Capability.POWER,
            Capability.BRIGHTNESS,
            Capability.RGB,
            Capability.COLOUR_TEMP,
            Capability.SEGMENT_RGB,
            Capability.SCENE,
            Capability.MUSIC,
        }
    ),
    geometry=Geometry(sections=15, lights=50, fit_layered=True),
    commands=_COMMANDS,
    status=StandardStatus(
        retained_palette=True,
        queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY),
    ),
    scenes=Scenes("h6125", scene_formats=frozenset({0})),
    music=Music(),
    confirm={**STANDARD_CONFIRM, Capability.COLOUR_TEMP: Read.SEGMENTS},
    controls=frozenset({Control.GRADUAL}),
    palette=STANDARD_PALETTE,
    rules=(
        Rule(
            "brightness register",
            cases=(
                Case(
                    _STANDARD_COMMAND_VERSIONS,
                    Outcome(
                        commands_brightness=_COMMANDS.brightness,
                        status_brightness_reply=StandardStatus.brightness_reply,
                        commands_writers_brightness=_COMMANDS.writers.brightness,
                    ),
                ),
                Case(
                    (When("1.03.01", "1.00.04"),),
                    Outcome(
                        commands_brightness=_REVISED_BRIGHTNESS_REGISTER.to_wire,
                        status_brightness_reply=_REVISED_BRIGHTNESS_REGISTER.from_wire,
                        commands_writers_brightness=EARLY_COMMANDS.brightness,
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
            "device page scene selectors",
            cases=(
                Case(
                    (
                        *_CATALOGUE,
                        When(protocol_ids=frozenset({ProtocolId(10, 3)})),
                    ),
                    Outcome(scenes_selector_codes=frozenset()),
                ),
                Case((When("1.03.01", protocol_ids=_ONE_X),), Outcome(scenes_selector_codes=RGBIC_LOCAL_SCENES)),
                Case((When("1.03.01"),), Outcome(scenes_selector_codes=frozenset())),
            ),
            otherwise=Outcome(scenes_selector_codes=_BUILT_IN_SCENES),
        ),
        Rule(
            "device page Kelvin range",
            cases=(Case(_WIDE_KELVIN_RANGE, Outcome(commands_kelvin=KelvinRange(2000, 9000))),),
            otherwise=Outcome(commands_kelvin=KelvinRange(2700, 6500)),
        ),
        Rule(
            "part brightness",
            cases=(
                Case(
                    (
                        When(protocol_ids=_TEN_X),
                        When("1.06.00", "1.00.03", protocol_ids=_ONE_X),
                    ),
                    Outcome(
                        capabilities_segment_brightness=True,
                        capabilities_segment_colour_temp=True,
                        status_segment_group_size=3,
                        status_queries_segments=Queries().segments,
                        effects_painted=effects.editor_routes[EffectKind.PAINTED],
                        paint=PHYSICAL_IC_PAINT,
                    ),
                ),
            ),
            otherwise=Outcome(
                capabilities_segment_brightness=False,
                capabilities_segment_colour_temp=False,
                status_segment_group_size=4,
                status_queries_segments=COLOUR_SEGMENTS,
                effects_painted=None,
                paint=None,
            ),
        ),
        Rule(
            "colour writer",
            cases=(
                Case(
                    (When("1.03.01", protocol_ids=_TEN_X), When("1.06.00", "1.00.03")),
                    Outcome(commands_writers_static_colour=Writers().static_colour),
                ),
            ),
            otherwise=Outcome(commands_writers_static_colour=MASKED_COLOUR),
        ),
        Rule(
            "gradual register",
            cases=(Case(_STANDARD_COMMAND_VERSIONS, STANDARD_GRADUAL_FACETS),),
            otherwise=EARLY_GRADUAL_FACETS,
        ),
        Rule(
            "music selector by device page and protocol type",
            cases=(
                Case(
                    _STANDARD_COMMAND_VERSIONS,
                    Outcome(music_modes=STANDARD_MUSIC_MODES, commands_writers_music_selector=Writers().music_selector),
                ),
                Case(
                    (When("1.03.01", protocol_ids=_ONE_X),),
                    Outcome(music_modes=MASKED_MUSIC_MODES, commands_writers_music_selector=MASKED_MUSIC),
                ),
            ),
            otherwise=Outcome(
                music_modes=_BUILT_IN_MUSIC_MODES,
                commands_writers_music_selector=EARLY_COMMANDS.music_selector,
            ),
        ),
        Rule(
            "format 1 catalogue scenes",
            cases=(Case((When("1.06.00", "1.00.03"),), Outcome(scenes_scene_formats=frozenset({0, 1}))),),
            otherwise=Outcome(scenes_scene_formats=frozenset({0})),
        ),
        Rule(
            "scene catalogue uploads",
            cases=(Case(_CATALOGUE, Outcome(scenes_uploads=True)),),
            otherwise=Outcome(scenes_uploads=False),
        ),
        Rule(
            "DIY transport by protocol type",
            cases=(
                Case(
                    (When(protocol_ids=_TEN_X),),
                    Outcome(
                        effects_palette=effects.editor_routes[EffectKind.PALETTE],
                        effects_palette_combined=effects.editor_routes[EffectKind.PALETTE_COMBINED],
                    ),
                ),
            ),
            otherwise=Outcome(
                effects_palette=EARLY_EDITOR_ROUTE,
                effects_palette_combined=EARLY_EDITOR_ROUTE,
            ),
        ),
        Rule(
            "uploaded music modes",
            cases=(
                Case(
                    (
                        When("1.07.00", protocol_ids=_ONE_X),
                        When("2.04.00", "2.01.00", hardware_below="2.02.00", protocol_ids=_TEN_X),
                        When("3.01.00", "3.00.00", hardware_below="3.04.00", protocol_ids=_TEN_X),
                        When("3.01.00", "3.05.00", hardware_below="4.00.00", protocol_ids=_TEN_X),
                    ),
                    Outcome(music_recipe=Recipe.RGBIC),
                ),
            ),
            otherwise=Outcome(music_recipe=None),
        ),
        Rule(
            "catalogue layered effects",
            cases=(
                Case(
                    (*_CATALOGUE, *_STANDARD_COMMAND_VERSIONS),
                    Outcome(
                        effects_layered=effects.editor_routes[EffectKind.LAYERED],
                        layered_recipe=Recipe.NORMAL,
                    ),
                ),
            ),
            otherwise=Outcome(effects_layered=None, layered_recipe=None),
        ),
    ),
)
