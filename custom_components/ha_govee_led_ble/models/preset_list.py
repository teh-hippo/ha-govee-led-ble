"""One ordered list of colours, scenes and section colours, kept by the lamp for its own button."""

from collections.abc import Iterable
from typing import Any

from ..protocol.converters import Rgb
from ..protocol.frame import child, parse, rgb_node, schema_root, serialize, serialize_frame
from ..protocol.transport import BODY_SIZE, BULK_PREFIX, COMMAND_PREFIX, QUERY_PREFIX, fragment_byte_indexed
from ..protocol.writers.effect_bodies import Subtype, layered_payload
from .catalogue import Scene, SceneType
from .lamp_presets import DevicePresets, LampPreset, PresetValue, SegmentColours

_WIRE = schema_root("lamp_presets")
_COLOUR_BYTES = 4
_SCENE_BYTES = 2
_SEGMENTS = 2
_PAGE_SIZE = 3
_COUNT, _PAGE = 0, 1


def _inventory() -> bytes:
    root = _WIRE()
    root.header = BULK_PREFIX
    root.body = child(_WIRE.PresetQuery, root)
    root.body.padding = bytes(BODY_SIZE)
    return serialize_frame(root)


def describe(kind: int, value: Any) -> dict[str, object]:
    match kind:
        case 0 if not value.white:
            return {"type": "colour", "rgb_color": [value.rgb.red, value.rgb.green, value.rgb.blue]}
        case 0:
            return {"type": "white", "color_temp_kelvin": value.kelvin}
        case 1:
            return {"type": "scene", "scene_code": value.scene_code, "music_code": value.music_code}
        case 2:
            groups = []
            for group in value.groups:
                setting = (
                    {"brightness": group.brightness}
                    if group.kind
                    else {"rgb_color": [group.rgb.red, group.rgb.green, group.rgb.blue]}
                )
                groups.append({"segments": [position + 1 for position in group.positions], **setting})
            return {"type": "segment_colours", "groups": groups}
        case _:
            raise ValueError("Unsupported lamp preset")


def _presets(records: Iterable[Any]) -> tuple[LampPreset, ...]:
    return tuple(LampPreset(describe(record.kind, record.value), record.kind, record._raw_value) for record in records)


def _whole_list(replies: tuple[Any, ...]) -> bytes | None:
    return None if replies else _inventory()


def _decode(schema: str, replies: tuple[Any, ...]) -> tuple[LampPreset, ...]:
    (data,) = replies
    return _presets(parse(schema_root(schema).PresetInventory, data).records)


def _page_query(group: int, page: int = 0) -> bytes:
    root = _WIRE()
    root.header = QUERY_PREFIX
    root.body = child(_WIRE.PageQuery, root)
    root.body.group, root.body.page, root.body.padding = group, page, bytes(BODY_SIZE - 2)
    return serialize_frame(root)


def _next_page(replies: tuple[Any, ...]) -> bytes | None:
    if not replies:
        return _page_query(_COUNT)
    received = (len(replies) - 1) * _PAGE_SIZE
    return _page_query(_PAGE, len(replies)) if received < replies[0].count else None


def _decode_pages(_schema: str, replies: tuple[Any, ...]) -> tuple[LampPreset, ...]:
    count, *pages = replies
    return _presets([record for page in pages for record in page.records][: count.count])


def _upload(records: tuple[LampPreset, ...], *, adding: bool, scene: Scene | None = None) -> list[bytes]:
    edit = _WIRE.PresetEdit()
    edit.operation = _WIRE.PresetOperation.add if adding else _WIRE.PresetOperation.reorder
    edit.entries = []
    size = 1
    if not adding:
        edit.num_entries = len(records)
        size += 1
    for record in records:
        entry = child(_WIRE.PresetEntry, edit)
        entry.kind = record.kind
        entry.value = record.payload[:_SCENE_BYTES] if record.kind == 1 else record.payload
        if record.kind == _SEGMENTS:
            entry.len_segments = len(entry.value)
            size += 1
        edit.entries.append(entry)
        size += 1 + len(entry.value)
    if scene is not None:
        details = edit.scene = child(_WIRE.PresetSceneAdd, edit)
        details.music_code = 0
        size += 3
        if scene.scene_type is SceneType.PLAIN:
            details.subtype = 0xFF
        elif scene.scene_type is SceneType.LAYERED:
            details.subtype = Subtype.layered_effect
            details.data = layered_payload(scene.param, scene.speed_pages, scene.speed_default)
            details.len_data = len(details.data)
            size += 2 + details.len_data
        else:
            raise ValueError("Unsupported lamp preset scene format")
    return fragment_byte_indexed(Subtype.lamp_presets, serialize(edit, size))


def _segments(colours: tuple[Rgb, ...]) -> LampPreset:
    positions: dict[Rgb, list[int]] = {}
    for index, colour in enumerate(colours):
        positions.setdefault(colour, []).append(index)
    value = _WIRE.PresetSegments()
    value.groups = []
    value.num_groups = len(positions)
    value.tail = b""
    for rgb, indices in positions.items():
        group = child(_WIRE.PresetGroup, value)
        group.kind = 0
        group.rgb = rgb_node(group, rgb)
        group.num_positions = len(indices)
        group.positions = indices
        value.groups.append(group)
    payload = serialize(value, 1 + 5 * len(positions) + len(colours))
    return LampPreset(describe(_SEGMENTS, value), _SEGMENTS, payload)


def add(colour: PresetValue) -> tuple[LampPreset, list[bytes]]:
    if isinstance(colour, Scene):
        scene = _WIRE.PresetScene()
        scene.scene_code, scene.music_code = colour.code, 0
        preset = LampPreset({"type": "scene", "scene_code": colour.code, "music_code": 0}, 1, serialize(scene, 4))
        return preset, _upload((preset,), adding=True, scene=colour)
    if isinstance(colour, SegmentColours):
        preset = _segments(colour.colours)
        return preset, _upload((preset,), adding=True)
    value = _WIRE.PresetColour()
    if isinstance(colour, int):
        value.white, value.kelvin, value.reserved = 1, colour, 0
        description: dict[str, object] = {"type": "white", "color_temp_kelvin": colour}
    else:
        value.white, value.rgb = 0, rgb_node(value, colour)
        description = {"type": "colour", "rgb_color": list(colour)}
    preset = LampPreset(description, 0, serialize(value, _COLOUR_BYTES))
    return preset, _upload((preset,), adding=True)


def reorder(records: tuple[LampPreset, ...]) -> list[bytes]:
    return _upload(records, adding=False)


def delete(record: LampPreset, position: int) -> list[bytes]:
    root = _WIRE()
    root.header = COMMAND_PREFIX
    root.body = child(_WIRE.Deletion, root)
    body = root.body.body = child(_WIRE.DeletePreset, root.body)
    body.kind = record.kind
    if record.kind == 0:
        body.white = record.payload[0]
        body.identifier = record.payload[1:3] if body.white else record.payload[1:]
    elif record.kind == 1:
        body.identifier = record.payload[:_SCENE_BYTES]
    else:
        body.identifier = bytes([position])
    body.padding = bytes(BODY_SIZE - 1 - int(record.kind == 0) - len(body.identifier))
    return [serialize_frame(root)]


def _add_whole(value: PresetValue) -> tuple[LampPreset, list[bytes]]:
    if isinstance(value, SegmentColours):
        raise ValueError("The lamp keeps no section colours")
    return add(value)


def preset_list(*, limit: int) -> DevicePresets:
    """Read in one combined reply; it can also hold section colours."""
    return DevicePresets(limit, _whole_list, _decode, add, reorder, delete)


def paged_presets(*, limit: int) -> DevicePresets:
    """Read as a count and then pages of colours and scenes."""
    return DevicePresets(limit, _next_page, _decode_pages, _add_whole, reorder, delete)
