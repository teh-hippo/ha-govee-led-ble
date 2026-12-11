"""Decode notifications with the model's own schema into normalised fields, and key replies to writes."""

from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from typing import Any

from kaitaistruct import KaitaiStructError

from ..models.vocab import BlankScreenPolicy, Model, Read, VideoSettings
from ..protocol.frame import parse, schema_root
from ..protocol.transport import (
    A1_PREFIX,
    A1_UPLOAD,
    A3_PREFIX,
    A4_PREFIX,
    BULK_PREFIX,
    FRAME_SIZE,
    QUERY_PREFIX,
    REPORT_PREFIX,
    BulkAssembly,
    a1_uploads,
    a4_uploads,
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


def decode(model: Model, frame: bytes, bulk: BulkAssembly | None = None) -> Ack | Reply | None:
    """None for anything the model's notify type does not accept."""
    if len(frame) != FRAME_SIZE or xor_checksum(frame[:-1]) != frame[-1]:
        if bulk is not None and frame and frame[0] == BULK_PREFIX:
            bulk.reset()
        return None
    try:
        notify = parse(
            schema_root(model.schema).Notify, frame, model.commands.segments, model.status.segment_group_size
        )
    except KaitaiStructError, EOFError, TypeError, UnicodeDecodeError, ValueError:
        if bulk is not None and frame[0] == BULK_PREFIX:
            bulk.reset()
        return None
    body = notify.body
    if notify.header == BULK_PREFIX:
        try:
            first = body.body if body.index == 0 else None
            data = (bulk if bulk is not None else BulkAssembly()).accept(
                body.index,
                first.payload if first is not None else body.body,
                first.frame_count if first is not None else 0,
                first.final_size if first is not None else 0,
            )
            if data is None:
                return None
            return _bulk_reply(
                model,
                parse(
                    schema_root(model.schema).BulkPayload,
                    data,
                    model.commands.segments,
                    model.status.segment_group_size,
                ),
            )
        except KaitaiStructError, EOFError, TypeError, UnicodeDecodeError, ValueError:
            return None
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
            colour = _whole_colour(model, data) if model.status.mode_colour else {}
            return Reply((domain, 0), {"mode": _mode(data), **colour, **_video_settings(data)})
        case "firmware" | "hardware" | "wifi_firmware" | "wifi_hardware":
            if (text := getattr(data, "text", None)) is not None:
                return Reply((domain, 0), identity={domain: text})
            return Reply((domain, int(data.selector)))
        case "physical_ic_count":
            most = (
                model.segment_layout.max_segments * model.segment_layout.lights_per_segment
                if model.segment_layout
                else model.light_capacity
            )
            if data.count < 1 or (most is not None and data.count > most):
                return Reply((domain, 0))
            return Reply((domain, 0), {domain: data.count}, identity={domain: str(data.count)})
        case "segments" if Read.SEGMENTS in model.reads:
            fields: dict[FieldKey, object] = {}
            for n, record in enumerate(data.segments, _first(model, data.group)):
                fields["level", n], fields["colour", n] = record.brightness, _rgb(record.colour)
            return Reply((domain, data.group), fields)
        case "colour_segments" if Read.SEGMENTS in model.reads:
            colours = enumerate(data.colours, _first(model, data.group))
            return Reply((domain, data.group), {("colour", n): _rgb(colour) for n, colour in colours})
        case "strip_direction" | "camera_position" | "gradual" if hasattr(data, "value"):  # a camera lamp's register
            return Reply((domain, 0), {domain: data.value})
        case "gradual_early":
            return Reply((domain, 0), {Read.GRADUAL.value: data.value})
        case "power_on_behaviour" if Read.POWER_ON_BEHAVIOUR in model.reads:
            return Reply((domain, 0), {domain: int(data.state)})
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
            return Reply((domain, 0), {domain: tuple(data.edges[: len(model.video.brightness_zones)])})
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
    if report == "members" and model.dreamview is not None and model.dreamview.enabled:
        return {"dreamview_members": tuple(body.body.connected)}
    if (
        report == "dreamview"
        and model.dreamview is not None
        and model.dreamview.enabled
        and getattr(body.body.kind, "name", None) == "switch"
    ):
        return {"dreamview": bool(body.body.is_on)}
    return {}


def _name(value: Any) -> object:
    """An enum member's name; a value the schema does not name stays a number."""
    return getattr(value, "name", int(value))


def _first(model: Model, group: int) -> int:
    """The 1-based segment a page starts with."""
    return (group - 1) * model.status.page_size + 1


CAMERA_UNKNOWN = "unknown"
# The early language's and 0x0f floor-lamp's own selectors report the same modes; early static detail has no colour.
_EARLY_MODES = {"early_static": "static", "early_music": "music", "music_0f": "music"}


def _rgb(colour: Any) -> tuple[int, int, int]:
    return colour.red, colour.green, colour.blue


def _mode(data: Any) -> tuple[str, int | None]:
    name = getattr(data.mode, "name", str(data.mode))
    fields = {"static": "kelvin", "scene": "scene_id", "diy": "code", "music": "mode_id", "video": "source"}
    value = {**fields, "early_music": "mode_id", "music_0f": "mode_id", "whole_static": "kelvin"}.get(name)
    raw = getattr(data.mode_body, value, None) if value else None  # a record may stop before it
    return {**_EARLY_MODES, "whole_static": "static"}.get(name, name), None if raw is None else int(
        getattr(raw, "value", raw)
    )


def _whole_colour(model: Model, data: Any) -> dict[FieldKey, object]:
    """A one-segment lamp's static colour from its mode reply: Kelvin as its number, or as the companion colour a
    Kelvin flag marks; a companion off the model's table is no colour."""
    if getattr(data.mode, "name", None) != "whole_static" or model.commands.segments != 1:
        return {}
    body = data.mode_body
    if kelvin := getattr(body, "kelvin", 0):
        return {("colour", 1): int(kelvin)}
    if getattr(body, "is_kelvin", 0):
        found = model.commands.kelvin.kelvin_of(_rgb(body.companion))
        return {} if found is None else {("colour", 1): found}
    return {("colour", 1): _rgb(body.rgb)}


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
    a4_ends = {end: parse(root.A4UploadBody, envelope).subtype for end, envelope in a4_uploads(frames)}
    a1_ends = {end for end, _body in a1_uploads(frames)}
    keys: list[ReplyKey | None] = []
    for position, frame in enumerate(frames):
        write = parse(root.Write, frame)
        key: ReplyKey | None = None
        if write.header == A3_PREFIX:
            key = ("ack", A3_PREFIX, ends[position]) if position in ends else None
        elif write.header == A4_PREFIX:
            key = ("ack", A4_PREFIX, a4_ends[position]) if position in a4_ends else None
        elif write.header == A1_PREFIX:
            key = ("ack", A1_PREFIX, A1_UPLOAD) if position in a1_ends else None
        elif write.header == BULK_PREFIX:
            key = ("bulk_status", 0)
        elif write.header == QUERY_PREFIX:
            query = write.body
            key = (query.domain.name, int(getattr(query.body, "group", getattr(query.body, "setting", 0))))
        else:
            key = ("ack", write.header, int(write.body.opcode.value))
        keys.append(key)
    return keys


_BULK_DECODED = frozenset({"power", "brightness", "colour_mode", "segments", "parts", "power_on_behaviour"})


def _bulk_reply(model: Model, payload: Any) -> Reply:
    fields: dict[FieldKey, object] = {}
    seen: set[tuple[int, int]] = set()
    for record in payload.records:
        name, body = getattr(record.domain, "name", None), record.body
        if name not in _BULK_DECODED:
            continue  # kept opaque; device information carries one record per controller
        key = (int(record.domain), body.group if name == "segments" else 0)
        if key in seen:
            raise ValueError("duplicate bulk record")
        seen.add(key)
        if name == "power":
            fields["power"] = bool(body.is_on)
        elif name == "brightness":
            fields["brightness"] = model.commands.brightness_reply(body.percent)
        elif name == "colour_mode":
            fields["mode"] = _mode(body)
            fields.update(_whole_colour(model, body))
        elif name == "segments" and Read.SEGMENTS in model.reads:
            for n, record_ in enumerate(body.segments, _first(model, body.group)):
                fields["level", n], fields["colour", n] = record_.brightness, _rgb(record_.colour)
        elif name == "parts":
            fields.update(
                (("part", p.enable), bool(body.parts[p.enable].enabled))
                for p in model.parts
                if p.enable < len(body.parts)
            )
        elif name == "power_on_behaviour" and Read.POWER_ON_BEHAVIOUR in model.reads:
            fields[name] = int(body.state)
    return Reply(("bulk_status", 0), fields)
