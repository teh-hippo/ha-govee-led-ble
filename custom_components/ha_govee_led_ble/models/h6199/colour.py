"""Section colour on the original controller."""

from ...protocol.converters import Rgb, shown_rgb
from ...protocol.frame import child, rgb_node, schema_root, serialize_frame


def original_colour(rgb_direct: Rgb, kelvin: int, preview: Rgb, mask: int) -> bytes:
    """The frame carries one colour, the preview for a Kelvin write."""
    wire, shared = schema_root("h6199"), schema_root("standard_commands")
    root = wire.Write()
    root.header = schema_root("framing").Prefix.command
    root.body = command = child(wire.CommandWrite, root)
    command.opcode = shared.CommandOp.multi
    command.body = multi = child(wire.Multi, command)
    multi.sub = shared.MultiSub.early_static_colour
    multi.sub_body = body = child(wire.EarlyCommandsStaticColour, multi)
    body.rgb = rgb_node(body, shown_rgb(rgb_direct, kelvin, preview))
    body.kelvin, body.mask = kelvin, mask
    body.unknown_tail = bytes(body.tail_size)
    return serialize_frame(root)
