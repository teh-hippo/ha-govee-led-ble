"""Writers for video display settings."""

from collections.abc import Sequence
from typing import Any

from .. import load_generated_class
from ..frame import child, serialize_frame

Video = load_generated_class("video_settings", "VideoSettings")
WHITE_BALANCE_POSITIONS = range(
    int(Video.WhiteBalancePositionLimit.minimum), int(Video.WhiteBalancePositionLimit.maximum) + 1
)
_BODY_SIZE = 17  # every command body, up to the checksum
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


def black_border(enabled: bool) -> bytes:
    root, payload = _display_setting(Video.DisplaySettingId.black_border, Video.BlackBorder, 1)
    payload.is_on = int(enabled)
    return serialize_frame(root)


def relative_brightness(edges: Sequence[int], retained: bytes = b"") -> bytes:
    root, body = _frame(Video.CommandOp.relative_brightness, Video.RelativeBrightness)
    body.num_edges = len(edges)
    body.edges = list(edges)
    body.unknown_tail = retained + bytes(_BODY_SIZE - _RELATIVE_HEAD - len(edges) - len(retained))
    return serialize_frame(root)
