"""The colour and brightness of the lit logo, or the lamp's own choice."""

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from ...protocol.converters import PERCENT_MAX
from ...protocol.frame import child, rgb_node, schema_root, serialize_frame
from ..own_protocol import OwnProtocol

if TYPE_CHECKING:
    from ..product import Resolved

_BODY_SIZE = 17
_CUSTOM_SIZE = 5  # the custom flag, brightness and colour


def _set(_m: Resolved, request: Any) -> list[bytes]:
    colour, brightness = request.colour, request.brightness
    if (colour is None) != (brightness is None):
        raise ValueError("custom logo requires both colour and brightness")
    if brightness is not None and (type(brightness) is not int or not 1 <= brightness <= PERCENT_MAX):
        raise ValueError("logo brightness must be between 1 and 100")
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
    return {"logo": (colour, data.brightness) if data.custom else "auto"}


OWN = OwnProtocol(commands={"SetLogo": _set}, replies={"logo": _reported})
