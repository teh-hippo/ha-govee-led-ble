"""Commands and replies a lamp handles itself where the shared behaviour does not fit."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from .status import ReadName

if TYPE_CHECKING:
    from .product import Resolved
    from .vocab import ControlSpec, SensorSpec


@dataclass(frozen=True, slots=True)
class Recall:
    """What stands in for a value the request leaves out: the last one the lamp reported or accepted, under the
    name its replies give it."""

    omitted: str
    field: str
    default: int


@dataclass(frozen=True, slots=True)
class OwnSetting:
    """A setting only this lamp has.  Its request carries values by name, and what they mean is the lamp's."""

    write: Callable[[Resolved, Mapping[str, Any]], list[bytes]]
    shows: Callable[[Resolved, Mapping[str, Any]], Mapping[Any, object]]  # what replies then report
    confirm: ReadName = field(kw_only=True)  # the read that shows it, or "ack": the lamp accepting it
    recall: Recall | None = None
    spec: ControlSpec | None = None  # its control, where the setting shares a control's name


@dataclass(frozen=True, slots=True)
class BulkReply:
    """An answer of the lamp's own that arrives over several frames."""

    read: ReadName
    decode: Callable[[bytes], Mapping[Any, object]]


@dataclass(frozen=True, slots=True)
class OwnProtocol:
    """Commands are keyed by the request's class name and replace the shared ones.
    Queries replace the shared request for a read.  Reads asked the same way as `BULK_STATUS` share its answer.
    Replies are keyed by domain or report name and add to, or correct, what shared code read.
    `sensors` are states its replies report, by control name.
    `bulk_replies` are keyed by the command asked for.
    `gathered` reads what several records of one combined reply carry between them."""

    settings: Mapping[str, OwnSetting] = field(default_factory=dict)
    sensors: Mapping[str, SensorSpec] = field(default_factory=dict)
    commands: Mapping[str, Callable[[Resolved, Any], list[bytes]]] = field(default_factory=dict)
    queries: Mapping[ReadName, Callable[[], bytes]] = field(default_factory=dict)
    replies: Mapping[str, Callable[[Resolved, Any], Mapping[Any, object]]] = field(default_factory=dict)
    gathered: Callable[[Resolved, Sequence[Any]], Mapping[Any, object]] | None = None
    bulk_replies: Mapping[int, BulkReply] = field(default_factory=dict)
