"""The speaker sound each scene starts with."""

from ...protocol.frame import child, schema_root, serialize_frame

_WIRE = schema_root("h6020")
_MODE = schema_root("standard_commands").MultiSub
_SILENT = 0
_TAIL = 12  # zero bytes after the sound, up to the checksum
_SOUNDS = {
    40: 5,
    42: 4,
    43: 2,
    44: 1,
    45: 4,
    46: 3,
    47: 6,
    18752: 676,
    18753: 688,
    18756: 681,
    18767: 2,
    18768: 665,
    18769: 665,
    18772: 675,
    19004: 673,
    19005: 680,
    19006: 682,
    19008: 684,
    19010: 675,
    19011: 742,
    19012: 742,
    19016: 665,
    19017: 663,
    19018: 666,
    19019: 665,
    19020: 665,
    19023: 663,
    19024: 685,
    19037: 691,
    19038: 670,
    19039: 691,
    19040: 687,
    19045: 669,
    19046: 750,
    19057: 6,
    19058: 667,
}


def scene_sound(code: int) -> int:
    return _SOUNDS.get(code, _SILENT)


def start_scene(code: int) -> bytes:
    root = _WIRE.Write()
    root.header = schema_root("framing").Prefix.command
    root.body = child(_WIRE.CommandWrite, root)
    root.body.opcode = _WIRE.CommandOp.multi
    multi = root.body.body = child(_WIRE.Multi, root.body)
    multi.sub = _MODE.scene
    body = multi.sub_body = child(_WIRE.SceneWithMusic, multi)
    body.code, body.music_code, body.unknown_tail = code, scene_sound(code), bytes(_TAIL)
    return serialize_frame(root)
