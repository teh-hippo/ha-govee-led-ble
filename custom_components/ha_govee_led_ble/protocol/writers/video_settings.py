"""Writers for video display settings and HDMI mode."""

from collections.abc import Sequence
from typing import Any

from .. import load_generated_class
from ..frame import child, serialize_frame

Video = load_generated_class("video_settings", "VideoSettings")
Hdmi = load_generated_class("hdmi_video", "HdmiVideo")
WHITE_BALANCE_POSITIONS = range(
    int(Video.WhiteBalancePositionLimit.minimum), int(Video.WhiteBalancePositionLimit.maximum) + 1
)
_BODY_SIZE = 17  # every command body, up to the checksum
_VIDEO_TAIL_SIZE = 10
_DISPLAY_SETTING_HEAD = 2  # setting id and payload length
_WHITE_BALANCE_SIZE = 3
_BLANK_SCREEN_SIZE = 6
_RELATIVE_HEAD = 2  # selector and edge count
_MANUAL = 1  # the gains are set, not left to the lamp


def _frame(opcode: Any, body_type: Any) -> tuple[Any, Any]:
    root = Video()
    root.opcode = opcode
    root.body = child(body_type, root)
    return root, root.body


def _display_setting(setting: Any, payload_type: Any, size: int) -> tuple[Any, Any]:
    root, body = _frame(Video.CommandOp.display_setting, Video.DisplaySetting)
    body.setting = setting
    body.len = size
    body.payload = child(payload_type, body)
    body.unknown_tail = bytes(_BODY_SIZE - _DISPLAY_SETTING_HEAD - size)
    return root, body.payload


def calibrate(setting: str) -> bytes:
    """Start the calibration that a setting names; it carries no value."""
    root, body = _frame(Video.CommandOp.display_setting, Video.DisplaySetting)
    body.setting = Video.DisplaySettingId[setting]
    body.len, body.payload = 0, b""
    body.unknown_tail = bytes(_BODY_SIZE - _DISPLAY_SETTING_HEAD)
    return serialize_frame(root)


def white_balance(red: int, blue: int) -> bytes:
    root, payload = _display_setting(Video.DisplaySettingId.white_balance, Video.WhiteBalance, _WHITE_BALANCE_SIZE)
    payload.manual, payload.red, payload.blue = _MANUAL, red, blue
    return serialize_frame(root)


def white_balance_position(position: int) -> bytes:
    root, payload = _display_setting(Video.DisplaySettingId.white_balance_position, Video.WhiteBalancePosition, 1)
    payload.position = position
    return serialize_frame(root)


def blank_screen(enabled: bool, detection: int, low_brightness_seconds: int, same_tone_seconds: int) -> bytes:
    root, payload = _display_setting(Video.DisplaySettingId.blank_screen, Video.BlankScreen, _BLANK_SCREEN_SIZE)
    payload.is_on = int(enabled)
    payload.detection = Video.BlankScreenDetection(detection)
    payload.low_brightness_seconds = low_brightness_seconds
    payload.same_tone_seconds = same_tone_seconds
    return serialize_frame(root)


def whole_relative_brightness(level: int) -> bytes:
    root, payload = _display_setting(Video.DisplaySettingId.whole_relative_brightness, Video.WholeRelativeBrightness, 1)
    payload.level = level
    return serialize_frame(root)


def hdr_contrast(position: int) -> bytes:
    root, payload = _display_setting(Video.DisplaySettingId.hdr_contrast, Video.HdrContrast, 2)
    payload.enabled, payload.position = 1, position
    return serialize_frame(root)


def black_border(enabled: bool) -> bytes:
    root, payload = _display_setting(Video.DisplaySettingId.black_border, Video.BlackBorder, 1)
    payload.is_on = int(enabled)
    return serialize_frame(root)


def saturation(level: int) -> bytes:
    root, payload = _display_setting(Video.DisplaySettingId.video_saturation, Video.Saturation, 1)
    payload.level = level
    return serialize_frame(root)


def sensitivity(level: int) -> bytes:
    root, payload = _display_setting(Video.DisplaySettingId.video_sensitivity, Video.Saturation, 1)
    payload.level = level
    return serialize_frame(root)


def hdmi_input(port: int) -> bytes:
    root, payload = _display_setting(Video.DisplaySettingId.hdmi_input, Video.HdmiInput, 1)
    payload.port = port
    return serialize_frame(root)


def hdmi_box_light(enabled: bool, brightness: int, automatic: bool, selection: int) -> bytes:
    root, payload = _frame(Video.CommandOp.hdmi_box_light, Video.HdmiBoxLight)
    payload.enabled, payload.brightness = int(enabled), brightness
    payload.manual, payload.selection = int(not automatic), selection
    payload.tail = bytes(_BODY_SIZE - 4)
    return serialize_frame(root)


def colour_calibration(levels: tuple[int, ...]) -> bytes:
    root, payload = _display_setting(Video.DisplaySettingId.colour_calibration, Video.ColourCalibration, len(levels))
    payload.levels = list(levels)
    return serialize_frame(root)


def hdmi_blank_screen(enabled: bool, seconds: int) -> bytes:
    root, payload = _display_setting(Video.DisplaySettingId.hdmi_blank_screen, Video.HdmiBlankScreen, 3)
    payload.is_on, payload.seconds = int(enabled), seconds
    return serialize_frame(root)


def hdmi_mode(*, whole_screen: bool, level: int, sound_effects: bool, softness: int) -> bytes:
    root = Hdmi()
    root.mode = child(Hdmi.Selector, root)
    root.mode.effect = 9 if whole_screen else 8
    root.mode.saturation = level
    root.mode.sound_effects = int(sound_effects)
    root.mode.softness = softness
    root.padding = bytes(_VIDEO_TAIL_SIZE)
    return serialize_frame(root)


def relative_brightness(edges: Sequence[int], retained: bytes = b"") -> bytes:
    root, body = _frame(Video.CommandOp.relative_brightness, Video.RelativeBrightness)
    body.num_edges = len(edges)
    body.edges = list(edges)
    body.unknown_tail = retained + bytes(_BODY_SIZE - _RELATIVE_HEAD - len(edges) - len(retained))
    return serialize_frame(root)
