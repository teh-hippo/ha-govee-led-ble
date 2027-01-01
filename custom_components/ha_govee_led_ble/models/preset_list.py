"""One ordered list of colours, scenes and section colours, kept by the lamp for its own button."""

from collections.abc import Callable, Iterable
from functools import cache, partial
from typing import Any

from ..protocol.converters import Rgb
from ..protocol.frame import child, parse, rgb_node, schema_root, serialize, serialize_frame
from ..protocol.transport import BODY_SIZE, BULK_PREFIX, COMMAND_PREFIX, QUERY_PREFIX, Transfer, Upload
from ..protocol.writers.effect_bodies import Subtype
from .lamp_presets import DevicePresets, LampPreset, PresetValue, SegmentColours, StoredScene
from .upload_terms import UploadTerms

_WIRE = schema_root("lamp_presets")
COLOUR, SCENE, _SEGMENTS = 0, 1, 2
COLOUR_BYTES = 4
_SCENE_BYTES = 2
_NOTHING_STORED = 0xFF
_PAGE_SIZE = 3
_bound = cache(partial)  # one adder for each sound rule, so equal presets compare equal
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


def store(edit: Any, scene: StoredScene) -> int:
    """Attach what the lamp plays with the scene, and return its size."""
    kept = edit.stored = child(_WIRE.StoredScene, edit)
    kept.subtype = scene.upload.subtype if scene.upload else _NOTHING_STORED
    kept.data = scene.upload.body if scene.upload else b""
    kept.len_data = len(kept.data)
    return 3 + kept.len_data if scene.upload else 1


def no_sound(_code: int) -> int:
    return 0


def _upload(
    records: tuple[LampPreset, ...], *, adding: bool, scene: StoredScene | None = None, sound: int | None = None
) -> list[bytes]:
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
        entry.value = record.payload[:_SCENE_BYTES] if record.kind == SCENE else record.payload
        if record.kind == _SEGMENTS:
            entry.len_segments = len(entry.value)
            size += 1
        edit.entries.append(entry)
        size += 1 + len(entry.value)
    if scene is not None:
        details = edit.scene = child(_WIRE.PresetSceneAdd, edit)
        details.music_code = sound
        size += 2 + store(details, scene)
    return Upload(
        Subtype.lamp_presets,
        serialize(edit, size),
        Transfer.BYTE_INDEX,
    ).frames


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


def scene_preset(scene: StoredScene, sound: int) -> LampPreset:
    value = _WIRE.PresetScene()
    value.scene_code, value.music_code = scene.code, sound
    return LampPreset(describe(SCENE, value), SCENE, serialize(value, 4))


def colour_preset(colour: Rgb | int) -> LampPreset:
    value = _WIRE.PresetColour()
    if isinstance(colour, int):
        value.white, value.kelvin, value.reserved = 1, colour, 0
    else:
        value.white, value.rgb = 0, rgb_node(value, colour)
    return LampPreset(describe(COLOUR, value), COLOUR, serialize(value, COLOUR_BYTES))


def _add(
    scene_sound: Callable[[int], int],
    limit: int,
    section_colours: int,
    current: tuple[LampPreset, ...],
    value: PresetValue,
) -> tuple[tuple[LampPreset, ...], list[bytes]]:
    if len(current) >= limit:
        raise ValueError("Lamp preset inventory is full")
    if isinstance(value, SegmentColours) and sum(item.kind == _SEGMENTS for item in current) >= section_colours:
        raise ValueError(f"The lamp keeps at most {section_colours} section colour presets")
    scene = value if isinstance(value, StoredScene) else None
    sound = None
    if isinstance(value, StoredScene):
        sound = scene_sound(value.code)
        preset = scene_preset(value, sound)
    else:
        preset = _segments(value.colours) if isinstance(value, SegmentColours) else colour_preset(value)
    return (*current, preset), _upload((preset,), adding=True, scene=scene, sound=sound)


def _reorder(_current: tuple[LampPreset, ...], ordered: tuple[LampPreset, ...]) -> list[bytes]:
    return _upload(ordered, adding=False)


def _delete(current: tuple[LampPreset, ...], position: int) -> list[bytes]:
    record = current[position]
    root = _WIRE()
    root.header = COMMAND_PREFIX
    root.body = child(_WIRE.Deletion, root)
    body = root.body.body = child(_WIRE.DeletePreset, root.body)
    body.kind = record.kind
    if record.kind == COLOUR:
        body.white = record.payload[0]
        body.identifier = record.payload[1:3] if body.white else record.payload[1:]
    elif record.kind == SCENE:
        body.identifier = record.payload[:_SCENE_BYTES]
    else:
        body.identifier = bytes([position])
    body.padding = bytes(BODY_SIZE - 1 - int(record.kind == COLOUR) - len(body.identifier))
    return [serialize_frame(root)]


def _add_whole(
    scene_sound: Callable[[int], int], limit: int, current: tuple[LampPreset, ...], value: PresetValue
) -> tuple[tuple[LampPreset, ...], list[bytes]]:
    if isinstance(value, SegmentColours):
        raise ValueError("The lamp keeps no section colours")
    return _add(scene_sound, limit, 0, current, value)


def preset_list(
    *, limit: int, section_colours: int, scene_sound: Callable[[int], int], upload: UploadTerms
) -> DevicePresets:
    """Read in one combined reply; it can also hold up to `section_colours` sets of section colours."""
    add = _bound(_add, scene_sound, limit, section_colours)
    return DevicePresets(_whole_list, _decode, add, _reorder, _delete, upload=upload, combined=True)


def paged_presets(*, limit: int, scene_sound: Callable[[int], int], upload: UploadTerms) -> DevicePresets:
    """Read as a count and then pages of colours and scenes."""
    add = _bound(_add_whole, scene_sound, limit)
    return DevicePresets(_next_page, _decode_pages, add, _reorder, _delete, upload=upload, combined=False)
