"""Encode an assignment to one or more scene groups."""

from .. import load_generated_class
from ..frame import parse_child, serialize
from ..transport import fragment_byte_indexed
from .effect_bodies import EffectBodies, Subtype

Wire = load_generated_class("scene_groups", "SceneGroups")
MAX_GROUPS = int(Wire.Limit.max_groups)
_BODIES = {Subtype.palette_scene: EffectBodies.PaletteScene, Subtype.layered_effect: EffectBodies.LayeredEffect}


def assignment(mask: int, code: int, opcode: int | None, value: bytes) -> list[bytes]:
    body = Wire.Assignment()
    body.operation = Wire.Assignment.operation
    body.group_mask, body.code, body.len_scene = mask, code, len(value)
    body.padding = []
    if value:
        if opcode is None or opcode not in _BODIES:
            raise ValueError("unsupported group scene body")
        body.opcode = opcode
        body.scene = parse_child(_BODIES[opcode], body, value)
    return fragment_byte_indexed(Subtype.scene_group, serialize(body, body.encoded_size))
