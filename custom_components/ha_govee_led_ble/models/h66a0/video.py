"""The H66A0's video mode, which takes a picture style, and its own display settings."""

from collections.abc import Mapping
from dataclasses import replace
from enum import IntEnum
from functools import partial
from typing import TYPE_CHECKING, Any

from ...protocol.frame import child, schema_root, serialize_frame
from ...protocol.writers import standard_queries, video_settings
from ..actions import Action, Completion
from ..own_protocol import OwnProtocol
from ..status import exactly_one
from ..video import (
    Captures,
    PictureSettings,
    PictureVideo,
    VideoContract,
    VideoControl,
    VideoNames,
    VideoNumber,
    observe_picture,
)
from ..vocab import (
    BlankDetection,
    BlankScreenTimerChoices,
    SensorSpec,
    SentDelay,
    VideoSettings,
)

if TYPE_CHECKING:
    from ..product import Resolved

LOW_BRIGHTNESS_DETECTION = BlankDetection(1, "Low Brightness", "Duration")
SAME_TONE_DETECTION = BlankDetection(2, "Same Hue", "Duration")
BLANK_SCREEN_TIMERS = BlankScreenTimerChoices(
    detections=(LOW_BRIGHTNESS_DETECTION, SAME_TONE_DETECTION),
    low_brightness=(*range(10, 60), *range(60, 301, 60)),
    same_tone=tuple(range(120, 1801, 60)),
    low_brightness_sent=SentDelay(5, 300, 10),
    same_tone_sent=SentDelay(120, 1800, 300),
)
_LEVELS = (1, 100)  # saturation and softness
_CONTRAST_POSITIONS = range(1, 5)
_MODE_PADDING = 10  # zero bytes after the mode's settings
_SETTING_SIZE = 15  # a display setting's value and its padding


class PictureStyle(IntEnum):
    SOLID = 9
    VIVID = 8
    SMOOTH = 10
    DELICATE = 11


def _observe(reply: Any) -> Mapping[str, object]:
    return {
        **observe_picture(reply, _LEVELS, exactly_one),
        "picture_style": PictureStyle(reply.picture_style),
        "capture_raw": int(reply.raw_picture_style),
    }


def _command(opcode: str) -> tuple[Any, Any]:
    wire = schema_root("h66a0")
    root = wire.Write()
    root.header = schema_root("framing").Prefix.command
    root.body = child(wire.CommandWrite, root)
    root.body.opcode = wire.CommandOp[opcode]
    return root, wire


def compose(source: int, settings: PictureSettings) -> bytes:
    root, wire = _command("multi")
    multi = root.body.body = child(wire.Multi, root.body)
    multi.sub = schema_root("standard_commands").MultiSub.video
    video = multi.sub_body = child(wire.FourStyleVideoSelector, multi)
    video.source = schema_root("selectors").VideoSource(source)
    video.picture_style = settings.capture
    video.saturation = settings.saturation
    video.sound_effects = int(settings.sound_effects)
    video.softness = settings.softness
    video.padding = bytes(_MODE_PADDING)
    return serialize_frame(root)


_STYLES = Captures(
    tuple((style.name.lower(), style) for style in PictureStyle),
    "Picture style",
    "Picture style",
    partial=True,
    start="vivid",
    labels={"solid": "Solid", "vivid": "Vivid", "smooth": "Smooth", "delicate": "Delicate"},
)
VIDEO = VideoContract(
    observe=_observe,
    levels=_LEVELS,
    authoring=VideoSettings(whole_screen=False, saturation=50, sound_effects=False, softness=50, brightness=50),
    fresh=PictureVideo("capture", "picture_style", _STYLES.start_value, 50, False, _LEVELS, compose, remembers=True),
    captures=_STYLES,
    areas=None,
    brightness=None,
    partial_edits=True,
)


def _write_contrast(position: int) -> bytes:
    root, wire = _command("display_setting")
    setting = root.body.body = child(wire.DisplaySetting, root.body)
    setting.setting = schema_root("video_settings").DisplaySettingId.hdr_contrast
    setting.len = 2
    contrast = setting.payload = child(wire.HdrContrast, setting)
    contrast.enabled, contrast.position = 1, position
    setting.zeros = [0] * (_SETTING_SIZE - setting.len)
    return serialize_frame(root)


CONTRAST = VideoControl(
    "hdr_contrast",
    "HDR contrast",
    (
        VideoNumber(
            "hdr_contrast", "HDR contrast", _CONTRAST_POSITIONS[0], _CONTRAST_POSITIONS[0], _CONTRAST_POSITIONS[-1]
        ),
    ),
    _write_contrast,
    partial=True,
    evidence="hdr_contrast",
)


def _display_setting(model: Resolved, reply: Any) -> Mapping[Any, object]:
    setting = getattr(reply.setting, "name", None)
    if setting == "white_balance_calibrated" and setting in model.reads:
        return {setting: reply.payload.calibrated == 1}
    if setting != "hdr_contrast":
        return {}
    contrast = reply.payload
    shown = contrast.enabled and contrast.position in _CONTRAST_POSITIONS
    return {"hdr_contrast": contrast.position if shown else None}


OWN = OwnProtocol(
    queries={"hdr_contrast": partial(standard_queries.query, "display_setting", setting="hdr_contrast")},
    replies={"display_setting": _display_setting},
)


def _calibration(calibrated: object) -> str | None:
    return ("calibrated" if calibrated else "not_calibrated") if isinstance(calibrated, bool) else None


OWN_WITH_CALIBRATION = replace(
    OWN,
    queries={
        **OWN.queries,
        "white_balance_calibrated": partial(
            standard_queries.query, "display_setting", setting="white_balance_calibrated"
        ),
    },
    sensors={
        "white_balance_calibrated": SensorSpec(
            "white_balance_calibrated", ("calibrated", "not_calibrated"), state=_calibration
        )
    },
)


def _calibration_finished(report: Any) -> bool:
    return report.report.name == "detail" and getattr(report.body.kind, "name", None) == "white_balance_complete"


CALIBRATE_WHITE_BALANCE = Action(
    "calibrate_white_balance",
    partial(video_settings.calibrate, "calibrate_white_balance"),
    completion=Completion(_calibration_finished, within=15.0),
    rearranges=False,
    button=True,
    confirm_start=False,
    upload=None,
)

NAMES = VideoNames(
    saturation="Saturation",
    sound_effects="Sound Effects",
    softness="Softness",
    relative_brightness="Relative brightness",
    whole_relative_brightness=None,
    white_balance=None,
    blank_screen="Blank Screen Settings",
    black_border="Black Bar Elimination",
    edges=("Left", "Top", "Right", "Bottom"),
)
