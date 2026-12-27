"""What a light sent that its model does not describe, by kind of message and never by content."""

from dataclasses import dataclass
from typing import Any

from ..models.product import Resolved
from ..protocol.frame import parse_partly, schema_root
from ..protocol.transport import FRAME_SIZE, QUERY_PREFIX, REPORT_PREFIX, xor_checksum

_MODE = schema_root("standard_queries").Domain.colour_mode
MODE_REPLY = bytes((QUERY_PREFIX, _MODE))
_DAY_SYNC = schema_root("standard_status").ColourMode.day_sync.name
_LIMIT = 32
_KINDS = {QUERY_PREFIX: "reply", REPORT_PREFIX: "report"}


@dataclass(frozen=True)
class Unexpected:
    message: str
    reason: str
    reportable: bool = False  # the lamp did something this model should cover


@dataclass
class Seen:
    first_connection: int
    last_connection: int
    count: int = 1


def kind(frame: bytes) -> str:
    """What a frame is about: a mode reply is about that mode, so another mode never stands in for it."""
    if frame.startswith(MODE_REPLY):
        return _mode(frame[2])
    return f"{_KINDS.get(frame[0], f'message 0x{frame[0]:02x}')} 0x{frame[1]:02x}"


def _mode(number: int) -> str:
    return f"mode 0x{number:02x}"


def explain(model: Resolved, frame: bytes) -> Unexpected | None:
    """Why a frame could not be read, or could only be read in part."""
    if len(frame) != FRAME_SIZE or xor_checksum(frame[:-1]) != frame[-1]:
        return Unexpected("frame", "corrupt")
    notify, error = parse_partly(
        schema_root(model.schema).Notify, frame, model.segments, model.status.segment_group_size
    )
    detail = getattr(getattr(notify, "body", None), "body", None)
    if error is not None:
        if detail is None:  # a kind of message the model leaves alone, such as a timer
            return Unexpected(kind(frame), "not described")
        return Unexpected(kind(frame), _reason(error), reportable=True)
    if hasattr(detail, "mode_body") and getattr(detail, "selector", None) in model.status.unused_modes:
        return Unexpected(kind(frame), "not described", reportable=True)
    if _is_opaque_mode(detail):
        return Unexpected(kind(frame), "not described", reportable=True)
    return None


def _is_opaque_mode(body: Any) -> bool:
    if getattr(getattr(body, "mode", None), "name", None) == _DAY_SYNC:  # carries nothing to read
        return False
    return hasattr(body, "mode") and isinstance(getattr(body, "mode_body", None), bytes)


def _records(data: bytes) -> list[tuple[int, bytes]]:
    """The numbered records of a combined reply."""
    records = []
    while len(data) > 1:
        end = 2 + data[1]
        records.append((data[0], data[2:end]))
        data = data[end:]
    return records


def without_mode_record(data: bytes) -> bytes | None:
    """A combined reply less its one mode record; None without exactly one."""
    records = _records(data)
    rest = [(number, body) for number, body in records if number != _MODE or not body]
    if len(rest) != len(records) - 1:
        return None
    return b"".join(bytes((number, len(body))) + body for number, body in rest)


def _record(number: int, body: bytes) -> str:
    return _mode(body[0]) if number == _MODE and body else f"record 0x{number:02x}"


def combined_kinds(data: bytes) -> set[str]:
    return {_record(*record) for record in _records(data)}


def explain_combined(model: Resolved, data: bytes) -> Unexpected | None:
    """As `explain`, for the records of a combined reply."""
    payload_type = getattr(schema_root(model.schema), "BulkPayload", None)
    if payload_type is None:
        return None
    payload, error = parse_partly(payload_type, data, model.segments, model.status.segment_group_size)
    records = _records(data)
    if error is not None:
        name = _record(*records[len(payload.records) - 1]) if 0 < len(payload.records) <= len(records) else "record"
        return Unexpected(name, _reason(error), reportable=True)
    for record, raw in zip(payload.records, records, strict=False):
        if _is_opaque_mode(record.body):
            return Unexpected(_record(*raw), "not described", reportable=True)
    return None


def _reason(error: Exception) -> str:
    return getattr(error, "src_path", None) or type(error).__name__


class UnexpectedMessages:
    """Counts what a light sent unexpectedly since setup.  Reading the same message later clears it."""

    def __init__(self) -> None:
        self.seen: dict[Unexpected, Seen] = {}

    def note(
        self, model: Resolved, frame: bytes, combined: bytes, connection: int, *, decoded: bool
    ) -> Unexpected | None:
        """Sort what just arrived; `combined` is the whole combined reply a frame completed."""
        if combined:
            found = explain_combined(model, combined)
        else:  # a mode can be read by name while the rest of it is not
            found = explain(model, frame) if not decoded or frame.startswith(MODE_REPLY) else None
        if found is not None:
            self.add(found, connection)
        elif decoded:
            self.clear(combined_kinds(combined) if combined else {kind(frame)})
        return found

    def add(self, found: Unexpected, connection: int) -> None:
        if (seen := self.seen.get(found)) is not None:
            seen.last_connection, seen.count = connection, seen.count + 1
        elif len(self.seen) < _LIMIT:
            self.seen[found] = Seen(connection, connection)

    def clear(self, read: set[str]) -> None:
        for found in [found for found in self.seen if found.message in read]:
            del self.seen[found]

    @property
    def reportable(self) -> frozenset[Unexpected]:
        """What the model should cover, seen on more than one connection so that one bad moment does not count."""
        return frozenset(
            found
            for found, seen in self.seen.items()
            if found.reportable and seen.first_connection != seen.last_connection
        )
