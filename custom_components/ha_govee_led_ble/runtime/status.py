"""Decode notifications with the model's own schema into normalised fields, and key replies to writes."""

from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from typing import Any

from kaitaistruct import KaitaiStructError

from ..models.vocab import BlankScreenPolicy, Model, VideoSettings
from ..protocol.frame import parse, schema_root
from ..protocol.transport import (
    A1_PREFIX,
    A1_UPLOAD,
    A3_PREFIX,
    FRAME_SIZE,
    QUERY_PREFIX,
    REPORT_PREFIX,
    a1_uploads,
    uploads,
    xor_checksum,
)

# "power", "brightness", "mode", ("colour", n), ("level", n) with n from 1, and ("part", n) by the part's number.
type FieldKey = str | tuple[str, int]
type ReplyKey = tuple[Any, ...]
REPORT = "report"  # the first part of a ReplyKey for what the lamp sends unasked


@dataclass(frozen=True)
class Ack:
    key: ReplyKey
    ok: bool


@dataclass(frozen=True)
class Reply:
    key: ReplyKey
    fields: Mapping[FieldKey, object] = field(default_factory=dict)
    identity: Mapping[str, str] = field(default_factory=dict)  # keyed by the identity read


def decode(model: Model, frame: bytes) -> Ack | Reply | None:
    """None for anything the model's notify type does not accept."""
    if len(frame) != FRAME_SIZE or xor_checksum(frame[:-1]) != frame[-1]:
        return None
    try:
        notify = parse(
            schema_root(model.schema).Notify, frame, model.commands.segments, model.status.segment_group_size
        )
    except KaitaiStructError, EOFError, UnicodeDecodeError, ValueError:
        return None
    body = notify.body
    if notify.header == REPORT_PREFIX:
        return Reply((REPORT, int(body.report)), _report(model, body))
    if notify.header != QUERY_PREFIX:
        return Ack(("ack", notify.header, body.opcode), bool(body.is_success))
    domain, data = body.domain.name, body.body
    match domain:
        case "power":
            return Reply((domain, 0), {"power": bool(data.is_on)})
        case "brightness":
            return Reply((domain, 0), {"brightness": model.commands.brightness_reply(data.percent)})
        case "colour_mode":
            return Reply((domain, 0), {"mode": _mode(data), **_video_settings(data)})
        case "firmware" | "hardware" | "wifi_firmware" | "wifi_hardware":
            return Reply((domain, 0), identity={domain: data.text})
        case "segments":
            fields: dict[FieldKey, object] = {}
            for n, record in enumerate(data.segments, _first(model, data.group)):
                fields["level", n], fields["colour", n] = record.brightness, _rgb(record.colour)
            return Reply((domain, data.group), fields)
        case "colour_segments":
            colours = enumerate(data.colours, _first(model, data.group))
            return Reply((domain, data.group), {("colour", n): _rgb(colour) for n, colour in colours})
        case "strip_direction" | "camera_position" | "gradual" if hasattr(data, "value"):  # a camera lamp's register
            return Reply((domain, 0), {domain: data.value})
        case "camera_status":  # a value the schema does not name is a status nobody has seen
            return Reply((domain, 0), {domain: getattr(data.status, "name", CAMERA_UNKNOWN)})
        case "display_setting":
            return Reply((domain, int(data.setting)), _display_setting(model, data))
        case "dreamview":
            return Reply((domain, 0), {domain: bool(data.value)})
        case "dreamview_saturation":
            return Reply((domain, 0), {domain: data.value})
        case "dreamview_sample":
            return Reply((domain, 0), {domain: (_name(data.area), _name(data.content))})
        case "dreamview_sound":
            return Reply((domain, 0), {domain: (bool(data.is_on), data.softness)})
        case "dreamview_members":
            return Reply((domain, 0), {domain: tuple(data.connected)})
        case "dreamview_brightness":
            return Reply((domain, 0), {domain: tuple(data.level)})
        case "dreamview_module":
            setting = _name(data.setting)
            fields = {f"dreamview_{setting}": bool(data.body.value)} if setting == "same_brightness" else {}
            return Reply((domain, int(data.setting)), fields)
        case "relative_brightness" if model.video is not None:
            return Reply((domain, 0), {domain: tuple(data.edges[: len(model.video.edges)])})
    return Reply((domain, 0))


def _report(model: Model, body: Any) -> dict[FieldKey, object]:
    report = getattr(body.report, "name", None)
    if report == "brightness":
        return {"brightness": model.commands.brightness_reply(body.body.value)}
    if report == "detail" and getattr(body.body.kind, "name", None) == "light_status":
        status = body.body.body
        reported = len(status.parts)
        fields: dict[FieldKey, object] = {"power": bool(status.is_on)}
        fields.update(
            (("part", p.enable), bool(status.parts[p.enable].enabled)) for p in model.parts if p.enable < reported
        )
        return fields
    if report == "members":
        return {"dreamview_members": tuple(body.body.connected)}
    if report == "dreamview" and getattr(body.body.kind, "name", None) == "switch":
        return {"dreamview": bool(body.body.is_on)}
    return {}


def _name(value: Any) -> object:
    """An enum member's name; a value the schema does not name stays a number."""
    return getattr(value, "name", int(value))


def _first(model: Model, group: int) -> int:
    """The 1-based segment a page starts with."""
    return (group - 1) * model.status.segment_group_size + 1


CAMERA_UNKNOWN = "unknown"
# The early language's own selectors report the same modes; its static detail establishes no colour or Kelvin.
_EARLY_MODES = {"early_static": "static", "early_music": "music"}


def _rgb(colour: Any) -> tuple[int, int, int]:
    return colour.red, colour.green, colour.blue


def _mode(data: Any) -> tuple[str, int | None]:
    name = getattr(data.mode, "name", str(data.mode))
    fields = {"static": "kelvin", "scene": "scene_id", "diy": "code", "music": "mode_id", "video": "source"}
    value = {**fields, "early_music": "mode_id"}.get(name)  # early static detail stays opaque
    raw = getattr(data.mode_body, value) if value else None
    return _EARLY_MODES.get(name, name), None if raw is None else int(getattr(raw, "value", raw))


def _video_settings(data: Any) -> dict[FieldKey, object]:
    if getattr(data.mode, "name", None) != "video":
        return {}
    body = data.mode_body
    return {f"video_{name}": type(default)(getattr(body, name)) for name, default in asdict(VideoSettings()).items()}


def _display_setting(model: Model, data: Any) -> dict[FieldKey, object]:
    payload, name = data.payload, getattr(data.setting, "name", None)
    if name == "blank_screen":
        policy = BlankScreenPolicy(int(payload.detection), payload.low_brightness_seconds, payload.same_tone_seconds)
        return {name: (bool(payload.is_on), policy)}
    if name == "white_balance" and model.video is not None:
        # Gains the lamp chose itself, or off the model's scale, have no position.
        current = payload.current
        gains = (current.red, current.blue)
        scale = model.video.white_balance
        return {name: scale.index(gains) + 1 if current.manual and gains in scale else None}
    return {}


def reply_keys(model: Model, frames: list[bytes]) -> list[ReplyKey | None]:
    """The reply each frame should draw, matching `decode`; upload data frames draw none."""
    root = schema_root(model.schema)
    ends = {end: parse(root.UploadBody, envelope).subtype for end, envelope in uploads(frames)}
    a1_ends = {end for end, _body in a1_uploads(frames)}
    keys: list[ReplyKey | None] = []
    for position, frame in enumerate(frames):
        write = parse(root.Write, frame)
        key: ReplyKey | None = None
        if write.header == A3_PREFIX:
            key = ("ack", A3_PREFIX, ends[position]) if position in ends else None
        elif write.header == A1_PREFIX:
            key = ("ack", A1_PREFIX, A1_UPLOAD) if position in a1_ends else None
        elif write.header == QUERY_PREFIX:
            query = write.body
            key = (query.domain.name, int(getattr(query.body, "group", getattr(query.body, "setting", 0))))
        else:
            key = ("ack", write.header, int(write.body.opcode.value))
        keys.append(key)
    return keys
