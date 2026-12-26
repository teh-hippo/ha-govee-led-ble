"""Music on the original controllers, whose Energetic mode carries no colour flag."""

from ...protocol.converters import Rgb
from ...protocol.frame import child, rgb_node, schema_root, serialize_frame
from ..vocab import (
    BLOOM,
    SHINY,
    MusicMode,
    capped_day_and_night,
    capped_piano_keys,
    fountain,
    hopping,
    separation,
)

_WIRE = schema_root("h6144")
_CODES = schema_root("masked_music").MusicMode
_SELECTOR = 0x11
_BODY_BYTES = 16


def short_energetic_selector(mode_id: int, sensitivity: int, *, calm: bool = False, colour: Rgb | None = None) -> bytes:
    root = _WIRE.Write()
    root.header = schema_root("framing").Prefix.command
    command = root.body = child(_WIRE.CommandWrite, root)
    command.opcode = _WIRE.CommandOp.multi
    multi = command.body = child(_WIRE.Multi, command)
    multi.sub = _SELECTOR
    body = multi.sub_body = child(_WIRE.ShortEnergeticSelector, multi)
    body.mode_id = mode_id
    body.sensitivity = sensitivity
    used = 2
    if body.mode_id == _CODES.rhythm:
        body.style = int(calm)
        used += 1
    if body.mode_id != _CODES.energetic:
        body.has_fixed_colour = int(colour is not None)
        used += 1
        if colour is not None:
            body.rgb = rgb_node(body, colour)
            used += 3
    body.unknown_tail = bytes(_BODY_BYTES - used)
    return serialize_frame(root)


def uploaded_effects(lights: int) -> tuple[MusicMode, ...]:
    return (
        separation(lights),
        hopping(lights),
        capped_piano_keys(lights),
        fountain(lights, fewest_pieces=1),
        capped_day_and_night(lights),
        BLOOM,
        SHINY,
    )
