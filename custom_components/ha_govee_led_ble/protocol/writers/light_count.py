"""Direct cuttable-strip light-count calibration writers."""

from .. import load_generated_class
from ..frame import child, serialize_frame
from ..transport import BODY_SIZE, COMMAND_PREFIX

LightCount = load_generated_class("light_count", "LightCount")
_OPCODE = b"\x46"
_CHANNEL = b"\x00"
_ZERO_TAIL = BODY_SIZE - 1
_LOCATE_TAIL = BODY_SIZE - 4


def _frame(action: int, count: int | None = None) -> bytes:
    root = LightCount()
    root.header, root.opcode = bytes((COMMAND_PREFIX,)), _OPCODE
    op = child(LightCount.Operation, root)
    op.action = LightCount.Action(action)
    if count is None:
        payload = child(LightCount.ZeroBody, op)
        payload.zeros = [0] * _ZERO_TAIL
    else:
        payload = child(LightCount.LocateBody, op)
        payload.channel = _CHANNEL
        payload.count = count
        payload.zeros = [0] * _LOCATE_TAIL
    op.payload = payload
    root.body = op
    return serialize_frame(root)


def direct_calibration(count: int) -> list[bytes]:
    return [
        _frame(LightCount.Action.start),
        _frame(LightCount.Action.locate, count),
        _frame(LightCount.Action.confirm),
    ]


def direct_cancel() -> bytes:
    return _frame(LightCount.Action.cancel)
