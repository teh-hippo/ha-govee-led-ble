"""The final A5 position and the independent white registers must not confirm each other."""

import asyncio
from dataclasses import replace

import pytest

from custom_components.ha_govee_led_ble.defaults import catalogue_template
from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.scenes import catalogue_content
from custom_components.ha_govee_led_ble.effects.templates import own_templates
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.h60b0 import sources as source_parts
from custom_components.ha_govee_led_ble.models.h60b0.effects import SECTION_FADES, SOURCE_FADES
from custom_components.ha_govee_led_ble.models.product import Resolved
from custom_components.ha_govee_led_ble.models.put_back import BRIGHTNESS_NUMBER
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.status import Read
from custom_components.ha_govee_led_ble.models.vocab import Control, Register
from custom_components.ha_govee_led_ble.protocol.frame import parse, schema_root
from custom_components.ha_govee_led_ble.protocol.transport import COMMAND_PREFIX, BulkAssembly, uploads, xor_checksum
from custom_components.ha_govee_led_ble.runtime import intents
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.state import DeviceState
from custom_components.ha_govee_led_ble.runtime.status import Ack, Reply, decode, reply_keys
from custom_components.ha_govee_led_ble.studio.projection import catalogue
from tests.conftest import call
from tests.fake_lamp import ADDRESS, MUSIC_GROUP_READS, Domain, bulk_frames, heard, lamp_for
from tests.identified import resolve_for
from tests.runtime.products import paced


def _model(revision: int) -> Resolved:
    return resolve_for(MODELS["H60B0"], firmware="1.00.12", hardware="3.05.01", protocol=f"1/{revision}")


MODEL = _model(2)


@pytest.mark.parametrize(
    ("revision", "content", "error"),
    [
        (2, {"kind": "source_fade", "target": "top", "speed": 50}, "unsupported source fade target"),
        (3, {"kind": "section_fade", "speed": 50}, "unsupported source fade target"),
        (3, {"kind": "section_fade", "target": "whole", "speed": 50}, "unsupported source fade target"),
        (3, {"kind": "section_fade", "target": "top_fade", "speed": 50, "palette": [[255, 0, 0]]}, "2 to 8 colours"),
        (
            3,
            {
                "kind": "section_fade",
                "target": "fade",
                "speed": 50,
                "direction": "turn_back",
                "palette": [[1, 2, 3]] * 2,
            },
            "direction",
        ),
        (2, {"kind": "source_fade", "target": "fade", "speed": 50, "palette": [[255, 0, 0]]}, "2 to 8 colours"),
        (3, {"kind": "section_fade", "target": "fade", "speed": 50, "palette": [[1, 2, 3]] * 9}, "2 to 8 colours"),
        (
            3,
            {"kind": "section_fade", "target": "fade", "speed": 50, "palette": [[1, 2, 3]] * 2, "side": {}},
            "only a top effect",
        ),
        (
            3,
            {"kind": "section_fade", "target": "fade", "speed": 50, "colourful": True, "palette": [[1, 2, 3]] * 2},
            "colourful",
        ),
        (
            2,
            {"kind": "source_fade", "target": "cover", "speed": 50, "direction": "up", "palette": [[1, 2, 3]] * 2},
            "direction",
        ),
        (
            2,
            {"kind": "source_fade", "target": "side_fade", "speed": 50, "palette": [[1, 2, 3]] * 2, "side": {}},
            "only a top effect",
        ),
        (
            1,
            {
                "kind": "source_fade",
                "target": "top_fade",
                "speed": 50,
                "flow_rate": 50,
                "palette": [[1, 2, 3]] * 2,
                "side": {"target": "meteor", "speed": 50, "palette": [[1, 2, 3]] * 2},
            },
            "unsupported source fade target",
        ),
        (2, {"kind": "source_fade", "target": "top_rainbow", "speed": 50, "palette": [[1, 2, 3]]}, "2 to 8 colours"),
        (3, {"kind": "section_fade", "target": "graffiti", "speed": 50, "palette": [[1, 2, 3]]}, "2 to 8 colours"),
        (
            3,
            {"kind": "section_fade", "target": "top_breathe", "speed": 50, "flow_rate": 50, "palette": [[1, 2, 3]]},
            "2 to 8 colours",
        ),
    ],
)
def test_source_effects_refuse_what_the_lamp_cannot_play(revision: int, content, error) -> None:
    with pytest.raises(EffectError, match=error):
        compile_content(_model(revision), content, diy_code=24)


@pytest.mark.parametrize("revision", [1, 2, 3])
def test_fade_destination_only_changes_activation(revision: int) -> None:
    model = _model(revision)
    studio = catalogue(model)
    kind = "section_fade" if revision == 3 else "source_fade"
    assert "ripple_compose" not in model.effects
    templates = own_templates(model)
    fades = [templates[item["id"]] for item in studio["fades"]]
    assert fades == [catalogue_template(model, item["id"]) for item in studio["fades"]]
    assert {fade["kind"] for fade in fades} == {kind}
    side = [
        "fade",
        "breathe",
        "twinkle",
        "rainbow",
        "graffiti",
        "flow",
        "alternate",
        "gleam",
        "cover",
        "colourful",
        "diffuse",
        "meteor",
    ]
    basic = ["fade", "breathe", "twinkle", "rainbow", "graffiti", "flow", "alternate", "gleam", "cover", "colourful"]
    top = ["top_fade", "top_breathe", "top_rainbow", "top_twinkle", "top_jump"]
    advanced = [f"side_{target}" for target in basic]
    assert [fade["target"] for fade in fades] == (
        [*side, *top, *top] if revision == 3 else [*basic, *advanced, *top, *top]
    )
    single = (
        {"top_jump"}
        if revision == 3
        else {"graffiti", "gleam", "side_graffiti", "side_gleam", "top_breathe", "top_twinkle", "top_jump"}
    )
    assert all(item["palette"][0] == (1 if item["target"] in single else 2) for item in studio["fades"])
    if revision == 3:
        templates = {fade["target"]: fade for fade in reversed(fades)}
        assert templates["meteor"]["speed"] == 50
        assert templates["gleam"]["background"] == [1, 1, 1]
    assert all(len(fade["palette"]) == 7 for fade in fades)
    for content in fades:
        first = compile_content(model, content, diy_code=1)
        last = compile_content(model, content, diy_code=240)
        assert last.signature == "diy:240"
        sent = intents.frames(model, last.intent)
        assert sent[:-1] == intents.frames(model, first.intent)[:-1]
        assert sent[-1] == _frame("33 05 0a f0 00")


@pytest.mark.parametrize(
    ("revision", "content", "body"),
    [
        (
            2,
            {"target": "gleam", "speed": 9, "background": [1, 2, 3], "palette": [[4, 5, 6]]},
            "080009 01 010203 01 040506",
        ),
        (
            1,
            {"target": "cover", "speed": 100, "direction": "anticlockwise", "palette": [[1, 1, 1], [2, 2, 2]]},
            "090264 02 010101 020202",
        ),
        (
            2,
            {"target": "side_fade", "speed": 50, "palette": [[1, 1, 1], [2, 2, 2]]},
            "0d 0000 01 09 0032 02 010101 020202",
        ),
        (
            1,
            {"target": "top_jump", "speed": 40, "flow_rate": 50, "palette": [[255, 0, 0]]},
            "0d 0c 08 0028 01 ff0000 01 32 0000",
        ),
        (
            2,
            {
                "target": "top_breathe",
                "speed": 40,
                "flow_rate": 10,
                "direction": "turn_back",
                "palette": [[255, 0, 0]],
                "side": {"target": "side_gleam", "speed": 9, "background": [1, 2, 3], "palette": [[4, 5, 6]]},
            },
            "0d 02 08 0028 01 ff0000 03 0a 08 0a 0009 01 010203 01 040506",
        ),
        (
            3,
            {"target": "gleam", "speed": 50, "palette": [[4, 5, 6], [4, 5, 6]]},
            "1400 03 320100 0d 0932 01010100 02 040506 040506 0101",
        ),
        (
            3,
            {"target": "meteor", "speed": 25, "palette": [[1, 1, 1], [2, 2, 2]]},
            "1100 03 190100 0a 0d1900 02 010101 020202 0101",
        ),
        (
            3,
            {"target": "meteor", "speed": 25, "colourful": True, "palette": [[1, 1, 1], [2, 2, 2]]},
            "1200 04 32010101 0a 0d1901 02 010101 020202 0101",
        ),
        (
            3,
            {"target": "top_twinkle", "speed": 50, "flow_rate": 50, "palette": [[1, 1, 1], [1, 1, 1]]},
            "1300 0e 320101 05 32 0f64 02 010101 010101 01 01 0101",
        ),
        (
            3,
            {"target": "twinkle", "speed": 50, "palette": [[1, 1, 1], [2, 2, 2]]},
            "1200 03 320100 0b 05320f64 02 010101 020202 0101",
        ),
        (
            3,
            {"target": "top_breathe", "speed": 50, "flow_rate": 50, "palette": [[1, 1, 1], [2, 2, 2]]},
            "1300 0e 320101 03 32 0064 02 010101 020202 01 01 0101",
        ),
        (
            3,
            {"target": "top_jump", "speed": 40, "flow_rate": 10, "direction": "turn_back", "palette": [[255, 0, 0]]},
            "0e00 09 0a0301 06 28 01 ff0000 01 01 0101",
        ),
        (
            3,
            {
                "target": "top_fade",
                "speed": 50,
                "flow_rate": 50,
                "palette": [[1, 1, 1], [2, 2, 2]],
                "side": {"target": "meteor", "speed": 25, "colourful": True, "palette": [[3, 3, 3], [4, 4, 4]]},
            },
            "1a00 0c 320101 02 32 02 010101 020202 0a 0d 19 01 02 030303 040404 0101",
        ),
    ],
)
def test_basic_effects_follow_their_own_layout(revision: int, content, body: str) -> None:
    kind = "section_fade" if revision == 3 else "source_fade"
    editor = SECTION_FADES if revision == 3 else SOURCE_FADES
    assert editor.encode({"kind": kind, **content}) == bytes.fromhex(body)


def _frame(text: str) -> bytes:
    payload = bytes.fromhex(text).ljust(19, b"\0")
    return payload + bytes([xor_checksum(payload)])


def _observe(state: DeviceState, text: str) -> None:
    reply = decode(MODEL, _frame(text))
    assert isinstance(reply, Reply)
    state.observe(reply.fields)


@pytest.mark.parametrize("code", [1, 2, 3])
def test_power_on_behaviour_uses_the_memory_selector(code: int) -> None:
    model = _model(code)
    assert Control.POWER_ON_BEHAVIOUR in model.controls
    for value in range(3):
        intent = intents.SetRegister(Register.POWER_ON_BEHAVIOUR, value)
        assert intents.frames(model, intent) == [_frame(f"33 41 02 {value:02x}")]


def test_unsolicited_brightness_preserves_source_flags() -> None:
    state = DeviceState(lambda: MODEL, False)
    _observe(state, "ee 30 01 b0")
    _observe(state, "ee 20 25 00")
    assert state.value("brightness") == 37
    assert state.value("power") is True
    assert [state.value(("part", n)) for n in (1, 2, 3)] == [False, True, True]


@pytest.mark.parametrize(
    "sources",
    [
        "05 01 2c 42 07 b0 00 00 32 19 64 50",
        "42 07 b0 00 00 14 13 88 28 05 07 2c 0c 80 32 19 64 50",
    ],
)
def test_combined_connection_wire_and_records(sources: str) -> None:
    query = _frame("ac 03 04 41 a5 42 2c")
    assert intents.frames(MODEL, intents.Query(Read.BULK_STATUS)) == [query]
    assert tuple(reply_keys(MODEL, [query])) == (("bulk_status", 0),)
    bulk = BulkAssembly()
    bulk.ask(True)
    payload = bytes.fromhex(
        "07 11 10 00 01 02 03 04 05 06 07 01 00 0c 03 05 01 00 00"
        " 07 0d 11 01 02 03 04 05 06 01 02 03 04 05 06"
        f" 04 01 25 41 02 02 01 {sources}"
        " a5 11 03 32 01 02 03 ff ff ff ff ff ff ff ff ff ff ff ff"
        " 2c 02 ff ff"
    )
    for frame in bulk_frames(payload):
        reply = decode(MODEL, frame, bulk)
    assert isinstance(reply, Reply)
    assert reply.identity == {
        "firmware": "1.00.12",
        "hardware": "3.05.01",
        "wifi_firmware": "1.02.03",
        "wifi_hardware": "4.05.06",
    }
    assert reply.fields == {
        "brightness": 37,
        BRIGHTNESS_NUMBER: 37,
        "mode": ("static", None),
        "power_on_behaviour": 1,
        "power": True,
        ("part", 1): False,
        ("part", 2): True,
        ("part", 3): True,
        ("ripple_speed", 1): 50,
        ("white_kelvin", 3): 6500,
        ("white_level", 3): 80,
        ("level", 9): 50,
        ("colour", 9): (1, 2, 3),
    }


def test_independent_readback_and_restore() -> None:
    state = DeviceState(lambda: MODEL, False)
    _observe(state, "aa 05 2c")
    _observe(state, "aa a5 01" + " 0a 01 02 03" * 4)
    _observe(state, "aa a5 02" + " 0a 01 02 03" * 4)
    state.finish(state.request({("level", 9): 50, ("white_level", 3): 80, ("white_kelvin", 3): 6500}))
    _observe(state, "aa 42 d0 0c80 32 1964 50")
    assert not state.field(("level", 9)).confirmed
    assert state.field(("white_level", 3)).confirmed
    assert state.field(("white_kelvin", 3)).confirmed
    incomplete = state.baseline
    assert incomplete is None
    _observe(state, "aa a5 03 32 01 02 03 ff ff ff ff")
    assert state.field(("level", 9)).confirmed
    baseline = state.baseline
    assert baseline is not None
    writes = intents.frames(MODEL, intents.PutBack(intents.Snapshot(baseline)))
    assert _frame("33 05 2c 05 02 0a0a0a0a0a0a0a0a32") in writes
    assert _frame("33 05 2c 03 01 1964") in writes
    assert _frame("33 05 2c 01 03 32") in writes
    assert _frame("33 05 2c 03 02 50") in writes
    unknown = {key: value for key, value in baseline.items() if key != ("white_level", 3)}
    without = intents.frames(MODEL, intents.PutBack(intents.Snapshot(unknown)))
    assert without == [packet for packet in writes if packet != _frame("33 05 2c 03 02 50")]
    _observe(state, "aa 42 d0 0c80 32 0000 50")
    assert state.baseline is not None and ("white_kelvin", 3) not in state.baseline


@pytest.mark.parametrize(
    ("mask", "order", "target"),
    [("e0", [3, 1, 2], {1, 2}), ("d0", [2, 3, 1], {1, 3})],
)
def test_restore_releases_sources_before_enabling_replacements(mask, order, target) -> None:
    state = DeviceState(lambda: MODEL, False)
    _observe(state, "aa 05 2c")
    _observe(state, f"aa 42 {mask} 0000 32 1964 50")
    for group in (1, 2, 3):
        _observe(state, f"aa a5 {group:02x}" + " 32 01 02 03" * 4)
    baseline = state.baseline
    assert baseline is not None
    _observe(state, "ee 30 01 b0")
    enabled = {n for n in (1, 2, 3) if state.value(("part", n))}
    assert enabled == {2, 3}
    sent = []
    for frame in intents.frames(MODEL, intents.PutBack(intents.Snapshot(baseline))):
        if frame[:2] == bytes.fromhex("33 30"):
            source, on = frame[2:4]
            sent.append(source)
            if on:
                enabled.add(source)
            else:
                enabled.discard(source)
            assert len(enabled) <= 2
    assert sent == order
    assert enabled == target


@pytest.mark.parametrize("kelvin", [2699, 2700, 6500, 6501])
def test_bottom_observation_has_its_own_kelvin_bounds(kelvin: int) -> None:
    white = MODEL.light.white
    assert white is not None
    limits = replace(white.kelvin, low=3000, high=7000)
    light = replace(MODEL.light, white=replace(white, kelvin=limits))
    model = replace(MODEL, declarations=tuple(light if item is MODEL.light else item for item in MODEL.declarations))
    assert model.commands.kelvin == limits
    reply = decode(model, _frame(f"aa 42 b0 1964 32 {kelvin:04x} 64"))
    assert isinstance(reply, Reply)
    assert reply.fields["white_kelvin", 3] == (kelvin if 2700 <= kelvin <= 6500 else None)


def test_bottom_confirmation_requires_detail_not_flags() -> None:
    state = DeviceState(lambda: MODEL, False)
    intent = intents.SetOwn("white_kelvin", {"value": 5000})
    assert intents.frames(MODEL, intent) == [_frame("33 05 2c 03 01 1388")]
    assert intents.evidence(MODEL, intent) == Read.PARTS
    query = intents.frames(MODEL, intents.Query(Read.PARTS))
    assert query == [_frame("aa 42")]
    assert reply_keys(MODEL, query) == [("parts", 0)]
    state.finish(state.request({("white_kelvin", 3): 5000}))
    _observe(state, "ee 30 01 b0")
    assert state.value(("part", 3)) is True
    assert not state.field(("white_kelvin", 3)).confirmed
    _observe(state, "aa 42 b0 1388 32 1964 64")
    assert not state.field(("white_kelvin", 3)).confirmed
    _observe(state, "aa 42 b0 1964 32 1388 64")
    assert state.field(("white_kelvin", 3)).confirmed


@pytest.mark.parametrize("prefix", ["a3 58", "a3 5a", "a3 41 ff"])
def test_upload_result_offset(prefix: str) -> None:
    accepted = decode(MODEL, _frame(prefix + " 00 ff"))
    refused = decode(MODEL, _frame(prefix + " 01 00"))
    assert isinstance(accepted, Ack) and accepted.ok
    assert isinstance(refused, Ack) and not refused.ok


@pytest.mark.parametrize(("index", "side", "ripple"), [(0, 216, 40), (2, 244, 85)])
def test_compound_scene_speed_edits_both_engines(index: int, side: int, ripple: int) -> None:
    frames = intents.frames(MODEL, intents.Scene("meteor", index))
    [(_, data)] = uploads(frames)
    assert data[2:6] == bytes.fromhex("5a 00 9f 04")
    upload = parse(schema_root(MODEL.schema).UploadBody, data).body
    assert upload.side.records[0].body.colour_speed == side
    assert [record.body.movement_speed for record in upload.top.records] == [ripple] * 4


@pytest.mark.parametrize("index", [0, 1, 2])
def test_ripples_take_the_page_numbered_as_the_chosen_speed(index: int) -> None:
    def ripples(option: int | None) -> list[int]:
        [(_, data)] = uploads(intents.frames(MODEL, intents.Scene("mars", option)))
        return [r.body.movement_speed for r in parse(schema_root(MODEL.schema).UploadBody, data).body.top.records]

    assert MODEL.scenes is not None
    pages = {page.page: page.ripple_move for page in MODEL.scenes.by_name["mars"].speed_pages}
    expected = [pages[index][index]] * len(ripples(None)) if index in pages else ripples(None)
    assert ripples(index) == expected


@pytest.mark.parametrize("revision", [1, 2, 3])
def test_a_picked_white_keeps_its_temperature_on_the_top_and_side(revision: int) -> None:
    top, side = intents.frames(_model(revision), intents.SegmentColour(((tuple(range(1, 10)), (255, 174, 84)),)))
    assert top[:10] == bytes.fromhex("33 05 2c 01 01 ff ae 54 0a 8c")
    assert side[:10] == bytes.fromhex("33 05 2c 02 01 ff ae 54 0a 8c")


def test_pending_or_contradicted_colour_is_not_restored() -> None:
    state = DeviceState(lambda: MODEL, False)
    _observe(state, "aa 05 2c")
    state.finish(state.request({("colour", 9): 6500}))
    assert state.confirmed_colours() is None
    _observe(state, "aa a5 03 32 ff f9 fb")
    assert state.confirmed_colours() == [None] * 8 + [6500]
    _observe(state, "aa a5 03 32 00 00 ff")
    _observe(state, "aa a5 03 32 ff f9 fb")
    assert state.confirmed_colours() is None
    assert state.value(("colour", 9)) == 6500


def test_side_shows_a_temperature_only_when_every_section_reports_its_tint() -> None:
    state = DeviceState(lambda: MODEL, False)
    tint = "32 ff f9 fb " * 4
    _observe(state, f"aa a5 01 {tint}")
    _observe(state, f"aa a5 02 {tint}")
    _observe(state, "aa a5 03 32 ff f9 fb")
    assert [state.value(("colour", n)) for n in range(1, 10)] == [6500] * 9
    _observe(state, "aa a5 02 32 ff f9 fb 32 ff f9 fb 32 ff f9 fb 32 ff 00 00")
    assert [state.value(("colour", n)) for n in range(1, 9)] == [(255, 249, 251)] * 7 + [(255, 0, 0)]
    assert state.value(("colour", 9)) == 6500


def _tinted() -> DeviceState:
    state = DeviceState(lambda: MODEL, False)
    _observe(state, "aa 05 2c")
    _observe(state, "aa 42 e0 0000 32 1964 50")
    for group in (1, 2):
        _observe(state, f"aa a5 {group:02x}" + " 32 ff f9 fb" * 4)
    _observe(state, "aa a5 03 32 ff f9 fb")
    return state


def test_a_side_write_waiting_for_its_page_keeps_its_baseline() -> None:
    state = _tinted()
    red = {("colour", n): (255, 0, 0) for n in range(1, 9)}
    generations = state.request(red)
    state.start_evidence(generations)
    state.delivered(red)
    _observe(state, "aa a5 01" + " 32 ff 00 00" * 4)
    _observe(state, "aa a5 03 32 ff f9 fb")
    baseline = state.baseline
    assert baseline is not None
    assert baseline["colour", 5] == (255, 0, 0)


def test_another_page_leaves_a_confirmed_top_write_in_the_baseline() -> None:
    state = _tinted()
    red = {("colour", 9): (255, 0, 0)}
    generations = state.request(red)
    state.start_evidence(generations)
    state.confirm(generations)
    state.finish(generations)
    state.delivered(red)
    _observe(state, "aa a5 01" + " 32 ff f9 fb" * 4)
    baseline = state.baseline
    assert baseline is not None
    assert baseline["colour", 9] == (255, 0, 0)


@pytest.mark.parametrize(
    "lamp",
    [replace(lamp_for("H60B0"), model=_model(1), advertised={0x8803: b"\xec\x00\x01\x01"})],
    indirect=True,
)
async def test_source_exchange_sends_only_requested_switch(setup_entry, lamp) -> None:
    lamp.parts = [False, True, True]
    entry = await setup_entry("H60B0")
    device = entry.runtime_data.device
    lamp.written.clear()
    assert await device.commands.submit(intents.PartPower("top", True))
    assert [frame for frame in lamp.written if frame[0] == 0x33] == [_frame("33 30 01 01")]
    assert device.state.value(("part", 3)) is True


@pytest.mark.parametrize("lamp", ["H60B0"], indirect=True)
@pytest.mark.parametrize("on", [False, True])
async def test_direct_source_switch_checks_reported_count(setup_entry, lamp, on) -> None:
    lamp.parts = [not on, on, on]
    entry = await setup_entry("H60B0")
    device = entry.runtime_data.device
    lamp.written.clear()
    with pytest.raises(ValueError, match="source"):
        await device.commands.submit(intents.PartPower("top", on))
    assert not any(frame[0] == 0x33 for frame in lamp.written)
    assert device.state.value(("part", 1)) is not on


@pytest.mark.parametrize("lamp", ["H60B0"], indirect=True)
async def test_source_entities_confirm_separately(hass, setup_entry, lamp) -> None:
    entry = await setup_entry("H60B0")
    device = entry.runtime_data.device
    snapshot = device.static_snapshot()
    assert snapshot is not None
    combined = _frame("ac 03 04 41 a5 42 2c")
    assert [frame for frame in lamp.written if frame[0] in (0xAA, 0xAC)] == [combined, *MUSIC_GROUP_READS]
    lamp.written.clear()
    top = await call(hass, "light.govee_h60b0_nebula_light", brightness=153)
    assert not top.attributes.get("assumed_state")
    assert lamp.segments[8][0] == 60
    assert combined in lamp.written
    lamp.written.clear()
    bottom = await call(hass, "light.govee_h60b0_lower_light", color_temp_kelvin=4300, brightness=102)
    assert bottom.attributes["color_temp_kelvin"] == 4300
    assert not bottom.attributes.get("assumed_state")
    assert combined in lamp.written
    assert lamp.white_level == 40
    assert lamp.segments[8][0] == 60
    lamp.ripple_speed = 70
    await device.commands.submit(intents.PutBack(snapshot))
    assert (lamp.white_kelvin, lamp.white_level, lamp.ripple_speed) == (6500, 80, 50)
    assert lamp.segments[8][0] == 100


@pytest.mark.parametrize("lamp", ["H60B0"], indirect=True)
async def test_combined_connection_retries_missing_identity(setup_entry, lamp) -> None:
    lamp.bulk_omissions[7] = 1
    entry = await setup_entry("H60B0")
    combined = _frame("ac 03 04 41 a5 42 2c")
    assert [frame for frame in lamp.written if frame[0] in (0xAA, 0xAC)] == [
        combined,
        combined,
        *MUSIC_GROUP_READS,
    ]
    device = entry.runtime_data.device
    assert device.identity.firmware == lamp.speaks.firmware.decode()
    assert device.identity.hardware == lamp.speaks.hardware.decode()


@pytest.mark.parametrize("lamp", ["H60B0"], indirect=True)
@pytest.mark.parametrize(
    ("omitted", "intent", "field"),
    [
        (0x42, intents.SetOwn("white_level", {"value": 40}), ("white_level", 3)),
        (0xA5, intents.SegmentBrightness((9,), 60), ("level", 9)),
    ],
)
async def test_combined_readback_requires_its_own_fresh_record(setup_entry, lamp, omitted, intent, field) -> None:
    entry = await setup_entry("H60B0")
    device = entry.runtime_data.device
    before = device.state.field(field).observed
    lamp.bulk_omissions[omitted] = 20
    lamp.written.clear()

    assert not await device.submit(intent)
    assert device.state.field(field).observed == before
    assert not device.state.field(field).confirmed
    assert [frame for frame in lamp.written if frame[0] == 0xAC] == [
        _frame("ac 03 04 41 a5 42 2c"),
        _frame("ac 03 04 41 a5 42 2c"),
    ]
    assert not any(frame[:2] in (b"\xaa\x42", b"\xaa\xa5") for frame in lamp.written)


@pytest.mark.parametrize("lamp", ["H60B0"], indirect=True)
async def test_confirmed_source_intent_survives_reload(hass, setup_entry, lamp) -> None:
    entry = await setup_entry("H60B0")
    side = "light.govee_h60b0_sidelight"
    top = "light.govee_h60b0_nebula_light"
    await call(hass, top, color_temp_kelvin=6500)
    await call(hass, side, rgb_color=[255, 249, 251])
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(top).attributes["color_temp_kelvin"] == 6500
    assert hass.states.get(side).attributes["color_temp_kelvin"] == 6500
    baseline = entry.runtime_data.device.static_snapshot().appearance
    assert baseline["colour", 1] == 6500  # a picked white is sent, and kept, as that white
    assert baseline["colour", 9] == 6500
    lamp.segments[8] = (100, (0, 0, 255))
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(top).attributes["rgb_color"] == (0, 0, 255)


def test_a_source_write_needs_a_position() -> None:
    with pytest.raises(ValueError, match="source positions"):
        source_parts.palette(0, 50)


def test_desert_keeps_its_saved_speed_without_offering_steps() -> None:
    assert MODEL.scenes is not None
    scene = MODEL.scenes.by_name["desert"]
    assert scene.speed_options == 0
    assert not scene.accepts_speed(0)
    assert intents.preset_scene(MODEL, "desert").upload is not None
    content = catalogue_content(MODEL, scene)
    assert "speed_index" not in content
    assert intents.frames(MODEL, compile_content(MODEL, content).intent) == intents.frames(
        MODEL, intents.Scene("desert")
    )
    with pytest.raises(EffectError, match="speed index"):
        compile_content(MODEL, content | {"speed_index": 0})


def test_the_button_keeps_a_scene_at_the_first_speed_until_one_is_chosen() -> None:
    model = _model(3)
    untouched = intents.preset_scene(model, "meteor").upload
    chosen = intents.preset_scene(model, "meteor", intents.Scene("meteor", speed=2)).upload
    assert untouched is not None and chosen is not None
    # The first layer's colour speed and the ripple's speed: the catalogue's first option, then its third.
    assert bytes.fromhex("d814046a") in untouched.body and bytes.fromhex("0a02000128") in untouched.body
    assert bytes.fromhex("f414046a") in chosen.body and bytes.fromhex("0a02000155") in chosen.body


@pytest.mark.parametrize("lamp", ["H60B0"], indirect=True)
async def test_a_late_ack_between_frames_of_one_kind_does_not_abort_the_command(hass, lamp) -> None:
    product = lamp.speaks.model.product
    pacing = replace(product.pacing, reply=0.05, read=0.1)
    device = heard(Device(hass, ADDRESS, paced(product, pacing)))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    await device.refresh()
    before = len(lamp.written)
    lamp.ack_delay[Domain.colour_mode] = pacing.reply * 1.5

    await device.submit(intents.SegmentColourTemp((1, 9), 3000))

    assert sum(data[:2] == bytes((COMMAND_PREFIX, Domain.colour_mode)) for data in lamp.written[before:]) == 2
    assert len(lamp.clients) == 1
    await asyncio.sleep(pacing.reply * 2)  # the last acknowledgement arrives
    await device.link.release()
