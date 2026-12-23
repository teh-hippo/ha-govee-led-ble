"""Govee Smart Multicolour Strip Light with two 10 m RGB strips."""

from .. import status, whole_light
from ..vocab import (
    COMPANION_WHOLE_COLOUR,
    EARLY_COMMANDS,
    EARLY_EDITOR_ROUTE,
    EDITOR_ROUTE,
    FLAGGED_COLOUR_QUERY,
    RGB_MUSIC,
    RGB_MUSIC_WITH_PALETTE,
    RGB_SCENE_OPERATIONS,
    VERSION_READS,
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
    IdentityPolicy,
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

_LATER_IDS = frozenset({ProtocolId(2, 1)})
_IDS = frozenset({ProtocolId(1, 1), ProtocolId(1, 2)}) | _LATER_IDS
_BRIGHTNESS_REGISTER = BrightnessRegister(6, 254)
_LATER = When(protocol_ids=_LATER_IDS)
_ADVERTISED_LATER = replace(_LATER, advertised_only=True)
_EARLY_PALETTE = When("1.07.00", "1.00.00", hardware_below="2.00.00")
_BUILT_IN_SCENES = frozenset({4, 5, 7, 8, 9, 10, 16})
_NUMBERED_EARLY_EDITOR = replace(EARLY_EDITOR_ROUTE, upload_destination=True)

MODEL = Model(
    sku="H6195",
    identity=IdentityPolicy(
        protocol_ids=_IDS,
        require_listed_protocol_id=True,
        prefer_advertised_protocol_id=True,
        reads=(*VERSION_READS, ConnectRead(Read.PROTOCOL_ID)),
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
    geometry=Geometry(sections=1),
    commands=StandardCommands(kelvin=KelvinRange(2000, 9000)),
    status=StandardStatus(
        connect=status.connection_reads,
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
    scenes=Scenes("h6195", operations=RGB_SCENE_OPERATIONS),
    palette=PaletteSpec(families=WHOLE_BASIC_FAMILIES, basic_speed_min=0),
    controls=frozenset({Control.POWER_ON_BEHAVIOUR}),
    write_only_registers=frozenset({Register.POWER_ON_BEHAVIOUR}),
    pacing=Pacing(byte_index_upload_interval=0.25),
    rules=(
        Rule(
            "built-in scenes or downloadable scene operations",
            cases=(
                Case(
                    (When("1.03.00"), When(protocol_ids=frozenset({ProtocolId(1, 2)}))),
                    Outcome(scenes_uploads=True, scenes_selector_codes=frozenset()),
                ),
            ),
            otherwise=Outcome(scenes_uploads=False, scenes_selector_codes=_BUILT_IN_SCENES),
        ),
        Rule(
            "DIY upload framing by controller",
            cases=(
                Case(
                    (_LATER,),
                    Outcome(effects_palette=EDITOR_ROUTE, effects_palette_combined=EDITOR_ROUTE),
                ),
            ),
            otherwise=Outcome(effects_palette=_NUMBERED_EARLY_EDITOR, effects_palette_combined=_NUMBERED_EARLY_EDITOR),
        ),
        Rule(
            "the advertised colour picker sends its tint in both RGB fields",
            cases=(
                Case(
                    (When(protocol_ids=_IDS, advertised_only=True),),
                    Outcome(commands_writers_static_colour=COMPANION_WHOLE_COLOUR),
                ),
            ),
            otherwise=Outcome(commands_writers_static_colour=WHOLE_COLOUR),
        ),
        Rule(
            "advertised controller brightness and music commands",
            cases=(
                Case(
                    (_ADVERTISED_LATER,),
                    Outcome(
                        commands_brightness=brightness_percent,
                        status_brightness_reply=brightness_percent,
                        commands_writers_brightness=Writers().brightness,
                        commands_writers_music_selector=Writers().music_selector,
                    ),
                ),
            ),
            otherwise=Outcome(
                commands_brightness=_BRIGHTNESS_REGISTER.to_wire,
                status_brightness_reply=_BRIGHTNESS_REGISTER.from_wire,
                commands_writers_brightness=EARLY_COMMANDS.brightness,
                commands_writers_music_selector=WHOLE_MUSIC,
            ),
        ),
        Rule(
            "onboard palette music menu by controller and versions",
            cases=(
                Case(
                    whole_light.palette_versions(_ADVERTISED_LATER), Outcome(music_modes=RGB_MUSIC_WITH_PALETTE.modes)
                ),
                Case((_ADVERTISED_LATER,), Outcome(music_modes=RGB_MUSIC.modes)),
                Case((_EARLY_PALETTE,), Outcome(music_modes=RGB_MUSIC_WITH_PALETTE.modes)),
            ),
            otherwise=Outcome(music_modes=RGB_MUSIC.modes),
        ),
        Rule(
            "inline music observation",
            cases=(
                *whole_light.advertised_music_replies(_ADVERTISED_LATER),
                Case((_EARLY_PALETTE,), Outcome(status_inline_music=status.InlineMusic.STYLED_SENSITIVITY)),
            ),
            otherwise=Outcome(status_inline_music=status.InlineMusic.STYLED),
        ),
        whole_light.music_confirmation(_ADVERTISED_LATER, whole_light.COLOUR_CONFIRM),
    ),
)
