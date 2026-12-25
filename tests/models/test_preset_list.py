"""The mixed preset list: inventory, edits and invalid replies."""

import pytest
from kaitaistruct import ValidationFailedError

from custom_components.ha_govee_led_ble.models.catalogue import Scene, SceneType
from custom_components.ha_govee_led_ble.models.lamp_presets import LampPreset, PresetEdit, SegmentColours
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.converters import KelvinRange
from custom_components.ha_govee_led_ble.protocol.frame import guard
from custom_components.ha_govee_led_ble.protocol.transport import BulkAssembly, fragment_byte_indexed
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from tests.fake_lamp import frame

MODEL = MODELS["H61F5"].resolve()
assert MODEL.device_presets is not None
PRESETS = MODEL.device_presets
WHITE = KelvinRange(2700, 6500)
RGB = (1, 2, 3)
STRIP = SegmentColours((RGB, (4, 5, 6), RGB))
COLOUR = bytes.fromhex("00 04 00 01 02 03")


def _read(data: bytes) -> tuple[LampPreset, ...]:
    return PRESETS.decode(MODEL.schema, (data,))


def _edit(edit: PresetEdit, current: tuple[LampPreset, ...] = ()) -> tuple[tuple[LampPreset, ...], list[bytes]]:
    return edit.prepare(PRESETS, current, WHITE, 3, MODEL.scenes)


@pytest.mark.parametrize(
    ("edit", "reply", "upload", "identifier"),
    [
        (PresetEdit(colour=RGB), "00 04 00 01 02 03", "00 00 01 02 03", "00 00 01 02 03"),
        (PresetEdit(colour=2700), "00 04 01 0a 8c 00", "00 01 0a 8c 00", "00 01 0a 8c"),
        (PresetEdit(scene="RAINBOW"), "01 04 16 00 00 00", "01 16 00 00 00 ff", "01 16 00"),
        (
            PresetEdit(colour=STRIP),
            "02 0e 02 00 02 01 02 03 00 02 00 01 04 05 06 01",
            "02 0e 02 00 02 01 02 03 00 02 00 01 04 05 06 01",
            "02 01",
        ),
    ],
)
def test_add_read_and_remove_second_preset(edit: PresetEdit, reply: str, upload: str, identifier: str) -> None:
    current = _read(bytes.fromhex("00 04 01 19 64 00"))
    updated, frames = _edit(edit, current)
    assert frames == fragment_byte_indexed(11, bytes.fromhex("03 " + upload))
    assert updated == (*current, *_read(bytes.fromhex(reply)))
    remaining, deletion = _edit(PresetEdit(remove=2), updated)
    assert remaining == current
    (packet,) = deletion
    assert packet[:-1] == bytes.fromhex("33 7c " + identifier).ljust(19, b"\0")


def test_layered_scene_upload_includes_data_only_when_added() -> None:
    assert MODEL.scenes is not None
    scene = MODEL.scenes.by_name["aurora"]
    updated, frames = _edit(PresetEdit(scene="Aurora"))
    assert frames == fragment_byte_indexed(11, bytes.fromhex("03 01 48 2f 00 00 02 22 00") + scene.param)
    assert updated == _read(bytes.fromhex("01 04 48 2f 00 00"))
    with pytest.raises(ValueError, match="Unsupported lamp preset scene format"):
        PRESETS.add(Scene("Palette", 1, SceneType.PALETTE, b""))


def test_reorder_preserves_segment_tail_but_uses_only_scene_selector() -> None:
    assert PRESETS.request(()) == bytes.fromhex("ac 04") + bytes(17) + b"\xa8"
    assert _read(b"") == ()
    groups = bytes.fromhex("02 0d 02 00 01 01 02 03 01 01 02 32 00 02 fe")
    current = _read(bytes.fromhex("01 04 34 12 07 00") + groups)
    scene, strip = current
    assert scene.description == {"type": "scene", "scene_code": 0x1234, "music_code": 7}
    assert strip.description == {
        "type": "segment_colours",
        "groups": [{"segments": [2], "rgb_color": [1, 2, 3]}, {"segments": [1, 3], "brightness": 50}],
    }
    assert _edit(PresetEdit(order=(1, 2)), current) == (current, [])
    with pytest.raises(ValueError, match="every preset position"):
        _edit(PresetEdit(order=(1, 1)), current)
    updated, frames = _edit(PresetEdit(order=(2, 1)), current)
    assert updated == (strip, scene)
    assert frames == fragment_byte_indexed(11, b"\x04\x02" + groups + bytes.fromhex("01 34 12"))


@pytest.mark.parametrize(
    ("edit", "message"),
    [
        (PresetEdit(), "Choose one"),
        (PresetEdit(remove=1, colour=RGB), "Choose one"),
        (PresetEdit(remove=0), "Unknown lamp preset position"),
        (PresetEdit(order=(1, 2)), "every preset position"),
        (PresetEdit(scene="Missing scene"), "Unknown lamp scene"),
        (PresetEdit(colour=6501), "White temperature"),
        (PresetEdit(colour=SegmentColours((RGB,))), "one colour per installed segment"),
        (PresetEdit(colour=RGB), "already exists"),
    ],
)
def test_invalid_edit(edit: PresetEdit, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        _edit(edit, _read(COLOUR))


def test_full_inventory_still_allows_removal() -> None:
    current = _read(b"".join(COLOUR[:-1] + bytes([blue]) for blue in range(6)))
    with pytest.raises(ValueError, match="inventory is full"):
        _edit(PresetEdit(colour=3000), current)
    remaining, _ = _edit(PresetEdit(remove=1), current)
    assert remaining == current[1:]


@pytest.mark.parametrize("invalid", ["03 04 00 00 00 00", "00 03 00 01 02", "01 02 16 00", "02 00"])
def test_invalid_record_rejects_whole_inventory(invalid: str) -> None:
    with pytest.raises(ValidationFailedError):
        _read(COLOUR + bytes.fromhex(invalid))


@pytest.mark.parametrize("truncated", ["01 04 16 00", "02 05 01 01 02 32 00"])
def test_truncated_record_rejects_whole_inventory(truncated: str) -> None:
    with pytest.raises(EOFError):
        _read(COLOUR + bytes.fromhex(truncated))


@pytest.mark.parametrize("sku", ["H61F5", "H61E5", "H1AB2"])
def test_lamps_with_the_mixed_list_accept_every_message(sku: str) -> None:
    model = MODELS[sku].resolve()
    presets = model.device_presets
    assert presets is not None and presets.limit == 6 and model.scenes is not None
    scene = next(scene for scene in model.scenes.by_name.values() if scene.scene_type is SceneType.PLAIN)
    records, sent = [], [presets.request(())]
    for value in (RGB, 2700, STRIP, scene):
        record, frames = presets.add(value)
        records.append(record)
        sent += [*frames, *presets.delete(record, 0)]
    sent += presets.reorder(tuple(records))
    assert guard(model.schema, sent) == sent
    reply = frame(0xAC, 0, 1, 0, len(COLOUR), 4, 0, COLOUR)
    event = decode(model, reply, BulkAssembly())
    assert isinstance(event, Reply) and event.fields == {"lamp_presets": COLOUR}


@pytest.mark.parametrize("sku", ["H1A42", "H1A43"])
def test_paged_list_reads_a_count_then_three_presets_a_page(sku: str) -> None:
    model = MODELS[sku].resolve()
    presets = model.device_presets
    assert presets is not None and presets.limit == 6 and model.scenes is not None
    pages = ("00 04", "01 01 00 00010203 00 010a8c00 01 16000000", "01 02 00 00040506")
    queries: list[bytes] = []
    replies: tuple[object, ...] = ()
    for page in pages:
        query = presets.request(replies)
        assert query is not None
        queries.append(query)
        event = decode(model, frame(0xAA, 0x7B, bytes.fromhex(page)))
        assert isinstance(event, Reply)
        replies = (*replies, event.fields["lamp_presets"])
    assert queries == [frame(0xAA, 0x7B, 0), frame(0xAA, 0x7B, 1, 1), frame(0xAA, 0x7B, 1, 2)]
    assert presets.request(replies) is None
    records = presets.decode(model.schema, replies)
    assert [record.description for record in records] == [
        {"type": "colour", "rgb_color": [1, 2, 3]},
        {"type": "white", "color_temp_kelvin": 2700},
        {"type": "scene", "scene_code": 0x16, "music_code": 0},
        {"type": "colour", "rgb_color": [4, 5, 6]},
    ]
    sent = [*queries, *presets.reorder(records[::-1])]
    layered = next(scene for scene in model.scenes.by_name.values() if scene.scene_type is SceneType.LAYERED)
    for value in (RGB, 2700, layered):
        record, frames = presets.add(value)
        sent += [*frames, *presets.delete(record, 0)]
    assert guard(model.schema, sent) == sent
    with pytest.raises(ValueError, match="no section colours"):
        presets.add(STRIP)
    empty = decode(model, frame(0xAA, 0x7B, 0, 0))
    assert isinstance(empty, Reply) and presets.request((empty.fields["lamp_presets"],)) is None


@pytest.mark.parametrize("sku", [sku for sku, model in MODELS.items() if model.resolve().device_presets])
def test_resolving_a_lamp_twice_gives_the_same_presets(sku: str) -> None:
    assert MODELS[sku].resolve().device_presets == MODELS[sku].resolve().device_presets
