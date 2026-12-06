"""Three-state power-on setting writer."""

from .. import load_generated_class
from ..frame import child, serialize_frame
from .bulk_status import Bulk

PowerOn = load_generated_class("power_on", "PowerOn")
_TAIL = 15


def setting(value: int) -> bytes:
    root = PowerOn()
    root.header, root.opcode = b"\x33", b"\x41"
    root.body = child(PowerOn.Setting, root)
    root.body.selector = b"\x02"
    root.body.state = Bulk.PowerOnState(value)
    root.body.unknown_tail = bytes(_TAIL)
    return serialize_frame(root)
