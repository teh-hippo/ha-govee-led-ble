"""The H8604's HDMI video mode, its indicator light and its picture registers."""

from collections.abc import Mapping
from dataclasses import replace
from functools import partial
from typing import TYPE_CHECKING, Any

from ...protocol.converters import PERCENT_MAX
from ...protocol.frame import child, schema_root, serialize_frame
from ...protocol.writers import parts, standard_queries, video_settings
from ..actions import Action
from ..own_protocol import OwnProtocol
from ..status import Read, exactly_one
from ..video import AreaNames, BlankScreenControl, VideoContract, VideoControl, VideoNames, VideoNumber, VideoSwitch
from ..vocab import BlankScreenPolicy, SensorSpec, SentDelay, VideoSettings

if TYPE_CHECKING:
    from ..product import Resolved

_PART_SCREEN, _WHOLE_SCREEN = 8, 9
_KEPT_SATURATION = "mode_saturation"  # an HDR box keeps saturation apart but expects the mode's byte back
_BOX_AREAS = range(1, 11)
_STARTING_BOX_AREA = 9
_LEVEL = 50
_BOX_TAIL = 13  # zero bytes after the box light's settings
_SETTING_SIZE = 15  # a display setting's value and its padding
_ONE_DELAY = 1  # the only detection the box has
_DELAYS = (15, 30, *range(60, 301, 60))
_SENT_DELAY = SentDelay(15, 300, 30)


def _observe(reply: Any) -> Mapping[str, object]:
    return {
        "whole_screen": reply.effect >= _WHOLE_SCREEN,
        "saturation": reply.saturation,
        "sound_effects": reply.sound_effects == 1,
        "softness": reply.softness,
    }


def _observe_hdr(reply: Any) -> Mapping[str, object]:
    shown = dict(_observe(reply))
    shown[_KEPT_SATURATION] = shown.pop("saturation")
    return shown


def _command(opcode: str) -> tuple[Any, Any]:
    wire = schema_root("h8604")
    root = wire.Write()
    root.header = schema_root("framing").Prefix.command
    root.body = child(wire.CommandWrite, root)
    root.body.opcode = wire.CommandOp[opcode]
    return root, wire


def _compose(_source: int, settings: VideoSettings, carried: Mapping[str, object]) -> bytes:
    root, wire = _command("multi")
    multi = root.body.body = child(wire.Multi, root.body)
    multi.sub = schema_root("standard_commands").MultiSub.video
    mode = multi.sub_body = child(wire.Selector, multi)
    mode.effect = _WHOLE_SCREEN if settings.whole_screen else _PART_SCREEN
    mode.saturation = carried.get(_KEPT_SATURATION, settings.saturation)
    mode.sound_effects = int(settings.sound_effects)
    mode.softness = settings.softness
    return serialize_frame(root)


def _setting(name: str, body: str, size: int, **values: object) -> bytes:
    root, wire = _command("display_setting")
    setting = root.body.body = child(wire.DisplaySetting, root.body)
    setting.setting = schema_root("video_settings").DisplaySettingId[name]
    setting.len = size
    payload = setting.payload = child(getattr(wire, body), setting)
    for key, value in values.items():
        setattr(payload, key, value)
    setting.zeros = [0] * (_SETTING_SIZE - size)
    return serialize_frame(root)


def _input(port: int) -> bytes:
    return _setting("hdmi_input", "HdmiInput", 1, port=port)


def _sensitivity(level: int) -> bytes:
    return _setting("video_sensitivity", "Saturation", 1, level=level)


def _saturation(level: int) -> bytes:
    return _setting("video_saturation", "Saturation", 1, level=level)


def _calibration(levels: tuple[int, ...]) -> bytes:
    return _setting("colour_calibration", "ColourCalibration", len(levels), levels=list(levels))


def _blank_screen(enabled: bool, policy: BlankScreenPolicy) -> bytes:
    if policy.detection != _ONE_DELAY or policy.same_tone_seconds:
        raise ValueError("HDMI blank screen takes a single delay")
    return _setting(
        "hdmi_blank_screen",
        "HdmiBlankScreen",
        3,
        is_on=int(enabled),
        seconds=_SENT_DELAY.of(policy.low_brightness_seconds),
    )


def _box_light(value: tuple[bool, int, bool, int]) -> bytes:
    enabled, brightness, automatic, area = value
    root, wire = _command("hdmi_box_light")
    box = root.body.body = child(wire.HdmiBoxLight, root.body)
    box.enabled, box.brightness = int(enabled), brightness
    box.manual, box.selection = int(not automatic), area
    box.tail = bytes(_BOX_TAIL)
    return serialize_frame(root)


def _level(key: str, label: str) -> VideoNumber:
    return VideoNumber(key, label, _LEVEL, 1, PERCENT_MAX)


BOX = VideoControl(
    "hdmi_box_light",
    "Ambiance Indicator Light",
    (
        VideoSwitch("box_enabled", "On/Off", default=False),
        _level("box_brightness", "Brightness"),
        VideoSwitch("box_automatic", "Be consistent with strip lights", default=True),
        VideoNumber(
            "box_selection", "Synchronize to specific areas", _STARTING_BOX_AREA, _BOX_AREAS[0], _BOX_AREAS[-1]
        ),
    ),
    _box_light,
    partial=False,
    evidence="hdmi_box_light",
)
_INPUT = VideoControl(
    "hdmi_input",
    "HDMI Ports",
    (VideoNumber("hdmi_input", "HDMI Ports", 1, 1, 4),),
    _input,
    partial=False,
    evidence="hdmi_input",
)
_SENSITIVITY = VideoControl(
    "video_sensitivity",
    "Sensitivity",
    (_level("video_sensitivity", "Sensitivity"),),
    _sensitivity,
    partial=False,
    evidence="video_sensitivity",
)
_STANDARD_COLOURS = ("yellow", "blue", "purple")


def controls(*, hdr: bool) -> tuple[VideoControl, ...]:
    """HDR adds a red calibration."""
    colours = (*_STANDARD_COLOURS, "red") if hdr else _STANDARD_COLOURS
    levels = tuple(_level(f"calibration_{colour}", colour.title()) for colour in colours)
    return (
        BOX,
        _INPUT,
        _SENSITIVITY,
        VideoControl(
            "colour_calibration",
            "Color Calibration",
            levels,
            _calibration,
            partial=False,
            evidence="colour_calibration",
        ),
    )


_VIDEO = VideoContract(
    observe=_observe,
    compose=_compose,
    levels=(1, 100),
    authoring=VideoSettings(whole_screen=False, saturation=50, sound_effects=False, softness=50, brightness=50),
    confirms=("whole_screen", "softness", "sound_effects", "saturation"),
    areas=AreaNames("Capture region", "Capture area", "All", "Part"),
    brightness=None,
    partial_edits=False,
)
_HDR_VIDEO = replace(
    _VIDEO,
    observe=_observe_hdr,
    carried=(_KEPT_SATURATION,),
    apart=(
        VideoControl(
            "video_saturation",
            "Saturation",
            (_level("saturation", "Saturation"),),
            _saturation,
            partial=False,
            evidence="video_saturation",
        ),
    ),
)


def video(*, hdr: bool) -> VideoContract:
    return _HDR_VIDEO if hdr else _VIDEO


BLANK_SCREEN = BlankScreenControl(
    BlankScreenPolicy(_ONE_DELAY, 30, 0),
    delay=VideoNumber("blank_screen_duration_seconds", "Duration (sec)", 30, _DELAYS[0], _DELAYS[-1], _DELAYS),
    encode=_blank_screen,
    is_on=exactly_one,
    evidence=Read.BLANK_SCREEN,
    start=False,
)


def _display_setting(model: Resolved, reply: Any) -> Mapping[Any, object]:
    payload, name = reply.payload, getattr(reply.setting, "name", None)
    hdr = "video_saturation" in model.reads
    match name:
        case "hdmi_blank_screen":
            return {
                Read.BLANK_SCREEN.value: (exactly_one(payload.is_on), BlankScreenPolicy(_ONE_DELAY, payload.seconds, 0))
            }
        case "hdmi_input":
            return {name: payload.port, "hdmi_connected": payload.connected}
        case "hdr_calibration":
            return {
                "video_saturation": payload.saturation,
                "colour_calibration": tuple(payload.levels),
            }
        case "colour_calibration":
            whole = len(_STANDARD_COLOURS) + 1
            count = whole if hdr else len(_STANDARD_COLOURS)
            return {name: tuple(payload.levels[:count])} if len(payload.levels) in {count, whole} else {}
        case "video_sensitivity":
            return {name: payload.level}
        case "video_saturation" if hdr:
            return {name: payload.level}
    return {}


def _hardware(_model: Resolved, reply: Any) -> Mapping[Any, object]:
    if not hasattr(reply, "box_light"):
        return {}
    box = reply.box_light
    automatic = box.manual == 0
    area = box.selection if automatic or box.selection in _BOX_AREAS else _STARTING_BOX_AREA
    return {"hdmi_box_light": (box.enabled == 1, max(1, box.brightness), automatic, area)}


def _detail(_model: Resolved, report: Any) -> Mapping[Any, object]:
    if getattr(report.kind, "name", None) != "hdmi_input":
        return {}
    return {"hdmi_input": report.body.port, "hdmi_connected": report.body.connected}


def _ask(setting: str) -> partial[bytes]:
    return partial(standard_queries.query, "display_setting", setting=setting)


def _input_sensor(bit: int) -> SensorSpec:
    """Whether an input has something plugged in; the inputs are reported together, the first in the highest bit."""
    return SensorSpec(
        "hdmi_input",
        ("connected", "not_connected"),
        state=lambda _port, inputs: (
            ("connected" if inputs & bit else "not_connected") if isinstance(inputs, int) else None
        ),
        held=("hdmi_connected",),
        enabled_default=False,
    )


OWN = OwnProtocol(
    sensors={f"hdmi_{port}": _input_sensor(bit) for port, bit in enumerate((0x8, 0x4, 0x2, 0x1), 1)},
    queries={
        "hdmi_box_light": parts.device_info,
        Read.BLANK_SCREEN: _ask("hdmi_blank_screen"),
        **{
            read: _ask(read)
            for read in (
                "hdmi_input",
                "video_sensitivity",
                "colour_calibration",
                "video_saturation",
                "hdr_calibration",
            )
        },
    },
    replies={Read.HARDWARE.value: _hardware, "display_setting": _display_setting, "detail": _detail},
)

CALIBRATE_HDR = Action(
    "calibrate_hdr",
    partial(video_settings.calibrate, "hdr_calibration"),
    then=("hdr_calibration",),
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
