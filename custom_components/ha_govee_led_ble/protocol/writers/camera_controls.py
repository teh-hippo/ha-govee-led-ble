"""Writer for the camera control commands: strip direction, camera position and gradient."""

from .. import load_generated_class
from ..frame import child, serialize_frame
from ..transport import COMMAND_PREFIX

Camera = load_generated_class("camera_controls", "CameraControls")
_TAIL = 16  # zero bytes after the value, up to the checksum


def control(register: str, value: int) -> bytes:
    """Write one control by its register's name in the block's opcode enum."""
    root = Camera()
    root.header = bytes((COMMAND_PREFIX,))
    root.opcode = Camera.CommandOp[register]
    root.body = child(Camera.ControlValue, root)
    root.body.value = value
    root.body.unknown_tail = bytes(_TAIL)
    return serialize_frame(root)
