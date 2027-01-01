"""The presets behind a lamp's own button: inventory, edits and invalid replies."""

from functools import partial

import pytest
from kaitaistruct import ValidationFailedError

from custom_components.ha_govee_led_ble.models.catalogue import SceneType
from custom_components.ha_govee_led_ble.models.editing import RefusedValueError
from custom_components.ha_govee_led_ble.models.lamp_presets import LampPreset, PresetEdit, SegmentColours
from custom_components.ha_govee_led_ble.models.preset_list import scene_preset
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import Read
from custom_components.ha_govee_led_ble.protocol.converters import KelvinRange
from custom_components.ha_govee_led_ble.protocol.frame import guard
from custom_components.ha_govee_led_ble.protocol.transport import BulkAssembly, Transfer, fragment_byte_indexed, uploads
from custom_components.ha_govee_led_ble.runtime.intents import Query, Scene, frames, preset_scene
from custom_components.ha_govee_led_ble.runtime.intents.effects import scene_upload
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode, reply_keys
from tests.fake_lamp import frame
from tests.identified import resolve_for

NO_SCENE_PRESETS = frozenset({"H607C"})
WHITE_ONLY_PRESETS = frozenset({"H60B0"})
OVER_LIMIT_PRESETS = [("H6093", 0, 7), ("H6093", 0, 8), ("H6022", 8, 8), ("H60B0", 8, 8)]  # colours, scenes

MODEL = resolve_for(MODELS["H61F5"])
assert MODEL.device_presets is not None
PRESETS = MODEL.device_presets
WHITE = KelvinRange(2700, 6500, palette_aliases=False)
SWATCHES = KelvinRange(2700, 6500, palette_aliases=True)
RGB = (1, 2, 3)
STRIP = SegmentColours((RGB, (4, 5, 6), RGB))
COLOUR = bytes.fromhex("00 04 00 01 02 03")


def _read(data: bytes) -> tuple[LampPreset, ...]:
    return PRESETS.decode(MODEL.schema, (data,))


def _edit(edit: PresetEdit, current: tuple[LampPreset, ...] = ()) -> tuple[tuple[LampPreset, ...], list[bytes]]:
    return edit.prepare(PRESETS, current, WHITE, SWATCHES, 3, partial(preset_scene, MODEL))


@pytest.mark.parametrize(
    ("edit", "reply", "upload", "identifier"),
    [
        (PresetEdit(colour=RGB), "00 04 00 01 02 03", "00 00 01 02 03", "00 00 01 02 03"),
        (PresetEdit(colour=2700), "00 04 01 0a 8c 00", "00 01 0a 8c 00", "00 01 0a 8c"),
        (PresetEdit(colour=(255, 174, 84)), "00 04 01 0a 8c 00", "00 01 0a 8c 00", "00 01 0a 8c"),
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
        (PresetEdit(remove=99), "Unknown lamp preset position"),
        (PresetEdit(order=(1, 2)), "every preset position"),
        (PresetEdit(scene="Missing scene"), "has no scene"),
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
def test_a_fourth_section_colour_entry_is_refused(sku: str) -> None:
    model = resolve_for(MODELS[sku])
    presets = model.device_presets
    assert presets is not None
    current: tuple[LampPreset, ...] = ()
    for blue in range(1, 4):
        edit = PresetEdit(colour=SegmentColours(((0, 0, blue),) * model.segments))
        current, _ = edit.prepare(presets, current, WHITE, SWATCHES, model.segments, partial(preset_scene, model))
    fourth = PresetEdit(colour=SegmentColours(((0, 0, 4),) * model.segments))
    with pytest.raises(ValueError, match="at most 3 section colour"):
        fourth.prepare(presets, current, WHITE, SWATCHES, model.segments, partial(preset_scene, model))


@pytest.mark.parametrize("sku", ["H61F5", "H61E5", "H1AB2"])
def test_lamps_with_the_mixed_list_accept_every_message(sku: str) -> None:
    model = resolve_for(MODELS[sku])
    presets = model.device_presets
    assert presets is not None and model.scenes is not None
    scene = next(scene for scene in model.scenes.by_name.values() if scene.scene_type is SceneType.PLAIN)
    records: tuple[LampPreset, ...] = ()
    sent = [presets.request(())]
    for value in (RGB, 2700, STRIP, preset_scene(model, scene.label.casefold())):
        records, frames = presets.add(records, value)
        sent += [*frames, *presets.delete(records, len(records) - 1)]
    sent += presets.reorder(records, records[::-1])
    assert guard(model.schema, sent, frozenset({Transfer.BYTE_INDEX})) == sent
    for value in (3000, 4000):
        records, _ = presets.add(records, value)
    with pytest.raises(ValueError, match="inventory is full"):
        presets.add(records, 5000)
    reply = frame(0xAC, 0, 1, 0, len(COLOUR), 4, 0, COLOUR)
    event = decode(model, reply, BulkAssembly())
    assert isinstance(event, Reply) and event.fields == {"lamp_presets": COLOUR}


@pytest.mark.parametrize(
    ("sku", "limit", "kind"),
    [("H1A42", 6, SceneType.LAYERED), ("H1A43", 6, SceneType.LAYERED), ("H6020", 9, SceneType.NATIVE)],
)
def test_paged_list_reads_a_count_then_three_presets_a_page(sku: str, limit: int, kind: SceneType) -> None:
    model = resolve_for(MODELS[sku])
    presets = model.device_presets
    assert presets is not None and model.scenes is not None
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
    sent = [*queries, *presets.reorder(records, records[::-1])]
    uploaded = next(name for name, scene in model.scenes.by_name.items() if scene.scene_type is kind)
    for value in (RGB, 2700, preset_scene(model, uploaded)):
        added, frames = presets.add((), value)
        sent += [*frames, *presets.delete(added, 0)]
    assert guard(model.schema, sent, frozenset({Transfer.BYTE_INDEX})) == sent
    with pytest.raises(ValueError, match="no section colours"):
        presets.add((), STRIP)
    full: tuple[LampPreset, ...] = ()
    for blue in range(limit):
        full, _ = presets.add(full, (0, 0, blue))
    with pytest.raises(ValueError, match="inventory is full"):
        presets.add(full, RGB)
    empty = decode(model, frame(0xAA, 0x7B, 0, 0))
    assert isinstance(empty, Reply) and presets.request((empty.fields["lamp_presets"],)) is None


@pytest.mark.parametrize("sku", [sku for sku, model in MODELS.items() if resolve_for(model).device_presets])
def test_resolving_a_lamp_twice_gives_the_same_presets(sku: str) -> None:
    assert resolve_for(MODELS[sku]).device_presets == resolve_for(MODELS[sku]).device_presets


SEPARATE = {
    "H6022": (8, 6, "72 02 05", "73 01", "74 01 16000700 17000000 18000000 19000000", "74 02 1a000000"),
    "H60B0": (8, 6, "72 02 05", "73 01", "74 01 16000700 17000000 18000000 19000000", "74 02 1a000000"),
    "H607C": (8, 0, "72 02 00", "73 01"),
    "H6093": (0, 6, "24 06", None, "26 01 160007 170000 180000 190000 1a0000", "26 02 1b0000"),
}


@pytest.mark.parametrize("sku", SEPARATE)
def test_separate_lists_are_read_page_by_page(sku: str) -> None:
    model = resolve_for(MODELS[sku], protocol="1/1")
    presets = model.device_presets
    colours, scenes, count, colour_page, *scene_pages = SEPARATE[sku]
    assert isinstance(colours, int) and isinstance(scenes, int)
    assert presets is not None
    pages = [count, *([f"{colour_page} 00010203 010a8c00"] if colour_page else []), *scene_pages]
    replies: tuple[object, ...] = ()
    for page in map(bytes.fromhex, pages):
        query = presets.request(replies)
        assert query == frame(0xAA, page[:1] if not replies else page[:2])
        assert guard(model.schema, [query], frozenset({Transfer.BYTE_INDEX})) == [query]
        event = decode(model, frame(0xAA, page))
        assert isinstance(event, Reply) and [event.key] == reply_keys(model, [query])
        replies = (*replies, event.fields["lamp_presets"])
    assert presets.request(replies) is None
    two_colours = [{"type": "colour", "rgb_color": [1, 2, 3]}, {"type": "white", "color_temp_kelvin": 2700}]
    codes = range(0x16, 0x16 + (6 if sku == "H6093" else 5 if scenes else 0))
    assert [record.description for record in presets.decode(model.schema, replies)] == [
        *(two_colours if colours else []),
        *({"type": "scene", "scene_code": code, "music_code": 7 if code == 0x16 else 0} for code in codes),
    ]


@pytest.mark.parametrize("sku", ["H6022", "H607C"])
def test_separate_colours_are_always_sent_as_a_whole_list(sku: str) -> None:
    model = resolve_for(MODELS[sku], protocol="1/1")
    presets = model.device_presets
    assert presets is not None
    one, _ = presets.add((), RGB)
    two, added = presets.add(one, 2700)
    assert added == fragment_byte_indexed(11, bytes.fromhex("02 02 00010203 010a8c00"))
    assert presets.delete(two, 0) == fragment_byte_indexed(11, bytes.fromhex("02 01 010a8c00"))
    assert presets.delete(one, 0) == fragment_byte_indexed(11, bytes.fromhex("02 00"))
    assert presets.reorder(two, two[::-1]) == fragment_byte_indexed(11, bytes.fromhex("02 02 010a8c00 00010203"))
    assert guard(model.schema, [*added, *presets.delete(one, 0)], frozenset({Transfer.BYTE_INDEX}))
    full = one
    for blue in range(4, 11):
        full, _ = presets.add(full, (1, 2, blue))
    with pytest.raises(ValueError, match="inventory is full"):
        presets.add(full, (9, 9, 9))
    with pytest.raises(ValueError, match="no presets of this kind"):
        presets.add((), STRIP)


def test_the_h60b0_button_keeps_only_whites_from_2700_to_6500() -> None:
    model = resolve_for(MODELS["H60B0"])
    presets = model.device_presets
    assert presets is not None

    def add(current: tuple[LampPreset, ...], colour: int | tuple[int, int, int]) -> tuple[LampPreset, ...]:
        edit = PresetEdit(colour=colour)
        return edit.prepare(presets, current, model.commands.whites, None, 0, partial(preset_scene, model))[0]

    with pytest.raises(RefusedValueError, match="only white"):
        add((), (255, 0, 0))
    for outside in (2699, 6501):
        with pytest.raises(RefusedValueError, match="White temperature"):
            add((), outside)
    full: tuple[LampPreset, ...] = ()
    for kelvin in (2700, 3000, 3500, 4000, 4500, 5000, 5500, 6500):
        full = add(full, kelvin)
    with pytest.raises(ValueError, match="inventory is full"):
        add(full, 6000)


@pytest.mark.parametrize("sku", ["H6022", "H60B0"])
def test_old_scenes_over_the_limit_leave_room_for_another_white(sku: str) -> None:
    model = resolve_for(MODELS[sku], protocol="1/1")
    presets = model.device_presets
    assert presets is not None and model.scenes is not None
    names = [name for name, scene in model.scenes.by_name.items() if model.scenes.accepts(scene)]
    current: tuple[LampPreset, ...] = ()
    for name in names[:6]:
        current, _ = presets.add(current, preset_scene(model, name))
    current += tuple(scene_preset(preset_scene(model, name), 0) for name in names[6:8])
    for kelvin in (2700, 3000, 3500, 4000, 4500, 5000):
        current, _ = PresetEdit(colour=kelvin).prepare(presets, current, WHITE, None, 0, partial(preset_scene, model))
    current, frames = PresetEdit(colour=5500).prepare(presets, current, WHITE, None, 0, partial(preset_scene, model))
    assert len(current) == 15 and frames


@pytest.mark.parametrize(
    ("sku", "delete", "order"), [("H6022", 0x77, 0x78), ("H60B0", 0x77, 0x78), ("H6093", 0x28, 0x29)]
)
def test_separate_scenes_are_added_moved_and_deleted_one_command_at_a_time(sku: str, delete: int, order: int) -> None:
    model = resolve_for(MODELS[sku], protocol="1/1")
    presets = model.device_presets
    assert presets is not None and model.scenes is not None
    sent: list[bytes] = []
    records: tuple[LampPreset, ...] = ()
    names = [name for name, scene in model.scenes.by_name.items() if model.scenes.accepts(scene)]
    for name in names[:6]:
        records, frames = presets.add(records, preset_scene(model, name))
        sent += frames
    first, second, *rest = (record.payload[:2] for record in records)
    swapped = (records[1], records[0], *records[2:])
    assert presets.delete(records, 0) == [frame(0x33, delete, first)]
    assert presets.reorder(records, swapped) == [frame(0x33, order, 6, second, first, *rest)]
    sent += [*presets.delete(records, 0), *presets.reorder(records, swapped)]
    assert guard(model.schema, sent, frozenset({Transfer.BYTE_INDEX})) == sent
    with pytest.raises(ValueError, match="inventory is full"):
        presets.add(records, preset_scene(model, names[6]))


@pytest.mark.parametrize(
    ("sku", "stored"),
    [
        ("H6020", lambda scene: b"\x58" + len(scene).to_bytes(2, "little") + scene),
        ("H6022", lambda scene: b"\x05" + (len(scene) - 1).to_bytes(2, "little") + scene[1:]),
        ("H60B0", None),
        ("H6093", lambda scene: b"\x05" + (len(scene) - 1).to_bytes(2, "little") + scene[1:]),
    ],
)
def test_every_scene_can_be_kept_as_a_preset(sku: str, stored) -> None:
    model = resolve_for(MODELS[sku], protocol="1/1")
    presets = model.device_presets
    assert presets is not None and model.scenes is not None
    head = b"\x03\x01" if sku == "H6020" else b"\x01"
    for name, scene in model.scenes.by_name.items():
        if not model.scenes.accepts(scene):
            continue
        sound = {"H6020": slice(5, 7), "H6093": slice(5, 6)}.get(sku)
        music = frames(model, Scene(name))[-1][sound] if sound else bytes(2)
        _, sent_frames = presets.add((), preset_scene(model, name))
        assert guard(model.schema, sent_frames, frozenset({Transfer.BYTE_INDEX})) == sent_frames
        [(_, envelope)] = uploads(sent_frames)
        start = b"\x0b" + head + scene.code.to_bytes(2, "little") + music
        assert envelope[2:].startswith(start)
        kept = envelope[2 + len(start) :]
        if model.scenes.by_selector(scene):
            assert kept.rstrip(b"\0") == b"\xff"
        elif stored is None or scene.speed_default is not None or scene.param[:1] == b"\x00":
            assert kept[0] != 0xFF
        else:
            # A painted H6020 scene is kept as it is uploaded, with its layers numbered.
            sent = scene_upload(model, name)[1] if sku == "H6020" else None
            assert kept.startswith(stored(sent.body if sent else scene.param))


def test_separate_lists_cannot_put_a_scene_before_a_colour() -> None:
    model = resolve_for(MODELS["H6022"])
    presets = model.device_presets
    assert presets is not None and model.scenes is not None
    records, _ = presets.add((), preset_scene(model, next(iter(model.scenes.by_name))))
    records, _ = presets.add(records, RGB)
    assert [record.description["type"] for record in records] == ["colour", "scene"]
    with pytest.raises(ValueError, match="colours before scenes"):
        presets.reorder(records, records[::-1])
    assert presets.reorder(records, records) == []


@pytest.mark.parametrize("sku", ["H6020", "H60B0"])
def test_combined_status_is_not_mistaken_for_presets(sku: str) -> None:
    model = resolve_for(MODELS[sku], protocol="1/3")
    [query] = frames(model, Query(Read.BULK_STATUS))
    assert reply_keys(model, [query]) == [("bulk_status", 0)]
