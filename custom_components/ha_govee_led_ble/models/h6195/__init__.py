"""Govee Smart Multicolour Strip Light with two 10 m RGB strips."""

from .. import status
from ..vocab import (
    EARLY_COMMANDS,
    EARLY_EDITOR_ROUTE,
    EDITOR_ROUTE,
    FLAGGED_COLOUR_QUERY,
    RGB_MUSIC,
    RGB_MUSIC_WITH_PALETTE,
    RGB_SCENE_OPERATIONS,
    STANDARD_CONFIRM,
    WHOLE_BASIC_FAMILIES,
    WHOLE_COLOUR,
    WHOLE_MUSIC,
    BrightnessRegister,
    Capability,
    Case,
    Clock,
    ConnectRead,
    Control,
    Geometry,
    KelvinRange,
    Model,
    Music,
    Outcome,
    Pacing,
    PaletteSpec,
    PolledRead,
    ProtocolId,
    Queries,
    Read,
    Register,
    Rule,
    Scenes,
    StandardCommands,
    StandardStatus,
    When,
    WholeColourLayout,
    Writers,
    brightness_percent,
    replace,
)

_PERCENT_CONTROLLER = frozenset({ProtocolId(2, 1)})
_BRIGHTNESS_REGISTER = BrightnessRegister(6, 254)
_WRITERS = Writers()
_PERCENT = When(protocol_ids=_PERCENT_CONTROLLER)
_BUILT_IN_SCENES = frozenset({4, 5, 7, 8, 9, 10, 16})
_NUMBERED_EARLY_EDITOR = replace(EARLY_EDITOR_ROUTE, upload_destination=True)

MODEL = Model(
    sku="H6195",
    protocol_ids=frozenset({ProtocolId(1, 1), ProtocolId(1, 2)}) | _PERCENT_CONTROLLER,
    require_listed_protocol_id=True,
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
    geometry=Geometry(sections=1),
    commands=StandardCommands(
        kelvin=KelvinRange(2000, 9000),
        writers=Writers(static_colour=WHOLE_COLOUR),
    ),
    status=StandardStatus(
        connect=(*status.VERSION_READS, ConnectRead(Read.PROTOCOL_ID), *status.connection_reads),
        polled=(
            PolledRead(Read.POWER, Clock.EVERY_POLL),
            PolledRead(Read.BRIGHTNESS, Clock.STATE),
            PolledRead(Read.COLOUR_MODE, Clock.STATE),
        ),
        mode_colour=True,
        mode_colour_layout=WholeColourLayout.SIGNED_KELVIN,
        inline_music_snapshot=True,
        queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY),
    ),
    confirm={**STANDARD_CONFIRM, Capability.RGB: Read.COLOUR_MODE, Capability.COLOUR_TEMP: Read.COLOUR_MODE},
    music=Music(),
    scenes=Scenes("h6195", operations=RGB_SCENE_OPERATIONS),
    palette=PaletteSpec(families=WHOLE_BASIC_FAMILIES, basic_speed_min=0),
    controls=frozenset({Control.POWER_ON_BEHAVIOUR}),
    write_only_registers=frozenset({Register.POWER_ON_BEHAVIOUR}),
    pacing=Pacing(byte_index_upload_interval=0.25),
    rules=(
        Rule(
            "whole-light brightness register or percentage",
            cases=(
                Case(
                    (_PERCENT,),
                    Outcome(
                        commands_brightness=brightness_percent,
                        commands_brightness_reply=brightness_percent,
                        commands_writers_brightness=_WRITERS.brightness,
                    ),
                ),
            ),
            otherwise=Outcome(
                commands_brightness=_BRIGHTNESS_REGISTER.to_wire,
                commands_brightness_reply=_BRIGHTNESS_REGISTER.from_wire,
                commands_writers_brightness=EARLY_COMMANDS.brightness,
            ),
        ),
        Rule(
            "built-in scenes or downloadable scene operations",
            cases=(
                Case(
                    (When("1.03.00"), When(protocol_ids=frozenset({ProtocolId(1, 2), ProtocolId(2, 1)}))),
                    Outcome(scenes_uploads=True, scenes_selector_codes=frozenset()),
                ),
            ),
            otherwise=Outcome(scenes_uploads=False, scenes_selector_codes=_BUILT_IN_SCENES),
        ),
        Rule(
            "DIY upload framing by controller",
            cases=(
                Case(
                    (_PERCENT,),
                    Outcome(effects_palette=EDITOR_ROUTE, effects_palette_combined=EDITOR_ROUTE),
                ),
            ),
            otherwise=Outcome(effects_palette=_NUMBERED_EARLY_EDITOR, effects_palette_combined=_NUMBERED_EARLY_EDITOR),
        ),
        Rule(
            "onboard music selector by controller",
            cases=(Case((_PERCENT,), Outcome(commands_writers_music_selector=_WRITERS.music_selector)),),
            otherwise=Outcome(commands_writers_music_selector=WHOLE_MUSIC),
        ),
        Rule(
            "onboard palette music menu",
            cases=(
                Case(
                    (
                        When("2.04.00", "2.01.00", hardware_below="2.02.00", protocol_ids=_PERCENT_CONTROLLER),
                        When("2.04.00", "3.00.00", hardware_below="3.04.00", protocol_ids=_PERCENT_CONTROLLER),
                        When("2.04.00", "3.05.00", hardware_below="4.00.00", protocol_ids=_PERCENT_CONTROLLER),
                    ),
                    Outcome(music_modes=RGB_MUSIC_WITH_PALETTE.modes),
                ),
                Case((_PERCENT,), Outcome(music_modes=RGB_MUSIC.modes)),
                Case(
                    (When("1.07.00", "1.00.00", hardware_below="2.00.00"),),
                    Outcome(music_modes=RGB_MUSIC_WITH_PALETTE.modes),
                ),
            ),
            otherwise=Outcome(music_modes=RGB_MUSIC.modes),
        ),
    ),
    experimental=True,
    confirmation_issue=855,
)
