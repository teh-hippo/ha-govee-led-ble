"""H6182 TV Backlight."""

from .. import status
from ..vocab import (
    COMPANION_WHOLE_COLOUR,
    EARLY_COMMANDS,
    EARLY_EDITOR_ROUTE,
    EDITOR_ROUTE,
    FLAGGED_COLOUR_QUERY,
    FLAGGED_WHOLE_COLOUR,
    RGB_MUSIC,
    RGB_MUSIC_WITH_PALETTE,
    SINGLE_WHOLE_MUSIC,
    STANDARD_CONFIRM,
    VERSION_READS,
    WHOLE_BASIC_FAMILIES,
    BrightnessRegister,
    Capability,
    Case,
    Clock,
    Geometry,
    KelvinRange,
    Model,
    Music,
    MusicCode,
    MusicMode,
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
)

_STANDARD = frozenset({ProtocolId(2, 1)})
_STANDARD_CONTROLLER = When(protocol_ids=_STANDARD)
_TELINK = When(hardware_at_least="1.00.00", hardware_below="2.00.00")
_COMMANDS = StandardCommands(kelvin=KelvinRange(2000, 9000))
_BRIGHTNESS_REGISTER = BrightnessRegister(20, 254)
_BUILT_IN_SCENES = frozenset({0, 1, 4, 5, 7, 8, 9, 10, 16})

MODEL = Model(
    sku="H6182",
    protocol_ids=_STANDARD,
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
        companion_kelvin=KelvinRange(2000, 9000),
        queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY),
    ),
    scenes=Scenes("h6182"),
    palette=PaletteSpec(families=WHOLE_BASIC_FAMILIES, basic_speed_min=0, combined_speed_min=0),
    rules=(
        Rule(
            "inline music observation",
            cases=(Case((_STANDARD_CONTROLLER,), Outcome(status_inline_music=status.InlineMusic.STANDARD)),),
            otherwise=Outcome(status_inline_music=status.InlineMusic.SINGLE),
        ),
        Rule(
            "original and advertised palette controllers",
            cases=(
                Case(
                    (_STANDARD_CONTROLLER,),
                    Outcome(effects_palette=EDITOR_ROUTE, effects_palette_combined=EDITOR_ROUTE),
                ),
            ),
            otherwise=Outcome(effects_palette=EARLY_EDITOR_ROUTE, effects_palette_combined=EARLY_EDITOR_ROUTE),
        ),
        Rule(
            "original controller uses flagged colour; the advertised controller uses signed Kelvin replies",
            cases=(
                Case(
                    (_STANDARD_CONTROLLER,),
                    Outcome(
                        commands_writers_static_colour=COMPANION_WHOLE_COLOUR,
                        status_mode_colour_layout=WholeColourLayout.SIGNED_KELVIN,
                    ),
                ),
            ),
            otherwise=Outcome(
                commands_writers_static_colour=FLAGGED_WHOLE_COLOUR,
                status_mode_colour_layout=WholeColourLayout.FLAGGED,
            ),
        ),
        Rule(
            "brightness scale: percentage on the 2/1 controller, a register on original Telink boards",
            cases=(
                Case(
                    (_STANDARD_CONTROLLER,),
                    Outcome(
                        commands_brightness=_COMMANDS.brightness,
                        status_brightness_reply=StandardStatus.brightness_reply,
                        commands_writers_brightness=_COMMANDS.writers.brightness,
                    ),
                ),
                Case(
                    (_TELINK,),
                    Outcome(
                        commands_brightness=_BRIGHTNESS_REGISTER.to_wire,
                        status_brightness_reply=_BRIGHTNESS_REGISTER.from_wire,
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
            "built-in scenes: Telink boards keep their own list",
            cases=(Case((_TELINK,), Outcome(scenes_selector_codes=_BUILT_IN_SCENES - {0, 1})),),
            otherwise=Outcome(scenes_selector_codes=_BUILT_IN_SCENES),
        ),
        Rule(
            "catalogue scene uploads on the 2/1 controller from firmware 1.03.00, never on Telink boards",
            cases=(
                Case((_TELINK,), Outcome(scenes_uploads=False)),
                Case((When("1.03.00", protocol_ids=_STANDARD),), Outcome(scenes_uploads=True)),
            ),
            otherwise=Outcome(scenes_uploads=False),
        ),
        Rule(
            "music: one unnamed mode on the original controller; Dynamic and Soft on the 2/1 controller, with the "
            "palette modes on firmware 2.04.00 and later boards",
            cases=(
                Case(
                    (
                        When("2.04.00", "2.01.00", hardware_below="2.02.00", protocol_ids=_STANDARD),
                        When("2.04.00", "3.00.00", hardware_below="3.04.00", protocol_ids=_STANDARD),
                        When("2.04.00", "3.05.00", hardware_below="4.00.00", protocol_ids=_STANDARD),
                    ),
                    Outcome(
                        commands_writers_music_selector=_COMMANDS.writers.music_selector,
                        music=RGB_MUSIC_WITH_PALETTE,
                    ),
                ),
                Case(
                    (_STANDARD_CONTROLLER,),
                    Outcome(
                        commands_writers_music_selector=_COMMANDS.writers.music_selector,
                        music=RGB_MUSIC,
                    ),
                ),
            ),
            otherwise=Outcome(
                commands_writers_music_selector=SINGLE_WHOLE_MUSIC,
                music=Music(modes=(MusicMode("dynamic", MusicCode.dynamic),)),
            ),
        ),
    ),
    confirm={**STANDARD_CONFIRM, Capability.RGB: Read.COLOUR_MODE, Capability.COLOUR_TEMP: Read.COLOUR_MODE},
    protocol_id_names=("GBK_",),
    require_named_protocol_id=True,
    require_listed_protocol_id=True,
    original_controller_names=("ihoment_H6182_", "Govee_H6182_", "Minger_H6182_", "GVH6182_", "GV6182_", "GV6182"),
)
