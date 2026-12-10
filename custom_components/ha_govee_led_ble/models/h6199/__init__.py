"""H6199 DreamView T1: a light strip behind a screen, with a camera that follows the picture."""

from ..vocab import (
    DIY_ROUTE,
    EARLY_COMMANDS,
    LAYERED_ROUTE,
    SEGMENT_READS,
    STANDARD_MUSIC_MODES,
    STANDARD_PALETTE,
    STATE_READS,
    VERSION_READS,
    WIFI_VERSION_READS,
    BlankScreenPolicy,
    BrightnessRegister,
    Capability,
    Case,
    EffectRoute,
    KelvinRange,
    Model,
    Music,
    MusicMode,
    Rule,
    Scenes,
    SceneType,
    StandardCommands,
    StandardStatus,
    Start,
    Transfer,
    Video,
    VideoMode,
    VideoSettings,
    When,
    Writers,
    replace,
)

_EARLY = frozenset({(1, 1)})
_STANDARD = frozenset({(2, 1)})
_NEWER = frozenset({(3, 1), (4, 1)})
_PROTOCOL_IDS = _EARLY | _STANDARD | _NEWER
_KNOWN_LANGUAGE = When(protocol_ids=_PROTOCOL_IDS)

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

_COMMANDS = StandardCommands(segments=15, kelvin=KelvinRange(2000, 9000))
_REGISTER = BrightnessRegister(20, 254)
_COMMANDS_EARLY = replace(
    _COMMANDS,
    brightness=_REGISTER.to_wire,
    brightness_reply=_REGISTER.from_wire,
    writers=Writers(
        brightness=EARLY_COMMANDS.brightness,
        static_colour=EARLY_COMMANDS.static_colour,
        music_selector=EARLY_COMMANDS.music_selector,
    ),
)

_MUSIC_EARLY = Music(
    modes=(
        MusicMode("energetic", 0x00, colour_modes=(), default_colour_mode=None),
        MusicMode("rhythm", 0x05, supports_calm=True),
        MusicMode("spectrum", 0x03),
        MusicMode("rolling", 0x02),
    ),
)

_PALETTE_ROUTE = replace(DIY_ROUTE, destination_range=(1, 240))
_PALETTE_ROUTE_EARLY = EffectRoute(Transfer.A1, Start.DIY, destination_range=(1, 240))

MODEL = Model(
    sku="H6199",
    protocol_ids=_PROTOCOL_IDS,
    capabilities=_CAPABILITIES,
    commands=_COMMANDS,
    status=StandardStatus(
        segment_group_size=4,
        connect=(*VERSION_READS, *WIFI_VERSION_READS, *STATE_READS, *SEGMENT_READS),
    ),
    scenes=Scenes("h6199"),
    palette=STANDARD_PALETTE,
    upload_acks=frozenset(),  # starts an upload whatever its acknowledgement says, as the integration always has
    video=Video(
        modes=(VideoMode("movie", 0), VideoMode("game", 1)),
        authoring_defaults=VideoSettings(whole_screen=True),
        white_balance=(
            (7, 10),
            (8, 8),
            (9, 5),
            (10, 8),
            (10, 6),
            (11, 6),
            (12, 7),
            (12, 6),
            (13, 5),
            (13, 3),
            (14, 5),
            (14, 3),
            (15, 4),
            (15, 3),
            (16, 5),
            (16, 4),
            (16, 3),
            (18, 6),
            (18, 4),
            (21, 5),
        ),
        edges=("left", "top", "right", "bottom"),
        blank_screen=BlankScreenPolicy(2, 10, 120),
    ),
    dreamview_members=5,
    rules=(
        Rule(
            "command language by protocol ID; without a protocol ID only power is shared",
            cases=(
                Case(
                    (When(protocol_ids=_STANDARD | _NEWER),),
                    {
                        "capabilities": _CAPABILITIES,
                        "commands": _COMMANDS,
                        "status.segment_query": "segments",
                        "status.colour_mode_selector": 0,
                        "music": Music(modes=STANDARD_MUSIC_MODES, sensitivity_max=100),
                        "scenes.type_selectors": {},
                        "effects.palette": _PALETTE_ROUTE,
                        "effects.palette_combined": _PALETTE_ROUTE,
                    },
                ),
                Case(
                    (When(protocol_ids=_EARLY),),
                    {
                        "capabilities": _CAPABILITIES - {Capability.SEGMENT_BRIGHTNESS},
                        "commands": _COMMANDS_EARLY,
                        "status.segment_query": "colour_segments",
                        "status.colour_mode_selector": 1,
                        "music": _MUSIC_EARLY,
                        "scenes.type_selectors": {SceneType.PALETTE: 199, SceneType.LAYERED: 401},
                        "effects.palette": _PALETTE_ROUTE_EARLY,
                        "effects.palette_combined": _PALETTE_ROUTE_EARLY,
                    },
                ),
            ),
            otherwise={
                "capabilities": frozenset({Capability.POWER}),
                "commands": _COMMANDS_EARLY,
                "status.segment_query": "colour_segments",
                "status.colour_mode_selector": 1,
                "music": _MUSIC_EARLY,
                "scenes.type_selectors": {},
                "effects.palette": None,
                "effects.palette_combined": None,
            },
        ),
        Rule(
            "scene uploads and video sound effects",
            cases=(
                Case(
                    (
                        When("1.06.01", "1.00.00", hardware_below="2.00.00", protocol_ids=_EARLY | _STANDARD),
                        When("1.07.02", "3.00.00", hardware_below="3.04.00", protocol_ids=_EARLY | _STANDARD),
                        When("1.07.02", "3.05.00", hardware_below="4.00.00", protocol_ids=_EARLY | _STANDARD),
                        When(protocol_ids=_NEWER),
                    ),
                    {
                        "scenes.scene_formats": frozenset({0, 1}),
                        "scenes.selector_codes": frozenset(),
                        "scenes.uploads": True,
                        "video_sound_effects": True,
                        "effects.layered": LAYERED_ROUTE,
                    },
                ),
            ),
            otherwise={
                "scenes.scene_formats": frozenset({0}),
                "scenes.selector_codes": frozenset({0, 1, 4, 5, 7, 8, 9, 10, 15, 16, 21, 22}),
                "scenes.uploads": False,
                "video_sound_effects": False,
                "effects.layered": None,
            },
        ),
        Rule(
            "relative brightness and blank screen",
            cases=(
                Case(
                    (
                        When(
                            "1.10.02",
                            hardware_one_of=frozenset({"3.02.01", "3.02.10"}),
                            wifi_firmware_at_least="1.00.30",
                            wifi_hardware_one_of=frozenset({"1.03.00"}),
                        ),
                    ),
                    {"video_registers.relative_brightness": True, "video_registers.blank_screen": True},
                ),
            ),
            otherwise={"video_registers.relative_brightness": False, "video_registers.blank_screen": False},
        ),
        Rule(
            "white balance",
            cases=(
                Case(
                    (When("1.08.11", "3.02.01", wifi_firmware_at_least="1.00.23", wifi_hardware_at_least="1.03.00"),),
                    {"video_registers.white_balance": True},
                ),
            ),
            otherwise={"video_registers.white_balance": False},
        ),
        Rule(
            "camera controls",
            cases=(Case((_KNOWN_LANGUAGE,), {"camera_controls": True}),),
            otherwise={"camera_controls": False},
        ),
        Rule(
            "DreamView",
            cases=(Case((_KNOWN_LANGUAGE,), {"dreamview": True}),),
            otherwise={"dreamview": False},
        ),
        Rule(
            "DreamView group brightness",
            cases=(Case((When("1.09.00", "3.02.01"),), {"dreamview_same_brightness": True}),),
            otherwise={"dreamview_same_brightness": False},
        ),
    ),
    default_effect_families=frozenset({"video"}),
)
