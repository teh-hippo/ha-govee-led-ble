"""Ring calibration, which lines the ring's light positions up with the fitting one step at a time."""

from functools import partial

from ...protocol.frame import child, schema_root, serialize_frame
from ..actions import Action

_BODY = 17


def _step(step: str, turn: str | None = None) -> bytes:
    wire = schema_root("h60a6")
    root = wire.Write()
    root.header = schema_root("framing").Prefix.command
    root.body = child(wire.CommandWrite, root)
    root.body.opcode = wire.CommandOp.ring_calibration
    body = root.body.body = child(wire.RingCalibration, root.body)
    body.step = wire.CalibrationStep[step]
    used = 1
    if turn is not None:
        body.turn = wire.RingTurn[turn]
        used += 1
    body.padding = [0] * (_BODY - used)
    return serialize_frame(root)


def _finish() -> list[bytes]:
    return [_step("save"), _step("leave")]


RING_CALIBRATION = (
    Action("begin_ring_calibration", partial(_step, "enter")),
    Action("turn_ring_left", partial(_step, "turn", "left")),
    Action("turn_ring_right", partial(_step, "turn", "right")),
    Action("finish_ring_calibration", _finish),
    Action("cancel_ring_calibration", partial(_step, "leave")),
)
