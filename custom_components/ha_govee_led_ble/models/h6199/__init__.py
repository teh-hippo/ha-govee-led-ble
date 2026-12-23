"""H6199 DreamView T1."""

from .. import scenes
from ..vocab import (
    CAMERA_CONTROLS,
    COLOUR_SEGMENTS,
    EARLY_COMMANDS,
    EARLY_EDITOR_ROUTE,
    EDITOR_ROUTE,
    FLAGGED_COLOUR_QUERY,
    GAME,
    MOVIE,
    RGBIC_LOCAL_SCENES,
    STANDARD_MUSIC_MODES,
    STANDARD_PALETTE,
    VERSION_READS,
    WIFI_VERSION_READS,
    WORKSHOP_ROUTE,
    BlankScreenPolicy,
    BrightnessRegister,
    Capability,
    Case,
    ConnectRead,
    DreamView,
    EarlyMusicCode,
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
    Rule,
    Scenes,
    SectionColour,
    StandardCommands,
    StandardStatus,
    Video,
    VideoSettings,
    When,
    WhiteBalanceGains,
    Writers,
    replace,
)
from .music import early_selector
from .video import VIDEO

_EARLY = frozenset({ProtocolId(1, 1)})
_STANDARD = frozenset({ProtocolId(2, 1)})
_SCENE_UPLOAD_IDS = frozenset({ProtocolId(3, 1), ProtocolId(4, 1)})
_PROTOCOL_IDS = _EARLY | _STANDARD | _SCENE_UPLOAD_IDS
_KNOWN_LANGUAGE = When(protocol_ids=_PROTOCOL_IDS)
_ZONES = When(
    "1.10.02",
    hardware_one_of=frozenset({"3.02.01", "3.02.10"}),
    wifi_firmware_at_least="1.00.30",
    wifi_hardware_one_of=frozenset({"1.03.00"}),
)

_CAPABILITIES = frozenset(
    {
        Capability.POWER,
        Capability.BRIGHTNESS,
        Capability.RGB,
        Capability.COLOUR_TEMP,
        Capability.SEGMENT_RGB,
        Capability.SEGMENT_BRIGHTNESS,
        Capability.SCENE,
        Capability.MUSIC,
        Capability.VIDEO,
    }
)

_COMMANDS = StandardCommands(kelvin=KelvinRange(2000, 9000))
_BRIGHTNESS_REGISTER = BrightnessRegister(20, 254)
_COMMANDS_EARLY = replace(
    _COMMANDS,
    brightness=_BRIGHTNESS_REGISTER.to_wire,
    writers=Writers(
        brightness=EARLY_COMMANDS.brightness,
        static_colour=EARLY_COMMANDS.static_colour,
        music_selector=early_selector,
    ),
)

_MUSIC_EARLY = Music(
    modes=(
        MusicMode("energetic", EarlyMusicCode.energetic, colour_modes=(), default_colour_mode=None),
        MusicMode("rhythm", EarlyMusicCode.rhythm, supports_calm=True),
        MusicMode("spectrum", EarlyMusicCode.spectrum),
        MusicMode("rolling", EarlyMusicCode.rolling),
    ),
)

_QUERIES_EARLY = Queries(colour_mode=FLAGGED_COLOUR_QUERY, segments=COLOUR_SEGMENTS)

MODEL = Model(
    sku="H6199",
    identity=IdentityPolicy(
        protocol_ids=_PROTOCOL_IDS,
        reads=(*VERSION_READS, *WIFI_VERSION_READS),
    ),
    capabilities=_CAPABILITIES,
    geometry=Geometry(sections=15),
    commands=_COMMANDS,
    status=StandardStatus(
        segment_group_size=4,
        section_colour=SectionColour.TINT,
        # Only power is required: some lamps leave the other state reads unanswered.
        connect=(
            ConnectRead(Read.POWER),
            ConnectRead(Read.BRIGHTNESS, optional=True),
            ConnectRead(Read.COLOUR_MODE, optional=True),
            ConnectRead(Read.SEGMENTS, optional=True),
        ),
        requires_blending=False,
    ),
    scenes=Scenes("h6199"),
    palette=STANDARD_PALETTE,
    video=Video(
        modes=(MOVIE, GAME),
        contract=VIDEO,
        authoring_defaults=VideoSettings(whole_screen=True),
        white_balance=(
            WhiteBalanceGains(7, 10),
            WhiteBalanceGains(8, 8),
            WhiteBalanceGains(9, 5),
            WhiteBalanceGains(10, 8),
            WhiteBalanceGains(10, 6),
            WhiteBalanceGains(11, 6),
            WhiteBalanceGains(12, 7),
            WhiteBalanceGains(12, 6),
            WhiteBalanceGains(13, 5),
            WhiteBalanceGains(13, 3),
            WhiteBalanceGains(14, 5),
            WhiteBalanceGains(14, 3),
            WhiteBalanceGains(15, 4),
            WhiteBalanceGains(15, 3),
            WhiteBalanceGains(16, 5),
            WhiteBalanceGains(16, 4),
            WhiteBalanceGains(16, 3),
            WhiteBalanceGains(18, 6),
            WhiteBalanceGains(18, 4),
            WhiteBalanceGains(21, 5),
        ),
        brightness_zones=("left", "top", "right", "bottom"),
        blank_screen=BlankScreenPolicy(2, 10, 120),
    ),
    dreamview=DreamView(max_members=5),
    rules=(
        Rule(
            "command language by protocol ID; without a protocol ID only power is shared",
            cases=(
                Case(
                    (When(protocol_ids=_STANDARD | _SCENE_UPLOAD_IDS),),
                    Outcome(
                        capabilities=_CAPABILITIES,
                        commands=_COMMANDS,
                        video_white_balance_read_only=False,
                        status_brightness_reply=StandardStatus.brightness_reply,
                        status_queries=Queries(),
                        music=Music(modes=STANDARD_MUSIC_MODES),
                        effects_palette=EDITOR_ROUTE,
                        effects_palette_combined=EDITOR_ROUTE,
                    ),
                ),
                Case(
                    (When(protocol_ids=_EARLY),),
                    Outcome(
                        capabilities=_CAPABILITIES - {Capability.SEGMENT_BRIGHTNESS},
                        commands=_COMMANDS_EARLY,
                        video_white_balance_read_only=True,
                        status_brightness_reply=_BRIGHTNESS_REGISTER.from_wire,
                        status_queries=_QUERIES_EARLY,
                        music=_MUSIC_EARLY,
                        effects_palette=EARLY_EDITOR_ROUTE,
                        effects_palette_combined=EARLY_EDITOR_ROUTE,
                    ),
                ),
            ),
            otherwise=Outcome(
                capabilities=frozenset({Capability.POWER}),
                commands=_COMMANDS_EARLY,
                video_white_balance_read_only=False,
                status_brightness_reply=_BRIGHTNESS_REGISTER.from_wire,
                status_queries=_QUERIES_EARLY,
                music=_MUSIC_EARLY,
                effects_palette=None,
                effects_palette_combined=None,
            ),
        ),
        Rule(
            "scene uploads and video sound effects",
            cases=(
                Case(
                    (
                        When("1.06.01", "1.00.00", hardware_below="2.00.00", protocol_ids=_EARLY | _STANDARD),
                        When("1.07.02", "3.00.00", hardware_below="3.04.00", protocol_ids=_EARLY | _STANDARD),
                        When("1.07.02", "3.05.00", hardware_below="4.00.00", protocol_ids=_EARLY | _STANDARD),
                        When(protocol_ids=_SCENE_UPLOAD_IDS),
                    ),
                    Outcome(
                        scenes_operations=scenes.operations_with_all_layered_formats,
                        scenes_selector_codes=frozenset(),
                        scenes_uploads=True,
                        video_sound_effects=True,
                        effects_layered=WORKSHOP_ROUTE,
                    ),
                ),
            ),
            otherwise=Outcome(
                scenes_operations=None,
                scenes_selector_codes=RGBIC_LOCAL_SCENES,
                scenes_uploads=False,
                video_sound_effects=False,
                effects_layered=None,
            ),
        ),
        Rule(
            "relative brightness and blank screen",
            cases=(
                Case(
                    (_ZONES,),
                    Outcome(video_registers_relative_brightness=True, video_registers_blank_screen=True),
                ),
            ),
            otherwise=Outcome(video_registers_relative_brightness=False, video_registers_blank_screen=False),
        ),
        Rule(
            "whole-strip brightness in the original video selector",
            cases=(
                Case(
                    (
                        When(
                            "1.07.01",
                            "1.00.01",
                            protocol_ids=_EARLY,
                            wifi_firmware_at_least="1.00.28",
                            wifi_hardware_at_least="1.00.01",
                        ),
                    ),
                    Outcome(video_mode_brightness=True),
                ),
            ),
            otherwise=Outcome(video_mode_brightness=False),
        ),
        Rule(
            "whole-strip brightness register unless zones replace it",
            cases=(
                Case((_ZONES,), Outcome(video_registers_whole_relative_brightness=False)),
                Case(
                    (
                        When(
                            "1.09.11",
                            "3.02.01",
                            wifi_firmware_at_least="1.00.28",
                            wifi_hardware_at_least="1.00.01",
                            wifi_hardware_below="1.01.00",
                        ),
                        When("1.09.11", "3.02.01", wifi_firmware_at_least="1.00.29", wifi_hardware_at_least="1.03.00"),
                    ),
                    Outcome(video_registers_whole_relative_brightness=True),
                ),
            ),
            otherwise=Outcome(video_registers_whole_relative_brightness=False),
        ),
        Rule(
            "white balance",
            cases=(
                Case(
                    (When("1.08.11", "3.02.01", wifi_firmware_at_least="1.00.23", wifi_hardware_at_least="1.03.00"),),
                    Outcome(video_registers_white_balance=True),
                ),
            ),
            otherwise=Outcome(video_registers_white_balance=False),
        ),
        Rule(
            "camera controls",
            cases=(Case((_KNOWN_LANGUAGE,), Outcome(controls=CAMERA_CONTROLS)),),
            otherwise=Outcome(controls=frozenset()),
        ),
        Rule(
            "DreamView",
            cases=(Case((_KNOWN_LANGUAGE,), Outcome(dreamview_enabled=True)),),
            otherwise=Outcome(dreamview_enabled=False),
        ),
        Rule(
            "DreamView group brightness",
            cases=(Case((When("1.09.00", "3.02.01"),), Outcome(dreamview_same_brightness=True)),),
            otherwise=Outcome(dreamview_same_brightness=False),
        ),
    ),
    default_effect_families=frozenset({"video"}),
)
