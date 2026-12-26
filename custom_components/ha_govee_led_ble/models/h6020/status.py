"""The lamp's combined read, and the speaker and touch switches that it and the speaker report carry."""

from collections.abc import Mapping
from functools import partial
from typing import TYPE_CHECKING, Any

from ...protocol.frame import child, schema_root, serialize_frame
from ...protocol.writers import standard_commands
from ..actions import Action
from ..own_protocol import OwnProtocol
from ..part_status import packed_switches
from ..status import Read

if TYPE_CHECKING:
    from ..product import Resolved

_WIRE = schema_root("h6020")
DISCONNECT_SPEAKER = Action(
    "disconnect_speaker", partial(standard_commands.signal, "disconnect_speaker"), offered=False
)


def combined_query() -> bytes:
    root = _WIRE.TouchKeyQuery()
    root.body = child(_WIRE.TouchKeyQueryBody, root)
    return serialize_frame(root)


def _switches(m: Resolved, status: Any) -> Mapping[Any, object]:
    names = [str(route.arguments[0]) for route in m.setting_operations if route.name == "device_switch"]
    values = {name: getattr(status, name, None) for name in names}
    return {name: int(value) for name, value in values.items() if value is not None}


def _speaker(m: Resolved, detail: Any) -> Mapping[Any, object]:
    return _switches(m, detail.body) if getattr(detail.kind, "name", None) == "speaker_status" else {}


OWN_PROTOCOL = OwnProtocol(
    queries=dict.fromkeys((Read.BULK_STATUS, Read.TOUCH_KEY), combined_query),
    replies={"touch_key": lambda m, status: {**packed_switches(m, status), **_switches(m, status)}, "detail": _speaker},
)
