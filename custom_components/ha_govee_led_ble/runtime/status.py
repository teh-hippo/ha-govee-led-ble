"""Decode notifications with the model's own schema into normalised fields, and key replies to writes."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from kaitaistruct import KaitaiStructError

from ..models.vocab import Model
from ..protocol.frame import FRAME_SIZE, schema_root
from ..protocol.transport import A3_PREFIX, reassemble_a3, xor_checksum

type FieldKey = str | tuple[str, int]  # "power", "brightness", "mode", ("colour", n), ("level", n); n is 1-based
type ReplyKey = tuple[Any, ...]


@dataclass(frozen=True)
class Ack:
    key: ReplyKey
    ok: bool


@dataclass(frozen=True)
class Reply:
    key: ReplyKey
    fields: Mapping[FieldKey, object] = field(default_factory=dict)
    identity: Mapping[str, str] = field(default_factory=dict)  # "fw", "hw"


def _parse(struct_type: Any, data: bytes) -> Any:
    parsed = struct_type.from_bytes(data)
    parsed._read()
    return parsed


def decode(model: Model, frame: bytes) -> Ack | Reply | None:
    """None for anything the model's notify type does not accept."""
    if len(frame) != FRAME_SIZE or xor_checksum(frame[:-1]) != frame[-1]:
        return None
    try:
        notify = _parse(schema_root(model.schema).Notify, frame)
    except KaitaiStructError, EOFError, UnicodeDecodeError, ValueError:
        return None
    body = notify.body
    if notify.header != 0xAA:
        return Ack(("ack", notify.header, body.opcode), bool(body.is_success))
    domain, data = body.domain.name, body.body
    match domain:
        case "power":
            return Reply((domain, 0), {"power": bool(data.is_on)})
        case "brightness":
            return Reply((domain, 0), {"brightness": data.percent})
        case "colour_mode":
            return Reply((domain, 0), {"mode": _mode(data)})
        case "firmware":
            return Reply((domain, 0), identity={"fw": data.text})
        case "hardware":
            return Reply((domain, 0), identity={"hw": data.text})
        case "segments":
            first = (data.group - 1) * model.status.segment_group_size + 1
            fields: dict[FieldKey, object] = {}
            for n, record in enumerate(data.segments, first):
                fields["level", n] = record.brightness
                fields["colour", n] = (record.colour.red, record.colour.green, record.colour.blue)
            return Reply((domain, data.group), fields)
    return Reply((domain, 0))


def _mode(data: Any) -> tuple[str, int | None]:
    name = getattr(data.mode, "name", str(data.mode))
    inner = data.mode_body
    value = {"static": "kelvin", "scene": "scene_id", "diy": "code", "music": "mode_id"}.get(name)
    raw = getattr(inner, value) if value else None
    return name, None if raw is None else int(getattr(raw, "value", raw))


def reply_keys(model: Model, frames: list[bytes]) -> list[ReplyKey | None]:
    """The reply each frame should draw, matching `decode`; upload data frames draw none."""
    root = schema_root(model.schema)
    keys: list[ReplyKey | None] = []
    upload: list[bytes] = []
    for frame in frames:
        write = _parse(root.Write, frame)
        key: ReplyKey | None = None
        if write.header == A3_PREFIX:
            upload.append(frame)
            if frame[1] == 0xFF:
                key = ("ack", A3_PREFIX, _parse(root.UploadBody, reassemble_a3(upload)).subtype)
                upload = []
        elif write.header == 0xAA:
            query = write.body
            key = (query.domain.name, getattr(query.body, "group", 0))
        else:
            key = ("ack", write.header, int(write.body.opcode.value))
        keys.append(key)
    return keys
