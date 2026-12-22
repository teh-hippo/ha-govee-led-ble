"""What a light sent that its model does not describe, by kind of message and never by content."""

from dataclasses import dataclass

from ..models.vocab import Model
from ..protocol.frame import parse_partly, schema_root
from ..protocol.transport import FRAME_SIZE, QUERY_PREFIX, REPORT_PREFIX, xor_checksum

MODE_REPLY = bytes((QUERY_PREFIX, schema_root("standard_queries").Domain.colour_mode))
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
    return f"{_KINDS.get(frame[0], f'message 0x{frame[0]:02x}')} 0x{frame[1]:02x}"


def _mode(number: int) -> str:
    return f"mode 0x{number:02x}"


def explain(model: Model, frame: bytes) -> Unexpected | None:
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
        return Unexpected(kind(frame), getattr(error, "src_path", None) or type(error).__name__, reportable=True)
    mode = getattr(detail, "mode", None)
    if mode is None:
        return None
    if isinstance(getattr(detail, "mode_body", None), bytes):
        return Unexpected(_mode(int(mode)), "not described", reportable=True)
    return None


class UnexpectedMessages:
    """Counts what a light sent unexpectedly since setup.  Reading the same message later clears it."""

    def __init__(self) -> None:
        self.seen: dict[Unexpected, Seen] = {}

    def add(self, found: Unexpected, connection: int) -> None:
        if (seen := self.seen.get(found)) is not None:
            seen.last_connection, seen.count = connection, seen.count + 1
        elif len(self.seen) < _LIMIT:
            self.seen[found] = Seen(connection, connection)

    def clear(self, frame: bytes) -> None:
        read = {kind(frame), _mode(frame[2])} if frame.startswith(MODE_REPLY) else {kind(frame)}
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
