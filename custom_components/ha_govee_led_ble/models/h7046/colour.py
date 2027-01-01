"""Three colours down each bulb, top first."""

from collections.abc import Mapping, Sequence
from dataclasses import replace
from typing import TYPE_CHECKING, Any

from ...protocol.converters import KelvinRange, Rgb
from ...protocol.frame import child, rgb_node, schema_root, serialize, serialize_frame
from ...protocol.transport import fragment_byte_indexed
from ...protocol.writers import standard_commands
from ..own_protocol import OwnProtocol
from ..painting import SectionPaint, Sent, colour_number, level_number, message_order, section_values
from ..put_back import Look, held_colours, held_levels, joined, whole_brightness
from ..static_colour import BulbChoices, rgb
from ..upload_terms import UploadTerms

if TYPE_CHECKING:
    from ..product import Resolved

_MASK_SIZE = 6
# Painting every bulb takes a white by its temperature, over a wider range than the lamp's own control.
_PAINTED_WHITES = KelvinRange(1000, 10000, palette_aliases=True)
_UPLOAD = UploadTerms("prefix_status", before_write_interval=0.0)
_COLOUR_HEAD = 11  # kind, num_bulbs, three colours
_LEVEL_HEAD = 3  # kind, num_bulbs, level
_SIGN_WRAP = 1 << 32
_TEXT_STEP = 31
_WHITE_HEAD = 7  # kind, num_bulbs, kelvin, separator, kelvin again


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


def _bulb(colour: SectionPaint) -> tuple[Rgb, Rgb, Rgb]:
    match colour:
        case (int() as red, int() as green, int() as blue):
            whole = (red, green, blue)
            return whole, whole, whole
    top, middle, bottom = colour
    return top, middle, bottom


def _three_number(colours: tuple[Rgb, ...]) -> int:
    """The number a bulb's three colours are ordered by, over each read as a signed value."""
    number = 0
    for character in ", ".join(str(colour_number(colour) - _SIGN_WRAP) for colour in colours):
        number = number * _TEXT_STEP + ord(character)
    return number


def _kelvin_number(kelvin: int) -> int:
    return kelvin


def _upload(
    threes: Mapping[tuple[Rgb, ...], list[int]], dimmed: Mapping[int, list[int]], whites: Mapping[int, list[int]]
) -> list[bytes]:
    wire = schema_root("h7046")
    root = wire.BulbColourUpload()
    root.num_records = len(threes) + len(dimmed) + len(whites)
    root.records, root.padding = [], []
    for colours in message_order(threes, _three_number):
        bulbs = threes[colours]
        record = child(wire.BulbRecord, root)
        record.kind, record.num_bulbs, record.bulbs = wire.BulbLook.three_colours, len(bulbs), bulbs
        record.colours = [rgb_node(record, colour) for colour in colours]
        root.records.append(record)
    for level in message_order(dimmed, level_number):
        bulbs = dimmed[level]
        record = child(wire.BulbRecord, root)
        record.kind, record.num_bulbs, record.bulbs, record.level = wire.BulbLook.level, len(bulbs), bulbs, level
        root.records.append(record)
    for kelvin in message_order(whites, _kelvin_number):
        bulbs = whites[kelvin]
        record = child(wire.BulbRecord, root)
        record.kind, record.num_bulbs, record.bulbs = wire.BulbLook.white, len(bulbs), bulbs
        record.kelvin, record.separator, record.kelvin_again = kelvin, 0, kelvin
        root.records.append(record)
    size = 1 + sum(_COLOUR_HEAD + len(bulbs) for bulbs in threes.values())
    size += sum(_LEVEL_HEAD + len(bulbs) for bulbs in dimmed.values())
    size += sum(_WHITE_HEAD + len(bulbs) for bulbs in whites.values())
    subtype = schema_root("effect_bodies").UploadSubtype.section_colours
    return fragment_byte_indexed(subtype, serialize(root, size))


def paint_bulbs(m: Resolved, colours: Sequence[SectionPaint]) -> Sent:
    """One upload of every bulb, then the message that shows it."""
    sent = _bulbs(m, colours, ())
    return replace(sent, frames=(*sent.frames, standard_commands.show_uploaded_sections()))


def put_back_bulbs(m: Resolved, look: Look) -> Sent:
    """Overall brightness, one upload of every bulb's colours and level, then the message that shows it."""
    levels = held_levels(m, look)
    if levels is None:
        raise ValueError(f"{m.sku} puts no look back while a bulb's level is unknown")
    shown = Sent((standard_commands.show_uploaded_sections(),), {}, None)
    return joined(whole_brightness(m, look), _bulbs(m, held_colours(m, look), levels), shown)


def _bulbs(m: Resolved, colours: Sequence[SectionPaint], levels: Sequence[int]) -> Sent:
    """The upload: a bulb that is one white by its temperature, any other by its three colours, then each level's
    bulbs."""
    threes: dict[tuple[Rgb, ...], list[int]] = {}
    whites: dict[int, list[int]] = {}
    held: list[object] = []
    gradients: dict[Any, object] = {}
    for index, colour in enumerate(colours):
        three = _bulb(colour)
        top = three[0]
        one = len(set(three)) == 1
        if one and (kelvin := _PAINTED_WHITES.kelvin_of(top)):
            whites.setdefault(kelvin, []).append(index)
        else:
            threes.setdefault(three, []).append(index)
        own = m.settable_colour.white_of(top, 1) if one else None
        held.append(top if own is None else own)
        if not one:
            gradients["gradient", index + 1] = three
    dimmed: dict[int, list[int]] = {}
    for index, level in enumerate(levels):
        dimmed.setdefault(level, []).append(index)
    values = {**section_values(held), **gradients, **{("level", n): level for n, level in enumerate(levels, 1)}}
    return Sent(tuple(_upload(threes, dimmed, whites)), values, _UPLOAD)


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
