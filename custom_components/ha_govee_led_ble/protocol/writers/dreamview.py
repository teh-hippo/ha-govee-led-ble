"""Writer for the DreamView commands."""

from .. import load_generated_class
from ..frame import child, serialize_frame
from ..transport import COMMAND_PREFIX

Dreamview = load_generated_class("dreamview", "Dreamview")
_TAIL = 16  # zero bytes after the value, up to the checksum


def switch(enabled: bool) -> bytes:
    root = Dreamview()
    root.header = bytes((COMMAND_PREFIX,))
    root.command = Dreamview.Command.switch
    root.body = child(Dreamview.Flag, root)
    root.body.value = int(enabled)
    root.body.unknown_tail = bytes(_TAIL)
    return serialize_frame(root)
