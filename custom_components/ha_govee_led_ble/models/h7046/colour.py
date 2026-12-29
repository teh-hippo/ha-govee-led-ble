"""Three colours down each bulb, top first."""

from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any

from ...protocol.converters import Rgb
from ...protocol.frame import child, rgb_node, schema_root, serialize_frame
from ..own_protocol import OwnProtocol
from ..static_colour import BulbChoices, rgb

if TYPE_CHECKING:
    from ..product import Resolved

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


def _read_bulbs(m: Resolved, page: Any) -> Mapping[Any, object]:
    """The three colours of each bulb that has more than one."""
    fields: dict[Any, object] = {}
    for n, record in enumerate(page.segments, (page.group - 1) * m.status.page_size + 1):
        colours = (rgb(record.colour), *map(rgb, record.lower_colours))
        fields["gradient", n] = colours if len(set(colours)) > 1 else None
    return fields


BULBS = BulbChoices(
    brush=((255, 69, 58), (255, 159, 10), (255, 214, 10)),
    zones=("Top", "Middle", "Bottom"),
    looks={"off": "Off", "one": "One colour", "three": "Three colours", "moving": "Effect", "drawing": "Draw"},
)
BULB_COLOURS = OwnProtocol(replies={"segments": _read_bulbs})
