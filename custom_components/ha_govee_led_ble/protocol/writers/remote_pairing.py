"""Writer for the commands about a lamp's own handheld remote."""

from typing import Any

from .. import load_generated_class
from ..frame import child, serialize_frame
from . import standard_queries

Remote = load_generated_class("remote_pairing", "RemotePairing")
_PADDING = 16


def _frame(opcode: Any, body_type: Any) -> tuple[Any, Any]:
    root = Remote()
    root.opcode = opcode
    root.body = child(body_type, root)
    return root, root.body


def query() -> bytes:
    """Whether a remote is paired."""
    return standard_queries.query("remote_pairing")


def pair(start: bool) -> bytes:
    """Start a pairing, or forget the paired remote."""
    root, body = _frame(Remote.CommandOp.pair, Remote.PairCmd)
    body.start, body.padding = int(start), [0] * _PADDING
    return serialize_frame(root)


def leave() -> bytes:
    """End a pairing nobody completed."""
    root, body = _frame(Remote.CommandOp.leave, Remote.LeaveCmd)
    body.padding = [0] * (_PADDING + 1)
    return serialize_frame(root)
