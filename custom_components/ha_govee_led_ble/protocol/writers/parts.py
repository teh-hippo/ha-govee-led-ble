"""Writer for the part enable command."""

from enum import IntEnum

from .. import load_generated_class
from ..frame import child, serialize_frame

Parts = load_generated_class("parts", "Parts")
PartInfo = load_generated_class("part_info", "PartInfo")
_TAIL = 15  # zero bytes after the flag, up to the checksum


def device_info() -> bytes:
    root = PartInfo()
    root.padding = bytes(16)
    return serialize_frame(root)


def enable(part: int, enabled: bool) -> bytes:
    return _enable(Parts.CommandOp.part_enable, part, enabled)


def indexed_enable(part: int, enabled: bool) -> bytes:
    """Switch just the addressed part using the 0x36 command."""
    return _enable(Parts.CommandOp.indexed_enable, part, enabled)


def _enable(opcode: IntEnum, part: int, enabled: bool) -> bytes:
    root = Parts()
    root.opcode = opcode
    root.body = child(Parts.Enable, root)
    root.body.part, root.body.enabled, root.body.unknown_tail = part, int(enabled), bytes(_TAIL)
    return serialize_frame(root)


def combined(mask: int) -> bytes:
    root = Parts()
    root.opcode = Parts.CommandOp.combined_enable
    root.body = child(Parts.Combined, root)
    root.body.mask, root.body.unknown_tail = mask, bytes(_TAIL + 1)
    return serialize_frame(root)


def swap() -> bytes:
    root = Parts()
    root.opcode = Parts.CommandOp.swap
    root.body = child(Parts.Empty, root)
    root.body.unknown_tail = bytes(_TAIL + 2)
    return serialize_frame(root)
