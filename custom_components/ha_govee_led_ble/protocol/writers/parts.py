"""Writer for the part enable command."""

from .. import load_generated_class
from ..frame import child, serialize_frame
from ..transport import COMMAND_PREFIX

Parts = load_generated_class("parts", "Parts")
_TAIL = 15  # zero bytes after the flag, up to the checksum


def enable(part: int, enabled: bool) -> bytes:
    root = Parts()
    root.header = bytes((COMMAND_PREFIX,))
    root.opcode = Parts.CommandOp.part_enable
    root.body = child(Parts.Enable, root)
    root.body.part, root.body.enabled, root.body.unknown_tail = part, int(enabled), bytes(_TAIL)
    return serialize_frame(root)
