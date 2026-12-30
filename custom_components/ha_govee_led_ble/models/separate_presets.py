"""Colours and scenes kept in two lists by the lamp for its own button."""

from collections.abc import Callable
from typing import Any

from ..protocol.frame import schema_root, serialize, serialize_frame
from ..protocol.transport import BODY_SIZE, COMMAND_PREFIX, QUERY_PREFIX, Transfer, Upload
from ..protocol.writers.effect_bodies import Subtype
from .lamp_presets import DevicePresets, LampPreset, PresetValue, SegmentColours, StoredScene
from .preset_list import COLOUR, COLOUR_BYTES, SCENE, colour_preset, describe, scene_preset, store
from .upload_terms import UploadTerms

_WIRE = schema_root("lamp_presets")
SCENE_CODE_BYTES = 2
SHARED_OPERATIONS = _WIRE.SeparateOperation


def _frame(prefix: int, opcode: int, body: bytes) -> bytes:
    root = _WIRE.SeparateFrame()
    root.header, root.opcode, root.body = prefix, opcode, body.ljust(BODY_SIZE, b"\0")
    return serialize_frame(root)


def _colour_list(colours: tuple[LampPreset, ...]) -> list[bytes]:
    edit = _WIRE.SeparateColours()
    edit.num_colours, edit.colours = len(colours), [colour.payload for colour in colours]
    return Upload(
        Subtype.lamp_presets,
        serialize(edit, 2 + COLOUR_BYTES * len(colours)),
        Transfer.BYTE_INDEX,
    ).frames


def as_uploaded(upload: Upload) -> Upload:
    return upload


def no_sound(_code: int) -> int:
    return 0


def separate_presets(
    *,
    colours: int,
    scenes: int,
    operations: Any,
    music_code_bytes: int,
    stored: Callable[[Upload], Upload],
    scene_sound: Callable[[int], int],
    upload: UploadTerms,
) -> DevicePresets:
    """`stored` gives the form a preset keeps a scene in, where that differs from playing it,
    and `scene_sound` the sound it keeps with a scene's code.
    Each call describes another lamp's lists, so a lamp keeps the result."""

    def request(replies: tuple[Any, ...]) -> bytes | None:
        if not replies:
            return _frame(QUERY_PREFIX, operations.count, b"")
        count, *pages = replies
        for name, wanted in (("colours", colours and count.num_colours), ("scenes", scenes and count.num_scenes)):
            received = [getattr(page, name) for page in pages if hasattr(page, name)]
            if sum(map(len, received)) < wanted:
                return _frame(QUERY_PREFIX, operations[name], bytes([len(received) + 1]))
        return None

    def decode(_schema: str, replies: tuple[Any, ...]) -> tuple[LampPreset, ...]:
        count, *pages = replies
        kept: list[LampPreset] = []
        for kind, name, most in ((COLOUR, "colours", colours), (SCENE, "scenes", scenes)):
            if most:
                holding = [page for page in pages if hasattr(page, name)]
                records = [
                    pair for p in holding for pair in zip(getattr(p, name), getattr(p, f"_raw_{name}"), strict=True)
                ]
                kept += [
                    LampPreset(describe(kind, record), kind, raw)
                    for record, raw in records[: getattr(count, f"num_{name}")]
                ]
        return tuple(kept)

    def split(current: tuple[LampPreset, ...]) -> tuple[tuple[LampPreset, ...], tuple[LampPreset, ...]]:
        return tuple(r for r in current if r.kind == COLOUR), tuple(r for r in current if r.kind == SCENE)

    def add(current: tuple[LampPreset, ...], value: PresetValue) -> tuple[tuple[LampPreset, ...], list[bytes]]:
        kept_colours, kept_scenes = split(current)
        if isinstance(value, SegmentColours) or not (scenes if isinstance(value, StoredScene) else colours):
            raise ValueError("The lamp keeps no presets of this kind")
        if isinstance(value, StoredScene):
            if len(kept_scenes) >= scenes:
                raise ValueError("Lamp preset inventory is full")
            record = scene_preset(value)
            edit = _WIRE.SeparateScene(music_code_bytes)
            edit.scene_code, edit.music_code = value.code, scene_sound(value.code).to_bytes(music_code_bytes)
            size = store(edit, StoredScene(value.code, value.upload and stored(value.upload)))
            size += 1 + SCENE_CODE_BYTES + music_code_bytes
            return (*current, record), Upload(
                Subtype.lamp_presets,
                serialize(edit, size),
                Transfer.BYTE_INDEX,
            ).frames
        if len(kept_colours) >= colours:
            raise ValueError("Lamp preset inventory is full")
        kept_colours = (*kept_colours, colour_preset(value))
        return kept_colours + kept_scenes, _colour_list(kept_colours)

    def reorder(current: tuple[LampPreset, ...], ordered: tuple[LampPreset, ...]) -> list[bytes]:
        new_colours, new_scenes = split(ordered)
        if new_colours + new_scenes != ordered:
            raise ValueError("The lamp keeps colours before scenes")
        old_colours, old_scenes = split(current)
        frames = _colour_list(new_colours) if new_colours != old_colours else []
        if new_scenes != old_scenes:
            codes = b"".join(record.payload[:SCENE_CODE_BYTES] for record in new_scenes)
            frames.append(_frame(COMMAND_PREFIX, operations.reorder, bytes([len(new_scenes)]) + codes))
        return frames

    def delete(current: tuple[LampPreset, ...], index: int) -> list[bytes]:
        record = current[index]
        if record.kind == SCENE:
            return [_frame(COMMAND_PREFIX, operations.delete, record.payload[:SCENE_CODE_BYTES])]
        return _colour_list(split(current[:index] + current[index + 1 :])[0])

    return DevicePresets(colours + scenes, request, decode, add, reorder, delete, upload=upload, combined=False)
