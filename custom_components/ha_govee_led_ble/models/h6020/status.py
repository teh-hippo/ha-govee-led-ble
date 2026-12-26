"""The lamp's combined read, and the speaker and touch switches that it and the speaker report carry."""

from collections.abc import Mapping
from functools import partial
from typing import TYPE_CHECKING, Any

from ...protocol.frame import child, schema_root, serialize_frame
from ...protocol.writers import standard_commands
from ..actions import Action
from ..own_protocol import OwnProtocol
from ..part_status import packed_switches
from ..product import Operation
from ..status import Read

if TYPE_CHECKING:
    from ..product import Resolved

_WIRE = schema_root("h6020")
_SWITCH_PADDING = 15
DISCONNECT_SPEAKER = Action(
    "disconnect_speaker", partial(standard_commands.signal, "disconnect_speaker"), offered=False
)


def _switch(numbers: tuple[int, ...], value: int) -> list[bytes]:
    """Turning one on may turn on another with it."""
    commands = schema_root("standard_commands")
    frames = []
    for number in numbers if value else numbers[:1]:
        root = _WIRE.Write()
        root.header = schema_root("framing").Prefix.command
        root.body = child(_WIRE.CommandWrite, root)
        root.body.opcode = commands.CommandOp.strip_direction
        root.body.body = body = child(_WIRE.SwitchCmd, root.body)
        body.selector, body.value, body.padding = number, value, [0] * _SWITCH_PADDING
        frames.append(serialize_frame(root))
    return frames


SWITCHES = {
    name: Operation(name, writer=partial(_switch, numbers))
    for name, numbers in {
        "bluetooth_speaker": (6, 2),
        "speaker_pairing": (2,),
        "pairing_sound": (3,),
        "pairing_effect": (4,),
        "energy_saving": (7,),
        "indicator_light": (8,),
        "touch_key": (10,),
        "touch_wake": (11,),
    }.items()
}


def combined_query() -> bytes:
    root = _WIRE.TouchKeyQuery()
    root.body = child(_WIRE.TouchKeyQueryBody, root)
    return serialize_frame(root)


def _switches(m: Resolved, status: Any) -> Mapping[Any, object]:
    values = {name: getattr(status, name, None) for name in SWITCHES if name in m.registers}
    return {name: int(value) for name, value in values.items() if value is not None}


def _speaker(m: Resolved, detail: Any) -> Mapping[Any, object]:
    return _switches(m, detail.body) if getattr(detail.kind, "name", None) == "speaker_status" else {}


OWN_PROTOCOL = OwnProtocol(
    queries=dict.fromkeys((Read.BULK_STATUS, Read.TOUCH_KEY), combined_query),
    replies={"touch_key": lambda m, status: {**packed_switches(m, status), **_switches(m, status)}, "detail": _speaker},
)
