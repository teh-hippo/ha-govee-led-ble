"""H6181 TV Backlight."""

from .. import status, whole_light
from ..vocab import (
    COMPANION_WHOLE_COLOUR,
    EARLY_COMMANDS,
    EARLY_EDITOR_ROUTE,
    EDITOR_ROUTE,
    FLAGGED_COLOUR_QUERY,
    FLAGGED_WHOLE_COLOUR,
    RGB_MUSIC,
    RGB_MUSIC_WITH_PALETTE,
    WHOLE_BASIC_FAMILIES,
    BrightnessRegister,
    Capability,
    Case,
    Clock,
    Geometry,
    IdentityPolicy,
    KelvinRange,
    Model,
    Outcome,
    PaletteSpec,
    PolledRead,
    ProtocolId,
    Queries,
    Read,
    Rule,
    Scenes,
    StandardCommands,
    StandardStatus,
    When,
    WholeColourLayout,
    Writers,
)

_PROTOCOL_IDS = frozenset({ProtocolId(10, 1), ProtocolId(10, 2)})
_ADVERTISED_CONTROLLER = When(protocol_ids=_PROTOCOL_IDS)
_TELINK_HARDWARE = When(hardware_at_least="1.00.00", hardware_below="2.00.00")
_COMMANDS = StandardCommands(kelvin=KelvinRange(2000, 9000))
_BRIGHTNESS_REGISTER = BrightnessRegister(20, 254)

MODEL = Model(
    sku="H6181",
    identity=IdentityPolicy(
        protocol_ids=_PROTOCOL_IDS,
        protocol_id_names=("GBK_",),
        require_named_protocol_id=True,
        require_listed_protocol_id=True,
    ),
    capabilities=frozenset({Capability.POWER, Capability.BRIGHTNESS, Capability.RGB, Capability.COLOUR_TEMP}),
    geometry=Geometry(sections=1),
    commands=_COMMANDS,
    status=StandardStatus(
        connect=status.connection_reads,
        polled=(
            PolledRead(Read.POWER, Clock.EVERY_POLL),
            PolledRead(Read.BRIGHTNESS, Clock.STATE),
            PolledRead(Read.COLOUR_MODE, Clock.STATE),
        ),
        mode_colour=True,
        companion_kelvin=KelvinRange(2000, 9000),
        queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY),
    ),
    scenes=Scenes("h6181"),
    palette=PaletteSpec(families=WHOLE_BASIC_FAMILIES, basic_speed_min=0, combined_speed_min=0),
    rules=(
        Rule(
            "original and advertised palette controllers",
            cases=(
                Case(
                    (_ADVERTISED_CONTROLLER,),
                    Outcome(effects_palette=EDITOR_ROUTE, effects_palette_combined=EDITOR_ROUTE),
                ),
            ),
            otherwise=Outcome(effects_palette=EARLY_EDITOR_ROUTE, effects_palette_combined=EARLY_EDITOR_ROUTE),
        ),
        Rule(
            "brightness is percentage on the advertised controller and a register on the original",
            cases=(
                Case(
                    (_ADVERTISED_CONTROLLER,),
                    Outcome(
                        commands_brightness=_COMMANDS.brightness,
                        status_brightness_reply=StandardStatus.brightness_reply,
                        commands_writers_brightness=Writers().brightness,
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
            "original controller uses flagged colour; the advertised controller writes Kelvin",
            cases=(Case((_ADVERTISED_CONTROLLER,), Outcome(commands_writers_static_colour=COMPANION_WHOLE_COLOUR)),),
            otherwise=Outcome(commands_writers_static_colour=FLAGGED_WHOLE_COLOUR),
        ),
        Rule(
            "whole-light colour reply by product type",
            cases=(
                Case((_ADVERTISED_CONTROLLER,), Outcome(status_mode_colour_layout=WholeColourLayout.SIGNED_KELVIN)),
            ),
            otherwise=Outcome(status_mode_colour_layout=WholeColourLayout.FLAGGED),
        ),
        Rule(
            "only advertised controllers report onboard music settings",
            cases=whole_light.advertised_music_replies(_ADVERTISED_CONTROLLER),
            otherwise=Outcome(status_inline_music=None),
        ),
        whole_light.music_confirmation(_ADVERTISED_CONTROLLER, whole_light.COLOUR_CONFIRM),
        Rule(
            "plain catalogue scenes or the Telink built-in list",
            cases=(
                Case(
                    (_TELINK_HARDWARE,),
                    Outcome(scenes_selector_codes=frozenset({0, 1, 4, 5, 7, 8, 9}), capabilities_scene=True),
                ),
                Case(
                    (_ADVERTISED_CONTROLLER,),
                    Outcome(scenes_selector_codes=frozenset({0, 1, 4, 5, 7, 8, 9, 10, 16}), capabilities_scene=True),
                ),
            ),
            otherwise=Outcome(scenes_selector_codes=frozenset(), capabilities_scene=False),
        ),
        Rule(
            "the Telink built-in list takes precedence over firmware-gated palette catalogue scenes",
            cases=(
                Case((_TELINK_HARDWARE,), Outcome(scenes_uploads=False)),
                Case(
                    (
                        When("1.03.00", protocol_ids=frozenset({ProtocolId(10, 1)})),
                        When(protocol_ids=frozenset({ProtocolId(10, 2)})),
                    ),
                    Outcome(scenes_uploads=True),
                ),
            ),
            otherwise=Outcome(scenes_uploads=False),
        ),
        Rule(
            "remapped advertised controllers offer Dynamic and Soft; firmware and board qualify palette music",
            cases=(
                Case(
                    whole_light.palette_versions(_ADVERTISED_CONTROLLER),
                    Outcome(capabilities_music=True, music=RGB_MUSIC_WITH_PALETTE),
                ),
                Case((_ADVERTISED_CONTROLLER,), Outcome(capabilities_music=True, music=RGB_MUSIC)),
            ),
            otherwise=Outcome(capabilities_music=False, music=None),
        ),
    ),
)
