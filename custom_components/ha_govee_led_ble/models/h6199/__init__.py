"""H6199 DreamView T1: a light strip behind a screen, with a camera that follows the picture."""

from dataclasses import replace

from ...protocol.converters import BrightnessRegister, KelvinTable
from ...protocol.transport import Transfer
from ...protocol.writers import early_commands
from ..catalogue import SceneType
from ..vocab import (
    DIY_ROUTE,
    LAYERED_ROUTE,
    SEGMENT_READS,
    STANDARD_MUSIC_MODES,
    STATE_READS,
    VERSION_READS,
    WIFI_VERSION_READS,
    BlankScreenPolicy,
    Cap,
    Case,
    EffectKind,
    EffectRoute,
    Model,
    Music,
    MusicMode,
    Rule,
    Scenes,
    StandardCommands,
    StandardStatus,
    Start,
    Video,
    VideoMode,
    VideoSetting,
    When,
    Writers,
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
    modes=STANDARD_MUSIC_MODES,
    sensitivity_max=100,
    sensitivity_default=99,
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
    white_balance=_WHITE_BALANCE,
    edges=("left", "top", "right", "bottom"),
    blank_screen=_BLANK_SCREEN,
)

_SCENES = Scenes("h6199", frozenset({0, 1}))

_EFFECTS = {EffectKind.PALETTE: DIY_ROUTE, EffectKind.LAYERED: LAYERED_ROUTE}

_CAPS_EARLY = _CAPS - {Cap.SEGMENT_BRIGHTNESS}  # its colour-only pages and frames carry no segment level
_REGISTER = BrightnessRegister(20, 254)
_WRITERS_EARLY = Writers(
    brightness=early_commands.brightness,
    static_colour=early_commands.static_colour,
    music_selector=early_commands.music_selector,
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
        MusicMode("energetic", 0x00),
        MusicMode("rhythm", 0x05),
        MusicMode("spectrum", 0x03),
        MusicMode("rolling", 0x02),
    )
)
# The early language runs every uploaded scene, and every uploaded layered effect, of a type through one selector.
_LAYERED_SELECTOR = 401
_SCENES_EARLY = replace(_SCENES, type_selectors={SceneType.PALETTE: 199, SceneType.LAYERED: _LAYERED_SELECTOR})
# Its palette DIY travels in A1 frames.
_PALETTE_EARLY = EffectRoute(Transfer.A1, Start.DIY)
_EFFECTS_EARLY = {
    EffectKind.PALETTE: _PALETTE_EARLY,
    EffectKind.LAYERED: replace(LAYERED_ROUTE, code=_LAYERED_SELECTOR),
}
# Firmware without scene uploads runs these built-in scenes by their selector alone.
_SCENES_SELECTOR_ONLY = Scenes(
    "h6199", frozenset({0}), selector_codes=frozenset({0, 1, 4, 5, 7, 8, 9, 10, 15, 16, 21, 22})
)

_STANDARD_LANGUAGE = {"commands": _COMMANDS, "music": _MUSIC, "status": _STATUS}
_EARLY_LANGUAGE = {"commands": _COMMANDS_EARLY, "music": _MUSIC_EARLY, "status": _STATUS_COLOUR_ONLY}
_DREAMVIEW_MEMBERS = 5  # the reference's limit for this product type
_ALL_REGISTERS = frozenset({VideoSetting.WHITE_BALANCE, VideoSetting.RELATIVE_BRIGHTNESS, VideoSetting.BLANK_SCREEN})
_UPLOADS = {
    **_STANDARD_LANGUAGE,
    "caps": _CAPS,
    "video_sound_effects": True,
    "scenes": _SCENES,
    "effects": _EFFECTS,
}
_NO_UPLOADS = {
    **_STANDARD_LANGUAGE,
    "caps": _CAPS,
    "video_sound_effects": False,
    "scenes": _SCENES_SELECTOR_ONLY,
    "effects": {EffectKind.PALETTE: DIY_ROUTE},
}
_EARLY_UPLOADS = {
    **_EARLY_LANGUAGE,
    "caps": _CAPS_EARLY,
    "video_sound_effects": True,
    "scenes": _SCENES_EARLY,
    "effects": _EFFECTS_EARLY,
}
_EARLY_NO_UPLOADS = {
    **_EARLY_LANGUAGE,
    "caps": _CAPS_EARLY,
    "video_sound_effects": False,
    "scenes": _SCENES_SELECTOR_ONLY,
    "effects": {EffectKind.PALETTE: _PALETTE_EARLY},
}
# Without a protocol ID the language is unknown; power is the one write every H6199 language shares.
_POWER_ONLY = {
    **_EARLY_LANGUAGE,
    "caps": frozenset({Cap.POWER}),
    "video_sound_effects": False,
    "scenes": _SCENES_SELECTOR_ONLY,
    "effects": {},
}

MODEL = Model(
    sku="H6199",
    protocol_ids=_PROTOCOL_IDS,
    caps=_CAPS,
    commands=_COMMANDS,
    status=_STATUS,
    upload_acks=frozenset(),  # starts an upload whatever its acknowledgement says, as the integration always has
    video=_VIDEO,
    rules=(
        Rule(
            "language, scene uploads and video sound effects: protocol 1/1 speaks the early language, 2/1 and later "
            "the standard one; 1/1 and 2/1 take scene uploads and sound effects from firmware 1.06.01 on hardware "
            "1.x, or 1.07.02 on hardware 3.x except 3.04.x; 3/1 and 4/1 always do. Without a protocol ID the lamp is "
            "power only",
            cases=(
                Case(
                    (
                        When("1.06.01", "1.00.00", "2.00.00", _STANDARD),
                        When("1.07.02", "3.00.00", "3.04.00", _STANDARD),
                        When("1.07.02", "3.05.00", "4.00.00", _STANDARD),
                        When(protocol_ids=_NEWER),
                    ),
                    _UPLOADS,
                ),
                Case((When(protocol_ids=_STANDARD),), _NO_UPLOADS),
                Case(
                    (
                        When("1.06.01", "1.00.00", "2.00.00", _EARLY),
                        When("1.07.02", "3.00.00", "3.04.00", _EARLY),
                        When("1.07.02", "3.05.00", "4.00.00", _EARLY),
                    ),
                    _EARLY_UPLOADS,
                ),
                Case((When(protocol_ids=_EARLY),), _EARLY_NO_UPLOADS),
            ),
            otherwise=_POWER_ONLY,
        ),
        Rule(
            "video registers: relative brightness and blank screen from firmware 1.10.02 on hardware 3.02.01 or "
            "3.02.10 with Wi-Fi firmware 1.00.30 or later on Wi-Fi hardware 1.03.00; white balance from firmware "
            "1.08.11 on hardware 3.02.01 or later with Wi-Fi firmware 1.00.23 or later on Wi-Fi hardware 1.03.00 or "
            "later",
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
                    {"video_registers": _ALL_REGISTERS},
                ),
                Case(
                    (When("1.08.11", "3.02.01", wifi_firmware_at_least="1.00.23", wifi_hardware_at_least="1.03.00"),),
                    {"video_registers": frozenset({VideoSetting.WHITE_BALANCE})},
                ),
            ),
            otherwise={"video_registers": frozenset()},
        ),
        Rule(
            "camera controls on every H6199 whose command language is known",
            cases=(Case((When(protocol_ids=_PROTOCOL_IDS),), {"camera_controls": True}),),
            otherwise={"camera_controls": False},
        ),
        Rule(
            "DreamView on every H6199 whose command language is known; one brightness for the whole group from "
            "firmware 1.09.00 on hardware 3.02.01 or later",
            cases=(
                Case(
                    (When("1.09.00", "3.02.01", protocol_ids=_PROTOCOL_IDS),),
                    {"dreamview": True, "dreamview_same_brightness": True, "dreamview_members": _DREAMVIEW_MEMBERS},
                ),
                Case(
                    (When(protocol_ids=_PROTOCOL_IDS),),
                    {"dreamview": True, "dreamview_same_brightness": False, "dreamview_members": _DREAMVIEW_MEMBERS},
                ),
            ),
            otherwise={"dreamview": False, "dreamview_same_brightness": False, "dreamview_members": 0},
        ),
    ),
    default_effect_families=frozenset({"video"}),
)
