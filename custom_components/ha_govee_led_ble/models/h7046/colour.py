"""Three colours down each bulb, top first."""

from collections.abc import Sequence

from ...protocol.converters import Rgb
from ...protocol.frame import child, rgb_node, schema_root, serialize_frame

_MASK_SIZE = 6


def three_per_bulb(colours: Sequence[Rgb], mask: int) -> bytes:
    wire, shared = schema_root("h7046"), schema_root("standard_commands")
    root = wire.Write()
    root.header = schema_root("framing").Prefix.command
    root.body = child(wire.CommandWrite, root)
    root.body.opcode = wire.CommandOp.multi
    root.body.body = multi = child(wire.Multi, root.body)
    multi.sub = shared.MultiSub.static
    multi.sub_body = static = child(wire.StaticCmd, multi)
    static.static_sub = shared.StaticSub.gradient
    static.static_body = body = child(wire.StaticGradient, static)
    body.colours = [rgb_node(body, colour) for colour in colours]
    body.mask = child(wire.SegmentMask, body)
    body.mask.bits = mask.to_bytes(_MASK_SIZE, "little")
    return serialize_frame(root)
