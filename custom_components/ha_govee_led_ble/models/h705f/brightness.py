"""Whether brightness stays as set or the lamp adapts it."""

from ...protocol.frame import child, schema_root, serialize_frame
from ..product import Setting
from ..vocab import SelectSpec

_PADDING = 16  # zero bytes after the mode, up to the checksum


def _brightness_mode(value: int) -> bytes:
    wire = schema_root("h705f")
    root = wire.Write()
    root.header = schema_root("framing").Prefix.command
    root.body = child(wire.CommandWrite, root)
    root.body.opcode = wire.CommandOp.brightness_mode
    root.body.body = body = child(wire.BrightnessModeCmd, root.body)
    body.value, body.padding = value, [0] * _PADDING
    return serialize_frame(root)


BRIGHTNESS_MODE = Setting(
    "brightness_mode",
    writer=_brightness_mode,
    spec=SelectSpec(
        "brightness_mode",
        (("fixed", 1), ("smart", 2)),
        title="brightness_mode",
        visible_default=True,
        enabled_default=True,
        reported_in="brightness_mode",
    ),
    trusts_ack=True,
    recover=True,
    readable=True,
    ack_each=False,
    required=False,
)
