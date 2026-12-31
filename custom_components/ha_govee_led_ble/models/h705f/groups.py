"""Scene groups: a scene for each stretch of lights, and the lamp's own editor for those stretches."""

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from ...protocol.frame import child, parse_child, schema_root, serialize, serialize_frame
from ...protocol.transport import fragment_byte_indexed
from ..catalogue import Scene, SceneType
from ..geometry import SceneGroupLayout
from ..own_protocol import OwnProtocol
from ..scene_groups import SceneGrouping
from ..vocab import Read

if TYPE_CHECKING:
    from ..product import Resolved

_WIRE = schema_root("h705f")
_SUBTYPE = schema_root("effect_bodies").UploadSubtype
_SHARED = schema_root("standard_commands")
_MOST = int(_WIRE.Limit.max_groups)
_REVERSED_BITS = 8
_EDITOR_PADDING = 16
_SIGNED_CODE_LIMIT = 1 << 15
_BODIES = {
    SceneType.PALETTE: (_SUBTYPE.palette_scene, _WIRE.PaletteScene),
    SceneType.LAYERED: (_SUBTYPE.layered_effect, _WIRE.LayeredEffect),
}


def _command(opcode: Any, body_type: Any) -> tuple[Any, Any]:
    root = _WIRE.Write()
    root.header = schema_root("framing").Prefix.command
    root.body = child(_WIRE.CommandWrite, root)
    root.body.opcode = opcode
    root.body.body = child(body_type, root.body)
    return root, root.body.body


def _assign(mask: int, scene: Scene, value: bytes) -> list[bytes]:
    root = _WIRE()
    body = child(_WIRE.Assignment, root)
    body.operation = _WIRE.Assignment.operation
    body.group_mask, body.code, body.len_scene = mask, scene.code, len(value)
    body.padding = []
    if value:
        if scene.scene_type not in _BODIES:
            raise ValueError("unsupported group scene body")
        body.opcode, body_type = _BODIES[scene.scene_type]
        body.scene = parse_child(body_type, body, value)
    return fragment_byte_indexed(_SUBTYPE.scene_group, serialize(body, body.encoded_size))


def _start(count: int) -> bytes:
    root, multi = _command(_WIRE.CommandOp.multi, _WIRE.MultiCommand)
    multi.sub = _SHARED.MultiSub.scene_groups
    multi.sub_body = body = child(_WIRE.Selector, multi)
    body.composite_id = 0
    body.enabled = [int(index < count) for index in range(_MOST)]
    body.padding = [0] * body.padding_size
    return serialize_frame(root)


def _reported_code(scene: Scene) -> int:
    """Its reply uses signed codes; the catalogue and assignments use unsigned codes."""
    return scene.code if scene.code < _SIGNED_CODE_LIMIT else scene.code - 2 * _SIGNED_CODE_LIMIT


def _editor(action: Any) -> bytes:
    root, body = _command(_WIRE.CommandOp.scene_group_editor, _WIRE.Editor)
    body.action, body.padding = action, [0] * _EDITOR_PADDING
    return serialize_frame(root)


def _arrange(groups: SceneGroupLayout) -> list[bytes]:
    root, body = _command(_WIRE.CommandOp.scene_group_layout, _WIRE.Layout)
    body.save, body.highlighted = _WIRE.Layout.save, _WIRE.Layout.highlighted
    body.num_lengths = len(groups)
    body.lengths = [length for length, _reversed in groups]
    body.reversed = [index < len(groups) and groups[index][1] for index in range(_REVERSED_BITS)]
    body.padding = [0] * body.padding_size
    return [_editor(_WIRE.EditorAction.open), serialize_frame(root), _editor(_WIRE.EditorAction.close)]


def _reported(_m: Resolved, data: Any) -> Mapping[Any, object]:
    if not 1 <= data.num_groups <= _MOST or not all(data.lengths):
        return {}
    return {"scene_groups": tuple(zip(data.lengths, data.reversed[: data.num_groups], strict=True))}


GROUPS = SceneGrouping(
    _MOST,
    1,
    10,
    _assign,
    _start,
    _reported_code,
    _arrange,
    uploaded_types=frozenset({SceneType.PALETTE, SceneType.LAYERED}),
    direction_labels=("Power to the end", "The end to the power"),
    confirm=Read.COLOUR_MODE,
    layout_confirm=Read.SCENE_GROUPS,
    layout_reread=(Read.COLOUR_MODE,),
    before_write_interval=0.0,
)
OWN = OwnProtocol(replies={"scene_groups": _reported})
