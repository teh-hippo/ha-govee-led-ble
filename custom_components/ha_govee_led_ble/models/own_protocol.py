"""Commands and replies a lamp handles itself where the shared behaviour does not fit."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from .status import Read

if TYPE_CHECKING:
    from .product import Resolved


@dataclass(frozen=True, slots=True)
class OwnProtocol:
    """Commands are keyed by the request's class name and replace the shared ones.
    Queries replace the shared request for a read.  Reads asked the same way as `BULK_STATUS` share its answer.
    Replies are keyed by domain or report name and add to, or correct, what shared code read.
    `gathered` reads what several records of one combined reply carry between them."""

    commands: Mapping[str, Callable[[Resolved, Any], list[bytes]]] = field(default_factory=dict)
    queries: Mapping[Read, Callable[[], bytes]] = field(default_factory=dict)
    replies: Mapping[str, Callable[[Resolved, Any], Mapping[Any, object]]] = field(default_factory=dict)
    gathered: Callable[[Resolved, Sequence[Any]], Mapping[Any, object]] | None = None
