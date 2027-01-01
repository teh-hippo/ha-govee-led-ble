"""The lit logo, with a chosen colour and brightness or the lamp's own, and the power of the two bars."""

from collections.abc import Mapping
from functools import partial
from typing import TYPE_CHECKING, Any

from ...protocol.converters import PERCENT_MAX
from ...protocol.frame import child, rgb_node, schema_root, serialize_frame
from ...protocol.writers import parts, standard_queries
from ..editing import RefusedValueError
from ..own_protocol import OwnProtocol, OwnSetting
from ..painting import Sent
from ..put_back import Look
from ..vocab import ACK, SensorSpec

if TYPE_CHECKING:
    from ..product import Resolved

_BODY_SIZE = 17
_MIN_BRIGHTNESS = 1  # a chosen logo colour is lit
_CUSTOM_SIZE = 5  # the custom flag, brightness and colour


_AUTO, _CUSTOM = "auto", "custom"
BAR_POWER = "bar_power"
_FIRST_BAR, _SECOND_BAR = 0, 1


def _set(_m: Resolved, values: Mapping[str, Any]) -> list[bytes]:
    colour, brightness = values["colour"], values["brightness"]
    if (colour is None) != (brightness is None):
        raise ValueError("custom logo requires both colour and brightness")
    if brightness is not None and (type(brightness) is not int or not _MIN_BRIGHTNESS <= brightness <= PERCENT_MAX):
        raise RefusedValueError(f"logo brightness must be between {_MIN_BRIGHTNESS} and {PERCENT_MAX}")
    wire = schema_root("h6042")
    root = wire.Write()
    root.header = schema_root("framing").Prefix.command
    root.body = child(wire.CommandWrite, root)
    root.body.opcode = wire.CommandOp.logo
    root.body.body = body = child(wire.LogoCmd, root.body)
    body.custom = int(colour is not None)
    if colour is not None:
        body.brightness, body.colour = brightness, rgb_node(body, colour)
    body.zeros = [0] * (_BODY_SIZE - (_CUSTOM_SIZE if body.custom else 1))
    return [serialize_frame(root)]


def _reported(_m: Resolved, data: Any) -> Mapping[Any, object]:
    colour = (data.colour.red, data.colour.green, data.colour.blue)
    return {"logo": (colour, data.brightness) if data.custom else _AUTO}


def _power(_m: Resolved, data: Any) -> Mapping[Any, object]:
    return {
        "power": data.is_on == 1,
        ("part", _FIRST_BAR): data.first_bar == 1,
        ("part", _SECOND_BAR): data.second_bar == 1,
    }


def put_back_bars(_m: Resolved, look: Look) -> Sent:
    """A message for each bar whose switch is known, the first bar first."""
    known = {("part", bar): on for bar in (_FIRST_BAR, _SECOND_BAR) if type(on := look.held.get(("part", bar))) is bool}
    return Sent(tuple(parts.indexed_enable(bar, on) for (_name, bar), on in known.items()), known, None)


def _shows(_m: Resolved, values: Mapping[str, Any]) -> Mapping[Any, object]:
    colour = values["colour"]
    return {"logo": _AUTO if colour is None else (colour, values["brightness"])}


def _state(value: object) -> str | None:
    return _CUSTOM if isinstance(value, tuple) else _AUTO if value == _AUTO else None


def _attributes(value: object) -> Mapping[str, object] | None:
    return {"rgb_color": value[0], "brightness_pct": value[1]} if isinstance(value, tuple) else None


OWN = OwnProtocol(
    settings={
        "logo": OwnSetting(
            _set,
            _shows,
            spec=SensorSpec("logo", (_AUTO, _CUSTOM), state=_state, attributes=_attributes, enabled_default=True),
            confirm=ACK,
        )
    },
    queries={BAR_POWER: partial(standard_queries.query, "indexed_parts")},
    replies={"logo": _reported, "indexed_parts": _power},
)
