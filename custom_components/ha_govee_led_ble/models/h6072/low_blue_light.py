"""The low-blue-light setting: its level travels in the blue channel."""

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from ...protocol.converters import PERCENT_MAX
from ...protocol.frame import child, schema_root, serialize_frame
from ..own_protocol import OwnProtocol, OwnSetting, Recall
from ..status import Read
from ..vocab import LevelSwitchSpec

if TYPE_CHECKING:
    from ..product import Resolved

_QUERY_ZEROS = 16
_NAME, _ENABLED, _LEVEL = "low_blue_light", "low_blue_light_enabled", "low_blue_light_level"


def _start(kind: str, body_type: str) -> tuple[Any, Any]:
    wire = schema_root("h6072")
    root = wire.Write()
    root.header = getattr(schema_root("framing").Prefix, kind)
    root.body = child(getattr(wire, body_type), root)
    return root, root.body


def _set(_m: Resolved, values: Mapping[str, Any]) -> list[bytes]:
    enabled, chosen = values["enabled"], "level" in values
    level = values["level"] if chosen else values.get(_LEVEL, PERCENT_MAX)
    if type(enabled) is not bool or type(level) is not int:
        raise ValueError("invalid low-blue-light setting")
    if not (1 if chosen else 0) <= level <= PERCENT_MAX:  # the lamp may report zero, but nobody may choose it
        raise ValueError("invalid low-blue-light setting")
    root, command = _start("command", "CommandWrite")
    command.opcode = schema_root("standard_commands").CommandOp.low_blue_light
    command.body = body = child(schema_root("h6072").SetBody, command)
    body.enabled = int(enabled)
    body.red, body.green, body.blue = PERCENT_MAX, PERCENT_MAX, level
    return [serialize_frame(root)]


def _query() -> bytes:
    root, query = _start("query", "StatusQuery")
    query.domain = schema_root("standard_queries").Domain.low_blue_light
    query.body = child(schema_root("h6072").QueryBody, query)
    query.body.zeros = [0] * _QUERY_ZEROS
    return serialize_frame(root)


def _reported(_m: Resolved, data: Any) -> Mapping[Any, object]:
    return {_ENABLED: data.enabled == 1, _LEVEL: data.blue}


def _shows(_m: Resolved, values: Mapping[str, Any]) -> Mapping[Any, object]:
    return {_ENABLED: values["enabled"], **({_LEVEL: values["level"]} if "level" in values else {})}


OWN = OwnProtocol(
    settings={
        _NAME: OwnSetting(
            _set,
            _shows,
            recall=Recall("level", _LEVEL, PERCENT_MAX),
            spec=LevelSwitchSpec(Read.LOW_BLUE_LIGHT, _ENABLED, _LEVEL, (1, PERCENT_MAX)),
        )
    },
    queries={Read.LOW_BLUE_LIGHT: _query},
    replies={_NAME: _reported},
)
