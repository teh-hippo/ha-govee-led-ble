"""H6199 DreamView T1: a light strip behind a screen, with a camera that follows the picture."""

from dataclasses import replace

from ...protocol.converters import BrightnessRegister, KelvinTable
from ..catalogue import SceneType
from ..vocab import (
    ACK,
    IDENTITY_READS,
    BlankScreenPolicy,
    Cap,
    Case,
    Evidence,
    Model,
    Music,
    MusicMode,
    Read,
    Rule,
    Scenes,
    StandardCommands,
    StandardStatus,
    Video,
    VideoMode,
    VideoSetting,
    When,
)

_IC_COUNT = 15
_EARLY = frozenset({(1, 1)})  # the early command language
_STANDARD = frozenset({(2, 1)})  # the standard command language; 3/1 and 4/1 are newer and take scene uploads
_NEWER = frozenset({(3, 1), (4, 1)})
_KNOWN = _EARLY | _STANDARD | _NEWER
_DREAMVIEW_MEMBERS = 5  # the reference's limit for this product type
_KELVIN = KelvinTable(2000, 9000)
_REGISTER = BrightnessRegister(20, 254)

_STANDARD_COMMANDS = StandardCommands(segments=_IC_COUNT, kelvin=_KELVIN)
_EARLY_COMMANDS = StandardCommands(
    segments=_IC_COUNT,
    kelvin=_KELVIN,
    brightness=_REGISTER.to_wire,
    brightness_reply=_REGISTER.from_wire,
    language="early",
)
_STANDARD_MUSIC = Music(
    modes=(
        MusicMode("energetic", 0x05),
        MusicMode("rhythm", 0x03),
        MusicMode("spectrum", 0x04),
        MusicMode("rolling", 0x06),
    ),
    sensitivity_max=100,
    sensitivity_default=99,
)
_EARLY_MUSIC = Music(
    modes=(
        MusicMode("energetic", 0x00),
        MusicMode("rhythm", 0x05),
        MusicMode("spectrum", 0x03),
        MusicMode("rolling", 0x02),
    )
)

_FOUR_PER_PAGE = StandardStatus(
    reads=frozenset({Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE, *IDENTITY_READS, Read.SEGMENTS}),
    segment_group_size=4,
)
# Pages a lamp outside the standard language answers: colour only, asked with the colour mode selector it uses.
_COLOUR_ONLY = replace(_FOUR_PER_PAGE, segment_query="colour_segments", colour_mode_selector=1)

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
_SAME_TONE = 2
# The policy observed on a lamp: a single tone for 120 s blanks the strip; low brightness would after 10 s.
_BLANK_SCREEN = BlankScreenPolicy(_SAME_TONE, 10, 120)
_VIDEO = Video(
    modes=(VideoMode("movie", 0), VideoMode("game", 1)),
    white_balance=_WHITE_BALANCE,
    edges=("left", "top", "right", "bottom"),
    blank_screen=_BLANK_SCREEN,
)
_ALL_REGISTERS = frozenset({VideoSetting.WHITE_BALANCE, VideoSetting.RELATIVE_BRIGHTNESS, VideoSetting.BLANK_SCREEN})

_UPLOADED_SCENES = Scenes("h6199", frozenset({0, 1}))
# The early language runs every uploaded scene of a type through that type's selector.
_EARLY_UPLOADED_SCENES = replace(_UPLOADED_SCENES, type_selectors={SceneType.PALETTE: 199, SceneType.LAYERED: 401})
# Firmware without scene uploads runs these built-in scenes by their selector alone.
_SELECTOR_SCENES = Scenes("h6199", frozenset({0}), selector_codes=frozenset({0, 1, 4, 5, 7, 8, 9, 10, 15, 16, 21, 22}))

_STANDARD_CAPS = frozenset(
    {
        *(Cap.POWER, Cap.BRIGHTNESS, Cap.RGB, Cap.COLOUR_TEMP, Cap.SEGMENT_RGB, Cap.SEGMENT_BRIGHTNESS),
        *(Cap.SCENE, Cap.MUSIC, Cap.DIY, Cap.LAYERED, Cap.VIDEO),
    }
)
_EARLY_CAPS = _STANDARD_CAPS - {Cap.SEGMENT_BRIGHTNESS}  # its colour-only pages and frames carry no segment level
_UPLOAD_CATEGORIES = frozenset({"effects", "advanced"})
_STANDARD_LANGUAGE = {"commands": _STANDARD_COMMANDS, "music": _STANDARD_MUSIC, "status": _FOUR_PER_PAGE}
_EARLY_LANGUAGE = {"commands": _EARLY_COMMANDS, "music": _EARLY_MUSIC, "status": _COLOUR_ONLY}
_UPLOADS = {
    **_STANDARD_LANGUAGE,
    "caps": _STANDARD_CAPS,
    "video_sound_effects": True,
    "scenes": _UPLOADED_SCENES,
    "studio_categories": _UPLOAD_CATEGORIES,
}
_NO_UPLOADS = {
    **_STANDARD_LANGUAGE,
    "caps": _STANDARD_CAPS - {Cap.LAYERED},
    "video_sound_effects": False,
    "scenes": _SELECTOR_SCENES,
    "studio_categories": frozenset({"effects"}),
}
_EARLY_UPLOADS = {
    **_EARLY_LANGUAGE,
    "caps": _EARLY_CAPS,
    "video_sound_effects": True,
    "scenes": _EARLY_UPLOADED_SCENES,
    "studio_categories": _UPLOAD_CATEGORIES,
}
_EARLY_NO_UPLOADS = {
    **_EARLY_LANGUAGE,
    "caps": _EARLY_CAPS - {Cap.LAYERED},
    "video_sound_effects": False,
    "scenes": _SELECTOR_SCENES,
    "studio_categories": frozenset({"effects"}),
}
# Without a protocol ID the language is unknown; power is the one write every H6199 language shares.
_POWER_ONLY = {
    **_EARLY_LANGUAGE,
    "caps": frozenset({Cap.POWER}),
    "video_sound_effects": False,
    "scenes": _SELECTOR_SCENES,
    "studio_categories": frozenset(),
}

_CONFIRM: dict[Cap, Evidence] = {
    Cap.POWER: Read.POWER,
    Cap.BRIGHTNESS: Read.BRIGHTNESS,
    # Whole-strip colour trusts the ACK: page reads cost a second per change; the poll re-reads them.
    Cap.RGB: ACK,
    Cap.COLOUR_TEMP: ACK,
    Cap.SEGMENT_RGB: Read.SEGMENTS,
    Cap.SEGMENT_BRIGHTNESS: Read.SEGMENTS,
    Cap.SCENE: Read.COLOUR_MODE,
    Cap.MUSIC: Read.COLOUR_MODE,
    Cap.DIY: Read.COLOUR_MODE,
    Cap.LAYERED: Read.COLOUR_MODE,
    Cap.VIDEO: Read.COLOUR_MODE,
}

MODEL = Model(
    sku="H6199",
    protocol_ids=_KNOWN,
    caps=_STANDARD_CAPS,
    confirm=_CONFIRM,
    commands=_STANDARD_COMMANDS,
    status=_FOUR_PER_PAGE,
    video=_VIDEO,
    default_effect_families=frozenset({"video"}),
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
            cases=(Case((When(protocol_ids=_KNOWN),), {"camera_controls": True}),),
            otherwise={"camera_controls": False},
        ),
        Rule(
            "DreamView on every H6199 whose command language is known; one brightness for the whole group from "
            "firmware 1.09.00 on hardware 3.02.01 or later",
            cases=(
                Case(
                    (When("1.09.00", "3.02.01", protocol_ids=_KNOWN),),
                    {"dreamview": True, "dreamview_same_brightness": True, "dreamview_members": _DREAMVIEW_MEMBERS},
                ),
                Case(
                    (When(protocol_ids=_KNOWN),),
                    {"dreamview": True, "dreamview_same_brightness": False, "dreamview_members": _DREAMVIEW_MEMBERS},
                ),
            ),
            otherwise={"dreamview": False, "dreamview_same_brightness": False, "dreamview_members": 0},
        ),
    ),
    studio_categories=_UPLOAD_CATEGORIES,
)
