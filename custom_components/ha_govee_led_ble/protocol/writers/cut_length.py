"""Tell a cuttable strip its length: a whole-metre length directly, or any shorter one by locating its last light."""

from dataclasses import dataclass

from .. import load_generated_class
from ..frame import child, serialize_frame
from ..transport import BODY_SIZE

CutLength = load_generated_class("cut_length", "CutLength")
_ACTION_SIZE = 1
_LENGTH_SIZE = 3  # the channel or list size, then the count
_CHANNEL_0 = bytes((0,))
_ONE_LENGTH = bytes((1,))


def _frame(form: CutLength.Form, action: CutLength.Action, count: int | None = None) -> bytes:
    root = CutLength()
    root.opcode = form
    listed = form == CutLength.Form.listed
    op = child(CutLength.Operation, root, listed)
    op.action = action
    if count is None:
        payload = child(CutLength.ZeroBody, op)
        payload.zeros = [0] * (BODY_SIZE - _ACTION_SIZE)
    else:
        if action == CutLength.Action.locate:
            payload = child(CutLength.LocateBody, op)
        elif listed:
            payload = child(CutLength.LengthBody, op, listed)
            payload.lengths = _ONE_LENGTH
        else:
            payload = child(CutLength.LengthBody, op, listed)
            payload.channel = _CHANNEL_0
        payload.count = count
        payload.zeros = [0] * (BODY_SIZE - _ACTION_SIZE - _LENGTH_SIZE)
    op.payload = payload
    root.body = op
    return serialize_frame(root)


@dataclass(frozen=True, slots=True)
class Calibrate:
    form: CutLength.Form
    whole_metres: range

    def __call__(self, count: int) -> list[bytes]:
        if count in self.whole_metres:
            return [_frame(self.form, CutLength.Action.whole_metres, count)]
        metres = next(length for length in self.whole_metres if length >= count)
        return [
            _frame(self.form, CutLength.Action.within_metres, metres),
            _frame(self.form, CutLength.Action.start),
            _frame(self.form, CutLength.Action.locate, count),
            _frame(self.form, CutLength.Action.confirm),
        ]


@dataclass(frozen=True, slots=True)
class Cancel:
    form: CutLength.Form

    def __call__(self) -> bytes:
        return _frame(self.form, CutLength.Action.cancel)
