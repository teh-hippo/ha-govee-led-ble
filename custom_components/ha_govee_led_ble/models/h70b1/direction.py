"""Which side the curtain's cable enters."""

from ...protocol.frame import child, schema_root, serialize_frame
from ..product import Setting
from ..vocab import SelectSpec

_PADDING = 16  # zero bytes after the side, up to the checksum


def _curtain_direction(value: int) -> bytes:
    wire = schema_root("h70b1")
    root = wire.Write()
    root.header = schema_root("framing").Prefix.command
    root.body = child(wire.CommandWrite, root)
    root.body.opcode = wire.CommandOp.curtain_direction
    root.body.body = body = child(wire.FlagCmd, root.body)
    body.value, body.padding = value, [0] * _PADDING
    return serialize_frame(root)


CURTAIN_DIRECTION = Setting(
    "curtain_direction",
    writer=_curtain_direction,
    spec=SelectSpec(
        "curtain_direction",
        (("right", 0), ("left", 1)),
        title="curtain_direction",
        enabled_default=False,
        visible_default=True,
        reported_in="curtain_direction",
    ),
    recover=True,
    readable=True,
    trusts_ack=False,
    ack_each=False,
    required=False,
)
