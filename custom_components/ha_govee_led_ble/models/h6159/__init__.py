"""H6159 RGB strip light."""

from .. import status
from ..vocab import (
    COMPANION_WHOLE_COLOUR,
    EARLY_COMMANDS,
    FLAGGED_COLOUR_QUERY,
    FLAGGED_WHOLE_COLOUR,
    RGB_MUSIC,
    RGB_MUSIC_WITH_PALETTE,
    SINGLE_WHOLE_MUSIC,
    VERSION_READS,
    WHOLE_BASIC_FAMILIES,
    WHOLE_MUSIC,
    BrightnessRegister,
    Capability,
    Case,
    Clock,
    EffectRoute,
    Geometry,
    KelvinRange,
    Model,
    Music,
    MusicCode,
    MusicMode,
    Outcome,
    Pacing,
    PaletteSpec,
    PolledRead,
    ProtocolId,
    Queries,
    Read,
    Rule,
    Scenes,
    StandardCommands,
    StandardStatus,
    Start,
    Transfer,
    When,
    WholeColourLayout,
    Writers,
)

_PROTOCOL_IDS = frozenset({ProtocolId(2, 1)})
_BRIGHTNESS_REGISTER = BrightnessRegister(6, 254)
_STANDARD_COMMANDS = StandardCommands(kelvin=KelvinRange(2000, 9000))
_MUSIC_ONLY = (MusicMode("music", MusicCode.dynamic),)
_FOUR_MODE_VERSIONS = (
    When("2.04.00", "2.01.00", hardware_below="2.02.00", protocol_ids=_PROTOCOL_IDS),
    When("2.04.00", "3.00.00", hardware_below="3.04.00", protocol_ids=_PROTOCOL_IDS),
    When("2.04.00", "3.05.00", hardware_below="4.00.00", protocol_ids=_PROTOCOL_IDS),
)
_PALETTE_UPLOAD = EffectRoute(Transfer.BYTE_INDEX, Start.DIY, destination_range=(1, 240), default_code=1)
_EARLY_PALETTE_UPLOAD = EffectRoute(Transfer.EARLY, Start.DIY, destination_range=(1, 240), default_code=1)

_MATCH_PROTOCOL = When(protocol_ids=_PROTOCOL_IDS)

MODEL = Model(
    sku="H6159",
    protocol_ids=_PROTOCOL_IDS,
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
    commands=_STANDARD_COMMANDS,
    status=StandardStatus(
        connect=(*VERSION_READS, *status.connection_reads),
        retry_unknown_optional_firmware=True,
        polled=(
            PolledRead(Read.POWER, Clock.EVERY_POLL),
            PolledRead(Read.BRIGHTNESS, Clock.STATE),
            PolledRead(Read.COLOUR_MODE, Clock.STATE),
        ),
        mode_colour=True,
        inline_music_snapshot=True,
        queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY),
    ),
    music=Music(),
    scenes=Scenes("h6159", selector_codes=frozenset({0, 1, 4, 5, 7, 8, 9})),
    palette=PaletteSpec(
        families=WHOLE_BASIC_FAMILIES,
        basic_speed_min=0,
        combined_speed_min=0,
    ),
    pacing=Pacing(byte_index_upload_interval=0.3),
    rules=(
        Rule(
            "whole-light brightness range",
            cases=(
                Case(
                    (_MATCH_PROTOCOL,),
                    Outcome(
                        commands_brightness=_STANDARD_COMMANDS.brightness,
                        commands_brightness_reply=_STANDARD_COMMANDS.brightness_reply,
                        commands_writers_brightness=_STANDARD_COMMANDS.writers.brightness,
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
            "picker whole-colour writer",
            cases=(Case((_MATCH_PROTOCOL,), Outcome(commands_writers_static_colour=COMPANION_WHOLE_COLOUR)),),
            otherwise=Outcome(commands_writers_static_colour=FLAGGED_WHOLE_COLOUR),
        ),
        Rule(
            "picker whole-colour reply",
            cases=(Case((_MATCH_PROTOCOL,), Outcome(status_mode_colour_layout=WholeColourLayout.SIGNED_KELVIN)),),
            otherwise=Outcome(status_mode_colour_layout=WholeColourLayout.FLAGGED),
        ),
        Rule(
            "music mode menu",
            cases=(
                Case(_FOUR_MODE_VERSIONS, Outcome(music_modes=RGB_MUSIC_WITH_PALETTE.modes)),
                Case((_MATCH_PROTOCOL,), Outcome(music_modes=RGB_MUSIC.modes)),
                Case((When("1.07.00"),), Outcome(music_modes=RGB_MUSIC_WITH_PALETTE.modes)),
                Case((When("1.03.00"),), Outcome(music_modes=RGB_MUSIC.modes)),
            ),
            otherwise=Outcome(music_modes=_MUSIC_ONLY),
        ),
        Rule(
            "music mode command",
            cases=(
                Case((_MATCH_PROTOCOL,), Outcome(commands_writers_music_selector=Writers().music_selector)),
                Case((When("1.03.00"),), Outcome(commands_writers_music_selector=WHOLE_MUSIC)),
            ),
            otherwise=Outcome(commands_writers_music_selector=SINGLE_WHOLE_MUSIC),
        ),
        Rule(
            "scene options or built-in scenes",
            cases=(Case((_MATCH_PROTOCOL, When("1.03.00")), Outcome(scenes_uploads=True)),),
            otherwise=Outcome(scenes_uploads=False),
        ),
        Rule(
            "normal palette DIY transfer",
            cases=(
                Case((_MATCH_PROTOCOL,), Outcome(effects_palette=_PALETTE_UPLOAD)),
                Case(
                    (When(hardware_at_least="1.00.00", hardware_below="2.00.00"),),
                    Outcome(effects_palette=_EARLY_PALETTE_UPLOAD),
                ),
            ),
            otherwise=Outcome(effects_palette=_PALETTE_UPLOAD),
        ),
        Rule(
            "normal combined palette DIY route",
            cases=(
                Case((_MATCH_PROTOCOL,), Outcome(effects_palette_combined=_PALETTE_UPLOAD)),
                Case(
                    (When("1.02.03", "1.00.00", hardware_below="2.00.00"),),
                    Outcome(effects_palette_combined=_EARLY_PALETTE_UPLOAD),
                ),
                Case((When("1.02.03"),), Outcome(effects_palette_combined=_PALETTE_UPLOAD)),
            ),
            otherwise=Outcome(effects_palette_combined=None),
        ),
    ),
    protocol_id_names=("GBK_",),
    require_named_protocol_id=True,
    unlisted_protocol_id_is_original=True,
    original_controller_names=("ihoment_H6159_", "Govee_H6159_", "Minger_H6159_", "GVH6159_", "GV6159_", "GV6159"),
)
