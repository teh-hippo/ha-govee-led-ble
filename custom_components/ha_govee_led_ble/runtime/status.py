"""Decode notifications with the model's own schema into normalised fields, and key replies to writes."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from kaitaistruct import KaitaiStructError

from ..models.vocab import Model
from ..protocol.frame import parse, schema_root
from ..protocol.transport import A3_PREFIX, FRAME_SIZE, QUERY_PREFIX, uploads, xor_checksum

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
    identity: Mapping[str, str] = field(default_factory=dict)  # "firmware", "hardware"


def decode(model: Model, frame: bytes) -> Ack | Reply | None:
    """None for anything the model's notify type does not accept."""
    if len(frame) != FRAME_SIZE or xor_checksum(frame[:-1]) != frame[-1]:
        return None
    try:
        notify = parse(schema_root(model.schema).Notify, frame)
    except KaitaiStructError, EOFError, UnicodeDecodeError, ValueError:
        return None
    body = notify.body
    if notify.header != QUERY_PREFIX:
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
            return Reply((domain, 0), identity={"firmware": data.text})
        case "hardware":
            return Reply((domain, 0), identity={"hardware": data.text})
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
    ends = {end: parse(root.UploadBody, envelope).subtype for end, envelope in uploads(frames)}
    keys: list[ReplyKey | None] = []
    for position, frame in enumerate(frames):
        write = parse(root.Write, frame)
        key: ReplyKey | None = None
        if write.header == A3_PREFIX:
            key = ("ack", A3_PREFIX, ends[position]) if position in ends else None
        elif write.header == QUERY_PREFIX:
            query = write.body
            key = (query.domain.name, getattr(query.body, "group", 0))
        else:
            key = ("ack", write.header, int(write.body.opcode.value))
        keys.append(key)
    return keys
