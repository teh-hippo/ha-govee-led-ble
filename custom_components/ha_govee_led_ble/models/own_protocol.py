"""Commands and replies a lamp handles itself where the shared behaviour does not fit."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .product import Resolved


@dataclass(frozen=True, slots=True)
class OwnProtocol:
    """Commands are keyed by the request's class name and replace the shared ones.
    Replies are keyed by domain or report name and add to, or correct, what shared code read."""

    commands: Mapping[str, Callable[[Resolved, Any], list[bytes]]] = field(default_factory=dict)
    replies: Mapping[str, Callable[[Resolved, Any], Mapping[Any, object]]] = field(default_factory=dict)
