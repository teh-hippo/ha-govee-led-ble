"""Which way the strip was installed, chosen from four diagrams."""

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from ...protocol.frame import child, schema_root, serialize_frame
from ..own_protocol import OwnProtocol
from ..product import Setting
from ..vocab import Register, SelectSpec

if TYPE_CHECKING:
    from ..product import Resolved

_READ = "installation_direction"
_TAIL = 15  # zero bytes after the value, up to the checksum
_QUERY_ZEROS = 16
_DIAGRAMS = tuple((f"diagram_{number}", number - 1) for number in (1, 2, 3, 4))


def _start(kind: str, body_type: str) -> tuple[Any, Any]:
    wire = schema_root("h605c")
    root = wire.Write()
    root.header = getattr(schema_root("framing").Prefix, kind)
    root.body = child(getattr(wire, body_type), root)
    return root, root.body


def _write(value: int) -> bytes:
    root, command = _start("command", "CommandWrite")
    command.opcode = schema_root("h605c").CommandOp.installation_direction
    command.body = body = child(schema_root("h605c").InstallationDirection, command)
    body.value, body.unknown_tail = value, bytes(_TAIL)
    return serialize_frame(root)


def _query() -> bytes:
    root, query = _start("query", "StatusQuery")
    query.domain = schema_root("standard_queries").Domain.installation_direction
    query.body = child(schema_root("h605c").InstallationDirectionQuery, query)
    query.body.zeros = [0] * _QUERY_ZEROS
    return serialize_frame(root)


def _reported(_m: Resolved, data: Any) -> Mapping[Any, object]:
    return {Register.STRIP_DIRECTION: data.value}


SETTING = Setting(
    "strip_direction",
    writer=_write,
    spec=SelectSpec(
        Register.STRIP_DIRECTION,
        _DIAGRAMS,
        title="strip_direction",
        enabled_default=False,
        reported_in=_READ,
        visible_default=True,
    ),
    recover=True,
    readable=True,
    trusts_ack=False,
    ack_each=False,
    required=False,
)

OWN = OwnProtocol(queries={_READ: _query}, replies={_READ: _reported})
