"""The low-blue-light setting: its level travels in the blue channel."""

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from ...protocol.converters import PERCENT_MAX
from ...protocol.frame import child, schema_root, serialize_frame
from ..own_protocol import OwnProtocol
from ..status import Read

if TYPE_CHECKING:
    from ..product import Resolved

_QUERY_ZEROS = 16


def _start(kind: str, body_type: str) -> tuple[Any, Any]:
    wire = schema_root("h6072")
    root = wire.Write()
    root.header = getattr(schema_root("framing").Prefix, kind)
    root.body = child(getattr(wire, body_type), root)
    return root, root.body


def _set(_m: Resolved, request: Any) -> list[bytes]:
    level = PERCENT_MAX if request.level is None else request.level
    if type(request.enabled) is not bool or type(level) is not int:
        raise ValueError("invalid low-blue-light setting")
    if not (0 if request.reported else 1) <= level <= PERCENT_MAX:
        raise ValueError("invalid low-blue-light setting")
    root, command = _start("command", "CommandWrite")
    command.opcode = schema_root("standard_commands").CommandOp.low_blue_light
    command.body = body = child(schema_root("h6072").SetBody, command)
    body.enabled = int(request.enabled)
    body.red, body.green, body.blue = PERCENT_MAX, PERCENT_MAX, level
    return [serialize_frame(root)]


def _query() -> bytes:
    root, query = _start("query", "StatusQuery")
    query.domain = schema_root("standard_queries").Domain.low_blue_light
    query.body = child(schema_root("h6072").QueryBody, query)
    query.body.zeros = [0] * _QUERY_ZEROS
    return serialize_frame(root)


def _reported(_m: Resolved, data: Any) -> Mapping[Any, object]:
    return {"low_blue_light_enabled": data.enabled == 1, "low_blue_light_level": data.blue}


OWN = OwnProtocol(
    commands={"SetLowBlueLight": _set}, queries={Read.LOW_BLUE_LIGHT: _query}, replies={"low_blue_light": _reported}
)
