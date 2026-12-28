"""H601C commands of its own."""

from ...protocol.frame import child, schema_root, serialize_frame


def light_end() -> bytes:
    """Sent once the connect reads are done, as the reference does."""
    wire = schema_root("h601c")
    root = wire.Write()
    root.header = schema_root("framing").Prefix.command
    root.body = child(wire.CommandWrite, root)
    root.body.opcode = wire.CommandOp.light_end
    root.body.body = body = child(wire.LightEndCmd, root.body)
    body.value, body.padding = 1, [0] * 16
    return serialize_frame(root)
