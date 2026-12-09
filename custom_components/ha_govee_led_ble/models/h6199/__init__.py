"""H6199 DreamView T1: a light strip behind a screen, with a camera that follows the picture."""

from ..vocab import (
    DIY_ROUTE,
    EARLY_COMMANDS,
    LAYERED_ROUTE,
    SEGMENT_READS,
    STANDARD_PALETTE,
    STATE_READS,
    VERSION_READS,
    WIFI_VERSION_READS,
    BlankScreenPolicy,
    BrightnessRegister,
    Cap,
    Case,
    EffectRoute,
    KelvinTable,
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

_EARLY = frozenset({(1, 1)})  # the early command language
_STANDARD = frozenset({(2, 1)})  # the standard command language; 3/1 and 4/1 are newer and take scene uploads
_NEWER = frozenset({(3, 1), (4, 1)})
_PROTOCOL_IDS = _EARLY | _STANDARD | _NEWER
_SEGMENTS = 15
_KELVIN = KelvinTable(2000, 9000)

_CAPS = frozenset(
    {
        *(Cap.POWER, Cap.BRIGHTNESS, Cap.RGB, Cap.COLOUR_TEMP, Cap.SEGMENT_RGB, Cap.SEGMENT_BRIGHTNESS),
        *(Cap.SCENE, Cap.MUSIC, Cap.VIDEO),
    }
)

_COMMANDS = StandardCommands(segments=_SEGMENTS, kelvin=_KELVIN)

_STATUS = StandardStatus(
    segment_group_size=4,
    connect=(*VERSION_READS, *WIFI_VERSION_READS, *STATE_READS, *SEGMENT_READS),
)

_MUSIC = Music(
    modes=(
        MusicMode(
            "energetic",
            0x05,
            default_sensitivity=100,
            colour_modes=(),
            default_colour_mode=None,
        ),
        MusicMode("rhythm", 0x03, default_sensitivity=100, supports_calm=True),
        MusicMode("spectrum", 0x04, default_sensitivity=100),
        MusicMode("rolling", 0x06, default_sensitivity=100),
    ),
    sensitivity_max=100,
    sensitivity_default=100,
)

_SAME_TONE = 2
# (red, blue) gains for each white-balance position from 1.
_WHITE_BALANCE = (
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
)
# The policy observed on a lamp: a single tone for 120 s blanks the strip; low brightness would after 10 s.
_BLANK_SCREEN = BlankScreenPolicy(_SAME_TONE, 10, 120)
_VIDEO = Video(
    modes=(VideoMode("movie", 0), VideoMode("game", 1)),
    authoring_defaults=VideoSettings(whole_screen=True),
    white_balance=_WHITE_BALANCE,
    edges=("left", "top", "right", "bottom"),
    blank_screen=_BLANK_SCREEN,
)

_SCENES = Scenes("h6199", frozenset({0, 1}))

_CAPS_EARLY = _CAPS - {Cap.SEGMENT_BRIGHTNESS}  # its colour-only pages and frames carry no segment level
_REGISTER = BrightnessRegister(20, 254)
_WRITERS_EARLY = Writers(
    brightness=EARLY_COMMANDS.brightness,
    static_colour=EARLY_COMMANDS.static_colour,
    music_selector=EARLY_COMMANDS.music_selector,
)
_COMMANDS_EARLY = StandardCommands(
    segments=_SEGMENTS,
    kelvin=_KELVIN,
    brightness=_REGISTER.to_wire,
    brightness_reply=_REGISTER.from_wire,
    writers=_WRITERS_EARLY,
)
# Pages a lamp outside the standard language answers: colour only, asked with the colour mode selector it uses.
_STATUS_COLOUR_ONLY = replace(_STATUS, segment_query="colour_segments", colour_mode_selector=1)
_MUSIC_EARLY = Music(
    modes=(
        MusicMode(
            "energetic",
            0x00,
            default_sensitivity=99,
            colour_modes=(),
            default_colour_mode=None,
        ),
        MusicMode("rhythm", 0x05, default_sensitivity=99, supports_calm=True),
        MusicMode("spectrum", 0x03, default_sensitivity=99),
        MusicMode("rolling", 0x02, default_sensitivity=99),
    ),
    sensitivity_max=99,
    sensitivity_default=99,
)
# The early language runs every uploaded scene, and every uploaded layered effect, of a type through one selector.
_TYPE_SELECTORS_EARLY = {SceneType.PALETTE: 199, SceneType.LAYERED: 401}
_PALETTE = replace(DIY_ROUTE, destination_range=(1, 240))
_PALETTE_EARLY = EffectRoute(
    Transfer.A1,
    Start.DIY,
    destination_range=(1, 240),
)  # its palette DIY travels in A1 frames
# Firmware without scene uploads runs these built-in scenes by their selector alone.
_SELECTOR_CODES = frozenset({0, 1, 4, 5, 7, 8, 9, 10, 15, 16, 21, 22})
_DREAMVIEW_MEMBERS = 5  # the reference's limit for this product type
_KNOWN_LANGUAGE = When(protocol_ids=_PROTOCOL_IDS)

MODEL = Model(
    sku="H6199",
    protocol_ids=_PROTOCOL_IDS,
    caps=_CAPS,
    commands=_COMMANDS,
    status=_STATUS,
    scenes=_SCENES,
    palette=STANDARD_PALETTE,
    upload_acks=frozenset(),  # starts an upload whatever its acknowledgement says, as the integration always has
    video=_VIDEO,
    dreamview_members=_DREAMVIEW_MEMBERS,
    rules=(
        Rule(
            "command language: protocol 1/1 speaks the early language, 2/1 and later the standard one. Without a "
            "protocol ID the language is unknown, and power, the one write every language shares, is all it takes",
            cases=(
                Case(
                    (When(protocol_ids=_STANDARD | _NEWER),),
                    {
                        "caps": _CAPS,
                        "commands": _COMMANDS,
                        "status": _STATUS,
                        "music": _MUSIC,
                        "scenes.type_selectors": {},
                        "effects.palette": _PALETTE,
                        "effects.palette_combined": _PALETTE,
                    },
                ),
                Case(
                    (When(protocol_ids=_EARLY),),
                    {
                        "caps": _CAPS_EARLY,
                        "commands": _COMMANDS_EARLY,
                        "status": _STATUS_COLOUR_ONLY,
                        "music": _MUSIC_EARLY,
                        "scenes.type_selectors": _TYPE_SELECTORS_EARLY,
                        "effects.palette": _PALETTE_EARLY,
                        "effects.palette_combined": _PALETTE_EARLY,
                    },
                ),
            ),
            otherwise={
                "caps": frozenset({Cap.POWER}),
                "commands": _COMMANDS_EARLY,
                "status": _STATUS_COLOUR_ONLY,
                "music": _MUSIC_EARLY,
                "scenes.type_selectors": {},
                "effects.palette": None,
                "effects.palette_combined": None,
            },
        ),
        Rule(
            "scene uploads and video sound effects: 1/1 and 2/1 take them from firmware 1.06.01 on hardware 1.x, or "
            "1.07.02 on hardware 3.x except 3.04.x; 3/1 and 4/1 always do",
            cases=(
                Case(
                    (
                        When("1.06.01", "1.00.00", "2.00.00", _EARLY | _STANDARD),
                        When("1.07.02", "3.00.00", "3.04.00", _EARLY | _STANDARD),
                        When("1.07.02", "3.05.00", "4.00.00", _EARLY | _STANDARD),
                        When(protocol_ids=_NEWER),
                    ),
                    {
                        "scenes.scene_formats": _SCENES.scene_formats,
                        "scenes.selector_codes": frozenset(),
                        "scenes.uploads": True,
                        "video_sound_effects": True,
                        "effects.layered": LAYERED_ROUTE,
                    },
                ),
            ),
            otherwise={
                "scenes.scene_formats": frozenset({0}),
                "scenes.selector_codes": _SELECTOR_CODES,
                "scenes.uploads": False,
                "video_sound_effects": False,
                "effects.layered": None,
            },
        ),
        Rule(
            "relative brightness and blank screen: firmware 1.10.02 on hardware 3.02.01 or 3.02.10 with Wi-Fi firmware "
            "1.00.30 or later on Wi-Fi hardware 1.03.00",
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
            "white balance: firmware 1.08.11 on hardware 3.02.01 or later with Wi-Fi firmware 1.00.23 or later on "
            "Wi-Fi hardware 1.03.00 or later",
            cases=(
                Case(
                    (When("1.08.11", "3.02.01", wifi_firmware_at_least="1.00.23", wifi_hardware_at_least="1.03.00"),),
                    {"video_registers.white_balance": True},
                ),
            ),
            otherwise={"video_registers.white_balance": False},
        ),
        Rule(
            "camera controls on every H6199 whose command language is known",
            cases=(Case((_KNOWN_LANGUAGE,), {"camera_controls": True}),),
            otherwise={"camera_controls": False},
        ),
        Rule(
            "DreamView on every H6199 whose command language is known",
            cases=(Case((_KNOWN_LANGUAGE,), {"dreamview": True}),),
            otherwise={"dreamview": False},
        ),
        Rule(
            "one DreamView brightness for the whole group: firmware 1.09.00 on hardware 3.02.01 or later",
            cases=(Case((When("1.09.00", "3.02.01"),), {"dreamview_same_brightness": True}),),
            otherwise={"dreamview_same_brightness": False},
        ),
    ),
    default_effect_families=frozenset({"video"}),
)
