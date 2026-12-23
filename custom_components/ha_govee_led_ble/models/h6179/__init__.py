"""H6179 RGB TV Backlight."""

from .. import status
from ..vocab import (
    COMPANION_WHOLE_COLOUR,
    EARLY_COMMANDS,
    EARLY_EDITOR_ROUTE,
    EDITOR_ROUTE,
    FLAGGED_COLOUR_QUERY,
    RGB_MUSIC,
    RGB_MUSIC_WITH_PALETTE,
    VERSION_READS,
    WHOLE_BASIC_FAMILIES,
    WHOLE_MUSIC,
    BrightnessRegister,
    Capability,
    Case,
    Clock,
    Geometry,
    KelvinRange,
    Model,
    Music,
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

_ORIGINAL_BUILT_IN_SCENES = frozenset({4, 5, 7, 8, 9, 10, 16})
_ADVERTISED_PLAIN_SCENES = frozenset({0, 1}) | _ORIGINAL_BUILT_IN_SCENES
_ORIGINAL_IDS = frozenset({ProtocolId(1, 1)})
_LATER_IDS = frozenset({ProtocolId(10, 1), ProtocolId(10, 2)})
_ADVERTISED_CONTROLLER = When(protocol_ids=_LATER_IDS)
_COMMANDS = StandardCommands(kelvin=KelvinRange(2000, 9000), writers=Writers(static_colour=COMPANION_WHOLE_COLOUR))
_BRIGHTNESS_REGISTER = BrightnessRegister(20, 254)

MODEL = Model(
    sku="H6179",
    protocol_ids=_ORIGINAL_IDS | _LATER_IDS,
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
    commands=_COMMANDS,
    status=StandardStatus(
        connect=(*VERSION_READS, *status.connection_reads),
        polled=(
            PolledRead(Read.POWER, Clock.EVERY_POLL),
            PolledRead(Read.BRIGHTNESS, Clock.STATE),
            PolledRead(Read.COLOUR_MODE, Clock.STATE),
        ),
        mode_colour=True,
        mode_colour_layout=WholeColourLayout.SIGNED_KELVIN,
        queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY),
    ),
    music=Music(),
    scenes=Scenes("h6179"),
    palette=PaletteSpec(families=WHOLE_BASIC_FAMILIES, basic_speed_min=0, combined_speed_min=0),
    rules=(
        Rule(
            "inline music observation",
            cases=(Case((_ADVERTISED_CONTROLLER,), Outcome(status_inline_music=status.InlineMusic.STANDARD)),),
            otherwise=Outcome(status_inline_music=status.InlineMusic.STYLED),
        ),
        Rule(
            "advertised and original controller command profiles",
            cases=(
                Case(
                    (_ADVERTISED_CONTROLLER,),
                    Outcome(
                        commands_brightness=_COMMANDS.brightness,
                        status_brightness_reply=StandardStatus.brightness_reply,
                        commands_writers_brightness=Writers().brightness,
                        commands_writers_music_selector=Writers().music_selector,
                        effects_palette=EDITOR_ROUTE,
                        effects_palette_combined=EDITOR_ROUTE,
                        scenes_selector_codes=_ADVERTISED_PLAIN_SCENES,
                        controls_current_limit=False,
                    ),
                ),
            ),
            otherwise=Outcome(
                commands_brightness=_BRIGHTNESS_REGISTER.to_wire,
                status_brightness_reply=_BRIGHTNESS_REGISTER.from_wire,
                commands_writers_brightness=EARLY_COMMANDS.brightness,
                commands_writers_music_selector=WHOLE_MUSIC,
                effects_palette=EARLY_EDITOR_ROUTE,
                effects_palette_combined=EARLY_EDITOR_ROUTE,
                scenes_selector_codes=_ORIGINAL_BUILT_IN_SCENES,
                controls_current_limit=True,
            ),
        ),
        Rule(
            "palette music on the advertised controller by firmware and board",
            cases=(
                Case(
                    (
                        When("2.04.00", "2.01.00", hardware_below="2.02.00", protocol_ids=_LATER_IDS),
                        When("2.04.00", "3.00.00", hardware_below="3.04.00", protocol_ids=_LATER_IDS),
                        When("2.04.00", "3.05.00", hardware_below="4.00.00", protocol_ids=_LATER_IDS),
                    ),
                    Outcome(music_modes=RGB_MUSIC_WITH_PALETTE.modes),
                ),
            ),
            otherwise=Outcome(music_modes=RGB_MUSIC.modes),
        ),
        Rule(
            "scene uploads on the advertised controller by firmware",
            cases=(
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
    ),
    protocol_routes=(
        (("ihoment_", "Govee_", "Minger_", "GV"), _ORIGINAL_IDS),
        (("GBK_",), _LATER_IDS),
    ),
    require_named_protocol_id=True,
    require_listed_protocol_id=True,
)
