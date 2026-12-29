"""Section colour on protocol 1/1."""

from dataclasses import dataclass

from ...protocol.converters import KelvinRange, Rgb, shown_rgb
from ...protocol.frame import child, rgb_node, schema_root, serialize_frame
from ..vocab import white_or_its_reported_rgb


@dataclass(frozen=True, slots=True)
class SendShownRgbAndKelvin:
    """The frame carries one colour, the preview for a Kelvin write. A picked colour takes the temperature of the
    white it matches, else the lowest."""

    whites: KelvinRange

    def __call__(self, direct: Rgb, kelvin: int, preview: Rgb, mask: int) -> bytes:
        if not kelvin:
            kelvin, preview = self.whites.kelvin_of(direct) or self.whites.low, direct
        return _frame(shown_rgb(direct, kelvin, preview), kelvin, mask)


def _frame(shown: Rgb, kelvin: int, mask: int) -> bytes:
    wire, shared = schema_root("h6199"), schema_root("standard_commands")
    root = wire.Write()
    root.header = schema_root("framing").Prefix.command
    root.body = command = child(wire.CommandWrite, root)
    command.opcode = shared.CommandOp.multi
    command.body = multi = child(wire.Multi, command)
    multi.sub = shared.MultiSub.static_0b
    multi.sub_body = body = child(wire.ShownRgbAndKelvin, multi)
    body.rgb = rgb_node(body, shown)
    body.kelvin, body.mask = kelvin, mask
    body.unknown_tail = bytes(body.tail_size)
    return serialize_frame(root)


def colour_or_its_reported_white(requested: object, observed: object, table: KelvinRange | None) -> bool:
    """A picked colour outside the white table was sent with the lowest temperature, which the lamp may report."""
    if table and isinstance(requested, tuple) and observed == table.low:
        return True
    return white_or_its_reported_rgb(requested, observed, table)
