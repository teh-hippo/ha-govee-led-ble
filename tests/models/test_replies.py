"""Each lamp's file owns its messages, and no reply is refused over a value the reference would read."""

import asyncio
from collections.abc import Iterator
from dataclasses import replace
from importlib import import_module
from pathlib import Path
from typing import Any, cast
from unittest.mock import patch

import pytest
import yaml  # type: ignore[import-untyped]

from custom_components.ha_govee_led_ble.models import registry
from custom_components.ha_govee_led_ble.models.product import Observation, Observations, Part, Resolved
from custom_components.ha_govee_led_ble.models.put_back import BRIGHTNESS_NUMBER
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import ACK, KelvinRange, ProtocolId, Read
from custom_components.ha_govee_led_ble.protocol.converters import BrightnessRegister
from custom_components.ha_govee_led_ble.protocol.frame import RefusedFrameError, guard, parse, schema_root
from custom_components.ha_govee_led_ble.protocol.transport import BulkAssembly, Transfer
from custom_components.ha_govee_led_ble.runtime import intents
from custom_components.ha_govee_led_ble.runtime.identity import COUNT_FALLBACK
from custom_components.ha_govee_led_ble.runtime.operations import requested_fields, segment_pages
from custom_components.ha_govee_led_ble.runtime.state import DeviceState
from custom_components.ha_govee_led_ble.runtime.status import (
    DAY_SYNC,
    SCENE_ASSIGNMENTS,
    Ack,
    FieldKey,
    Reply,
    decode,
    reply_keys,
)
from custom_components.ha_govee_led_ble.runtime.unexpected import UnexpectedMessages, explain, explain_combined
from tests.fake_lamp import bulk_frames, frame
from tests.identified import protocol_ids, resolve_for
from tests.models import check

MODELS_DIR = Path(registry.__file__).parent
# How bytes travel, and a colour's three bytes.
COMMON = {"framing", "upload", "upload16", "counted_upload", "standard_status"}
COMMON_TYPES = {"shared_values::rgb"}
MESSAGES = ("write", "upload_body", "word_indexed_upload_body", "counted_upload_body", "notify", "bulk_payload")
REPLIES = ("notify", "bulk_payload")
# What tells one message from another may refuse a frame; a value may not.
TELLS_MESSAGES_APART = {
    *("header", "domain", "report", "opcode", "selector", "setting", "mode", "group", "command", "discriminator"),
    *("prefix", "marker", "records"),
}


def _types(field: dict[str, Any]) -> Iterator[str]:
    kind = field.get("type")
    yield from [kind] if isinstance(kind, str) else map(str, kind["cases"].values()) if isinstance(kind, dict) else []


def _reached(types: dict[str, Any], entries: tuple[str, ...]) -> Iterator[tuple[str, dict[str, Any], list[str]]]:
    """Each field of the types those messages use, and the block types it names."""
    seen, waiting = set(), [name for name in entries if name in types]
    while waiting:
        if (name := waiting.pop()) in seen:
            continue
        seen.add(name)
        node = types[name]
        for field in (
            *node.get("seq", ()),
            *({"id": key, **value} for key, value in node.get("instances", {}).items()),
        ):
            heads = [used.split("(")[0].strip() for used in _types(field)]
            waiting.extend(head for head in heads if head in types)
            yield name, field, [head for head in heads if "::" in head and head not in COMMON_TYPES]


def _schema_types(folder: str) -> dict[str, Any]:
    text = (MODELS_DIR / folder / f"{folder}.ksy").read_text(encoding="utf-8")
    return cast(dict[str, Any], yaml.safe_load(text)["types"])


@pytest.mark.parametrize("sku", MODELS)
def test_a_lamp_owns_its_messages(sku: str) -> None:
    types = _schema_types(MODELS[sku].folder)
    borrowed = [
        f"{name}.{field['id']} uses {head}"
        for name, field, heads in _reached(types, MESSAGES)
        for head in heads
        if head.split("::")[0] not in COMMON
    ]
    refused = [
        f"{name}.{field['id']} refuses a value"
        for name, field, _heads in _reached(types, REPLIES)
        if field["id"] not in TELLS_MESSAGES_APART and field.keys() & {"valid", "contents"}
    ]
    assert borrowed + refused == []


@pytest.mark.parametrize("sku", MODELS)
@pytest.mark.parametrize("filler", [0x00, 0x01, 0x7F, 0xFF])
def test_no_mode_reply_breaks_the_decoder(sku: str, filler: int) -> None:
    pair = max(protocol_ids(MODELS[sku]))
    model = resolve_for(
        MODELS[sku],
        firmware="9.99.99",
        hardware="9.99.99",
        protocol=str(pair),
        wifi_firmware="9.99.99",
        wifi_hardware="9.99.99",
    )
    answers = decode(model, frame(0xAA, 0x05, 0x15, 0x01)) is not None  # one lamp only reports modes combined
    for mode in range(256):
        event = decode(model, frame(0xAA, 0x05, mode, *[filler] * 16))
        assert not answers or (isinstance(event, Reply) and "mode" in event.fields), mode


@pytest.mark.parametrize(
    ("sku", "reply", "fields"),
    [
        ("H8604", "aa 07 08 00 00 02 65 02 0b", {"hdmi_box_light": (False, 101, False, 9)}),
        ("H8604", "aa 07 08 00 00 01 00 00 00", {"hdmi_box_light": (True, 1, True, 0)}),
        ("H8604", "aa a9 0e 01 ff", {"video_saturation": 255}),
        ("H8604", "aa a9 01 01 65", {"video_sensitivity": 101}),
        ("H8604", "aa a9 05 04 0a 65 1e ff", {"colour_calibration": (10, 101, 30, 255)}),
        ("H8604", "aa a9 0c 03 02 2c 01", None),
        (
            "H6199",
            "aa ae 01 04 0a 65 1e ff",
            {"relative_brightness": (10, 101, 30, -1), "edge_count": 4, "retained_edge_pair": bytes(2)},
        ),
        ("H617A", "aa 06 31 2e 30 36 2e 30 30 00 41 42", {}),
    ],
)
def test_a_reported_value_beyond_the_command_limits_is_read(sku: str, reply: str, fields: Any) -> None:
    pair = max(protocol_ids(MODELS[sku]))
    model = resolve_for(
        MODELS[sku],
        firmware="9.99.99",
        hardware="3.02.01",
        protocol=str(pair),
        wifi_firmware="9.99.99",
        wifi_hardware="1.03.00",
    )
    if sku == "H8604":
        model = resolve_for(
            MODELS[sku],
            firmware="9.99.99",
            hardware="9.99.99",
            protocol=str(pair),
            wifi_firmware="2.02.11",
            wifi_hardware="2.01.11",
        )
    event = decode(model, frame(*bytes.fromhex(reply)))
    assert isinstance(event, Reply)
    if fields is not None:
        assert dict(event.fields) == fields
    if sku == "H617A":
        assert event.identity == {"firmware": "1.06.00"}


@pytest.mark.parametrize("protocol", ["1/1", "2/1", "3/1"])
@pytest.mark.parametrize(("raw", "brightness"), [(0x80, 1), (0xFF, 1), (0, 1), (1, 1), (100, 100), (101, 101)])
def test_hdmi_box_light_report_uses_signed_brightness(protocol: str, raw: int, brightness: int) -> None:
    model = resolve_for(MODELS["H8604"], protocol=protocol)
    event = decode(model, frame(0xAA, 7, 8, 0, 0, 1, raw, 0, 0))
    assert isinstance(event, Reply) and event.fields == {"hdmi_box_light": (True, brightness, True, 0)}


@pytest.mark.parametrize(
    ("sources", "error", "message"),
    [
        ((Observation("power"),) * 2, ValueError, "Duplicate report"),
        ((Observation("sections"),), TypeError, "Expected a section report"),
    ],
)
def test_inconsistent_section_reports_are_rejected(
    sources: tuple[Observation, ...], error: type[Exception], message: str
) -> None:
    model = resolve_for(MODELS["H60B0"], protocol="1/1")
    declarations = tuple(item for item in model.declarations if not isinstance(item, Observations))
    with pytest.raises(error, match=message):
        _ = replace(model, declarations=(*declarations, Observations(sources))).status


def test_source_white_requires_bottom_white_control() -> None:
    model = resolve_for(MODELS["H60B0"], protocol="1/1")
    declarations = tuple(
        replace(item, controls=replace(item.controls, white=None))
        if isinstance(item, Part) and item.key == "bottom"
        else item
        for item in model.declarations
    )
    assert check.parts(replace(model, declarations=declarations)) == [
        "source detail replies need ordered Kelvin bounds"
    ]


def test_bytes_after_the_last_segment_are_ignored() -> None:
    model = resolve_for(MODELS["H617A"], firmware="3.02.24", hardware="3.01.01", protocol="10/1")
    size = model.status.page_size
    last = -(-model.segments // size)
    event = decode(model, frame(0xAA, 0xA5, last, *range(1, 17)))
    assert isinstance(event, Reply) and event.fields
    assert max(key[1] for key in event.fields if isinstance(key, tuple)) == model.segments


@pytest.mark.parametrize(
    ("mode", "calm", "colour", "sent"),
    [
        ("rhythm", True, (0x11, 0x22, 0x33), "33 05 13 03 32 01 00 01 11 22 33"),
        ("rhythm", False, None, "33 05 13 03 32 00 00 00 ff 00 00"),
        ("rolling", None, (0x11, 0x22, 0x33), "33 05 13 06 32 00 00 01 11 22 33"),
        ("energetic", None, None, "33 05 13 05 32"),
    ],
)
def test_h8604_music_keeps_a_zero_before_the_fixed_colour(mode: str, calm: bool | None, colour: Any, sent: str) -> None:
    model = resolve_for(
        MODELS["H8604"],
        firmware="1.01.02",
        hardware="3.04.13",
        protocol="2/1",
        wifi_firmware="2.02.11",
        wifi_hardware="2.01.11",
    )
    (frame_sent,) = intents.frames(model, intents.MusicIntent(mode, sensitivity=50, calm=calm, colour=colour))
    assert frame_sent == frame(*bytes.fromhex(sent))


@pytest.mark.parametrize(
    ("sku", "protocol", "low", "high"),
    [("H70B1", 1, 2000, 9000), ("H7046", 1, 2700, 6500), ("H7046", 2, 2700, 6500), ("H7046", 3, 1000, 10000)],
)
def test_colour_temperature_range(sku: str, protocol: int, low: int, high: int) -> None:
    kelvin = resolve_for(MODELS[sku], firmware="1.01.26", hardware="1.00.00", protocol=f"1/{protocol}").commands.kelvin
    assert (kelvin.low, kelvin.high) == (low, high)


@pytest.mark.parametrize("count", [54, 55])
def test_h7046_section_requires_a_complete_string_even_when_count_arrives_last(count: int) -> None:
    model = _current("H7046")
    assembly = BulkAssembly()
    data = bytes((0xA5, 17, 1, 50)) + bytes(15) + bytes((0x40, 2, 0, count))
    reply = None
    for packet in bulk_frames(data):
        reply = decode(model, packet, assembly)
    assert isinstance(reply, Reply) and reply.fields["physical_ic_count"] == count
    assert reply.fields.get(("level", 1)) == (50 if count == 55 else None)


@pytest.mark.parametrize("payload", [b"", b"\x37"])
def test_h7046_truncated_count_cannot_establish_installed_length(payload: bytes) -> None:
    (packet,) = bulk_frames(bytes((0x40, len(payload))) + payload)
    assert decode(_current("H7046"), packet, BulkAssembly()) is None


@pytest.mark.parametrize(
    ("protocol", "firmware", "hardware"),
    [("2/1", "1.00.11", "3.08.01"), ("3/1", "1.00.12", "3.08.01"), ("3/1", "1.00.11", "3.08.02")],
)
def test_h618a_recovery_places_three_sections_per_page(protocol: str, firmware: str, hardware: str) -> None:
    model = resolve_for(MODELS["H618A"], protocol=protocol, firmware=firmware, hardware=hardware)
    assert segment_pages(model, range(1, 16)) == [1, 2, 3, 4, 5]
    for page in (2, 5):
        reply = decode(model, frame(0xAA, 0xA5, page, bytes((31, 1, 2, 3)) * 3))
        assert isinstance(reply, Reply)
        for section in range(page * 3 - 2, page * 3 + 1):
            assert reply.fields["colour", section] == (1, 2, 3)


def test_h618a_reads_the_four_sections_a_real_lamp_sent_per_page() -> None:
    # Received on 2026-12-31 after setting section n to (15n, 255 - 15n, 200 when n is even).
    received = (
        "aaa501640ff000641ee1c8012dd200013cc3c80e",
        "aaa502644bb400645aa5c864699600647887c80d",
        "aaa50364877800009669c800a55a0000b44bc868",
        "aaa50400c33c0000d22dc800e11e00000000003c",
    )
    levels = (100, 100, 1, 1, 100, 100, 100, 100, 100, 0, 0, 0, 0, 0, 0)
    model = resolve_for(MODELS["H618A"], protocol="3/1", firmware="1.00.11", hardware="3.08.01")
    assert segment_pages(model, range(1, 16)) == [1, 2, 3, 4]
    seen: dict[object, object] = {}
    for packet in received:
        reply = decode(model, bytes.fromhex(packet))
        assert isinstance(reply, Reply)
        seen |= reply.fields
    assert seen == {
        **{("colour", n): (15 * n, 255 - 15 * n, 0 if n % 2 else 200) for n in range(1, 16)},
        **{("level", n): level for n, level in enumerate(levels, 1)},
    }


def test_a_page_query_takes_the_next_page_reply_and_reads_the_page_it_carries() -> None:
    model = resolve_for(MODELS["H618A"], protocol="3/1", firmware="1.00.12", hardware="3.08.02")
    reply = decode(model, frame(0xAA, 0xA5, 5, bytes((31, 1, 2, 3)) * 3))
    assert isinstance(reply, Reply) and reply_keys(model, [frame(0xAA, 0xA5, 2)]) == [reply.key]
    assert {key for key in reply.fields if key[0] == "colour"} == {("colour", n) for n in (13, 14, 15)}


def test_h612a_counts_both_outputs_but_notifications_already_have_the_total() -> None:
    model = _current("H612A")
    query = decode(model, frame(0xAA, 0x40, 0, 8, 4, 0, 6, 3))
    report = decode(model, frame(0xEE, 0x22, 0, 14, 7))
    assert isinstance(query, Reply) and isinstance(report, Reply)
    assert query.identity == report.identity == {"physical_ic_count": "14"}
    assert query.key != report.key
    beyond = decode(model, frame(0xEE, 0x22, 0, 21))
    assert isinstance(beyond, Reply) and beyond.identity == {"physical_ic_count": "21"}


@pytest.mark.parametrize(("protocol", "firmware"), [(None, "1.06.00"), (None, "1.03.00"), ("1/1", "1.06.00")])
def test_h6127_sizes_its_sketch_to_the_reported_count_only_without_a_protocol_id_from_1_03_01(
    protocol: str | None, firmware: str
) -> None:
    model = resolve_for(MODELS["H6127"], protocol=protocol, firmware=firmware, hardware="1.00.03")
    report = decode(model, frame(0xEE, 0x22, 0, 45, 7))
    assert model.paint_count == 50
    sized = resolve_for(MODELS["H6127"], protocol=protocol, firmware=firmware, hardware="1.00.03", lights=45)
    if protocol is None and firmware == "1.06.00":
        assert isinstance(report, Reply) and report.identity == {"physical_ic_count": "45"}
        assert sized.paint_count == 45
    else:
        assert report is None
        assert sized.paint_count == 50


@pytest.mark.parametrize("count", [60, 200])
def test_h6127_without_a_protocol_id_sizes_its_sketch_beyond_the_nominal_count(count: int) -> None:
    model = resolve_for(MODELS["H6127"], protocol=None, firmware="1.06.00", hardware="1.00.03")
    report = decode(model, frame(0xEE, 0x22, *count.to_bytes(2, "big"), 7))
    assert isinstance(report, Reply) and report.identity == {"physical_ic_count": str(count)}
    sized = resolve_for(MODELS["H6127"], protocol=None, firmware="1.06.00", hardware="1.00.03", lights=count)
    assert sized.paint_count == count


@pytest.mark.parametrize("counts", [(0x20, 0, 8, 0, 6, 3), (0, 8, 4, 0x10, 0, 3)])
def test_h612a_reads_neither_count_nor_sections_from_a_count_of_0x1000_or_more(counts: tuple[int, ...]) -> None:
    reply = decode(_current("H612A"), frame(0xAA, 0x40, *counts))
    assert isinstance(reply, Reply) and (reply.fields, reply.read_sections) == ({}, None)
    assert set(reply.identity) == {COUNT_FALLBACK}


def test_h607c_brightness_report_is_its_second_byte() -> None:
    model = resolve_for(MODELS["H607C"], firmware="3.02.01", hardware="3.04.01", protocol="2/1")
    event = decode(model, frame(0xEE, 0x20, 0x02, 0x3C))
    assert isinstance(event, Reply) and event.fields == {"brightness": 60, BRIGHTNESS_NUMBER: 60}


@pytest.mark.parametrize(("calm", "style"), [(True, 0), (False, 1)])
def test_h6199_protocol_1_1_rhythm_style(calm: bool, style: int) -> None:
    model = resolve_for(MODELS["H6199"], firmware="1.07.02", hardware="1.00.01", protocol="1/1")
    (sent,) = intents.frames(model, intents.MusicIntent("rhythm", sensitivity=50, calm=calm))
    assert sent[:6] == bytes([0x33, 0x05, 0x0C, 0x05, 50, style])


@pytest.mark.parametrize(
    ("packet", "expected"),
    [
        ("ee30ff95000000000000000000000000000000b4", (True, False, True, False)),
        ("ee30006a9900000000000000000000000000002d", (False, True, False, True)),
    ],
)
@pytest.mark.parametrize("lamp", ["h607c", "h60b2"])
def test_packed_report_ignores_byte_two_and_upper_bits(lamp: str, packet: str, expected: tuple[bool, ...]) -> None:
    status = parse(schema_root(lamp).Notify, bytes.fromhex(packet), 1, 1).body.body.switches
    own_flag, *parts = expected
    assert (status.part_0, status.part_1, status.part_2) == tuple(parts)
    assert status.is_on is (any(parts[:2]) if lamp == "h607c" else own_flag)


@pytest.mark.parametrize(
    ("sku", "protocol", "reply", "mode"),
    [
        ("H6117", (1, 1), "aa 05 01 01 32 11 22 33", ("music", 1)),
        ("H6072", (1, 1), "aa 05 14 01 0f a0", ("static", 4000)),
        ("H60B0", (1, 1), "aa 05 2c", ("static", None)),
        ("H6199", (1, 1), "aa 05 0b 01 0f a0", ("static", 4000)),
        ("H6181", (10, 1), "aa 05 13 00 25 00 01 11 22 33", ("music", 0)),
        ("H6181", (10, 2), "aa 05 13 01 25 00 00", ("music", 0)),
    ],
)
def test_named_mode_observations(sku: str, protocol: tuple[int, int], reply: str, mode: tuple[str, int | None]) -> None:
    model = resolve_for(MODELS[sku], firmware="1.00.01", hardware="1.00.00", protocol=str(ProtocolId(*protocol)))
    received = frame(*bytes.fromhex(reply))
    event = decode(model, received)
    assert isinstance(event, Reply) and event.fields["mode"] == mode
    assert explain(model, received) is None


_NAME_CHOSEN_STRIPS = ("H6138", "H6139", "H613B", "H613C", "H613D", "H613E", "H6159")


def _unstyled_id(sku: str) -> ProtocolId | None:
    """The listed ID whose rules reply without a style byte; None for a product that chooses them by name."""
    return min(protocol_ids(MODELS[sku]) & {ProtocolId(1, 1), ProtocolId(0xFFFF, 0xFF)}, default=None)


@pytest.mark.parametrize(
    "sku",
    [
        *"H6006 H600A H600B H601C H6022".split(),
        *"H6159 H6179 H617A H617C H617E H617F H6181 H6182 H618A H6195 H619A H61E5 H61F5".split(),
    ],
)
def test_hardware_text_with_or_without_query_tag(sku: str) -> None:
    model = resolve_for(MODELS[sku])
    for prefix in (b"", b"\x03"):
        packet = frame(0xAA, 7, prefix, b"1.02.03\0ignored")
        assert decode(model, packet) == Reply(("hardware", 0), identity={"hardware": "1.02.03"})
        assert decode(model, packet[:-1]) is None
        assert decode(model, packet[:-1] + bytes([packet[-1] ^ 1])) is None
        assert decode(model, frame(0xAA, 7, prefix)) == Reply(("hardware", 0))
    if sku in {"H6006", "H600A", "H600B", "H601C", "H6159", "H6179", "H6195"}:
        assert decode(model, frame(0xAA, 7, 2, b"12345678")) == Reply(("hardware", 2))


@pytest.mark.parametrize("sku", [*_NAME_CHOSEN_STRIPS, "H6179", "H6181", "H6182", "H6195"])
def test_device_music_selection_is_acknowledged_but_reported_by_style(sku: str) -> None:
    pairs = [(2, 1)] if sku in {"H6159", "H6182", "H6195"} else [(10, 1), (10, 2)]
    for pair in pairs:
        model = resolve_for(MODELS[sku], firmware="2.03.99", hardware="3.01.00", protocol=str(ProtocolId(*pair)))
        for code, style, expected in ((1, 0, 0), (0, 1, 1), (48, 0, 0), (49, 2, 1), (255, 255, 1)):
            for selector in (3, 12, 14, 17, 19):
                packet = frame(0xAA, 5, selector, code, 50, style, 1, 17, 34, 51)
                event = decode(model, packet)
                assert isinstance(event, Reply) and event.fields["mode"] == ("music", expected)
                assert event.inline_music and event.inline_music.style == style
                assert event.inline_music.colour == (17, 34, 51)
                assert explain(model, packet) is None
        soft = intents.MusicIntent("soft", 50)
        assert intents.frames(model, soft) == [frame(0x33, 5, 0x13, 1, 50)]
        assert intents.evidence(model, soft) == ACK
        for hardware, expected, evidence in (
            ("2.01.00", 1, Read.COLOUR_MODE),
            ("3.04.00", 0, ACK),
            ("3.05.00", 1, Read.COLOUR_MODE),
        ):
            current = resolve_for(MODELS[sku], firmware="2.04.00", hardware=hardware, protocol=str(ProtocolId(*pair)))
            event = decode(current, frame(0xAA, 5, 0x13, 1, 50, 0))
            assert isinstance(event, Reply) and event.fields["mode"] == ("music", expected)
            assert intents.evidence(current, soft) == evidence


_RED_AND_LEVEL = (("colour", (255, 0, 0)), ("level", 50))
_STRIP_PAGE = ("H612A", "H6144", "H617A", "H617C", "H617E", "H617F", "H618A", "H619A")
_REMAPPED_STRIPS = ("H6102", "H6117", "H6125", "H6127")
_BULB_PAGE = ("H6006", "H6008", "H600A", "H600B", "H601C")


def _current(sku: str) -> Resolved:
    base = MODELS[sku]
    versions = {"wifi_firmware": "2.04.00", "wifi_hardware": "3.02.01"}
    return resolve_for(base, firmware="2.04.00", hardware="3.02.01", protocol=str(max(protocol_ids(base))), **versions)


@pytest.mark.parametrize(
    ("protocol", "own_page"),
    [("10/3", False), ("1/1", True), ("1/2", True), ("10/1", True), ("10/2", True)],
)
def test_h6125_before_1_03_01_follows_the_page(protocol: str, own_page: bool) -> None:
    model = resolve_for(MODELS["H6125"], protocol=protocol, firmware="1.03.00", hardware="1.00.01")
    zero = decode(model, frame(0xEE, 0x20, 0))
    assert zero == Reply(("report", 0x20), {"brightness": 0 if own_page else 1, BRIGHTNESS_NUMBER: 0})
    for selector in (0x11, 0x13, 0x15):
        event = decode(model, frame(0xAA, 5, selector, bytes(4)))
        assert isinstance(event, Reply)
        assert (event.fields.get("mode") == ("unknown", None)) is own_page


def test_bar_brightness_starts_at_one() -> None:
    model = _current("H6042")
    for level in (0, 1, 50):
        reply = decode(model, frame(0xAA, 4, level))
        assert isinstance(reply, Reply) and reply.fields["brightness"] == max(1, level)


@pytest.mark.parametrize("sku", [*_BULB_PAGE, *_STRIP_PAGE, *_REMAPPED_STRIPS])
def test_brightness_notification_floors_zero_but_query_preserves_it(sku: str) -> None:
    model = _current(sku)
    assert decode(model, frame(0xAA, 4, 0)) == Reply((Read.BRIGHTNESS, 0), {"brightness": 0, BRIGHTNESS_NUMBER: 0})
    floored = decode(model, frame(0xEE, 0x20, 0))
    assert isinstance(floored, Reply) and floored.fields["brightness"] == 1


@pytest.mark.parametrize(
    ("sku", "protocol"),
    [
        ("H6159", "2/1"),
        ("H6179", "10/1"),
        ("H6179", "10/2"),
        ("H6182", "2/1"),
        *(
            (sku, protocol)
            for sku in ("H6138", "H6139", "H613B", "H613C", "H613D", "H613E")
            for protocol in ("10/1", "10/2")
        ),
    ],
)
def test_remapped_brightness_notification_floors_only_zero(sku: str, protocol: str) -> None:
    model = resolve_for(MODELS[sku], protocol=protocol, firmware="2.04.00", hardware="3.01.00")
    for raw in (0, 1, 50, 100):
        assert decode(model, frame(0xAA, 4, raw)) == Reply(
            (Read.BRIGHTNESS, 0), {"brightness": raw, BRIGHTNESS_NUMBER: raw}
        )
        reported = decode(model, frame(0xEE, 0x20, raw))
        assert isinstance(reported, Reply) and reported.fields["brightness"] == max(1, raw)


@pytest.mark.parametrize(
    ("sku", "protocol", "hardware", "maximum", "notified_zero"),
    [
        ("H6159", None, "1.00.02", 254, 1),
        ("H6179", "1/1", "1.00.02", 254, 1),
        ("H6182", None, "1.00.02", 254, 1),
        ("H6182", None, "2.00.00", 100, 1),
    ],
)
def test_non_gbk_brightness_keeps_its_controller_conversion(
    sku: str, protocol: str | None, hardware: str, maximum: int, notified_zero: int
) -> None:
    model = resolve_for(MODELS[sku], protocol=protocol, firmware="1.07.00", hardware=hardware)
    assert decode(model, frame(0xAA, 4, 0)) == Reply((Read.BRIGHTNESS, 0), {"brightness": 0, BRIGHTNESS_NUMBER: 0})
    floored = decode(model, frame(0xEE, 0x20, 0))
    assert isinstance(floored, Reply) and floored.fields["brightness"] == notified_zero
    assert decode(model, frame(0xAA, 4, maximum)) == Reply(
        (Read.BRIGHTNESS, 0), {"brightness": 100, BRIGHTNESS_NUMBER: maximum}
    )
    assert decode(model, frame(0xEE, 0x20, maximum)) == Reply(
        ("report", 0x20), {"brightness": 100, BRIGHTNESS_NUMBER: maximum}
    )


@pytest.mark.parametrize(
    ("sku", "protocol", "advertised", "hardware"),
    [
        ("H6053", "1/1", True, None),
        ("H6199", "1/1", True, None),
        ("H6102", "1/1", True, "1.00.01"),
        ("H6117", "1/1", True, "1.00.01"),
        ("H6125", "10/1", True, "1.00.01"),
        ("H6127", "10/1", True, "1.00.01"),
        ("H6144", "1/1", True, "1.00.01"),
        ("H6138", None, False, "1.00.01"),
        ("H613B", "65535/255", True, "1.00.01"),
        ("H6181", None, False, "1.00.01"),
        ("H6195", "1/1", True, "1.00.01"),
    ],
)
def test_a_zero_brightness_register_queries_as_zero(
    sku: str, protocol: str | None, advertised: bool, hardware: str | None
) -> None:
    model = resolve_for(MODELS[sku], protocol=protocol, firmware="1.07.00", hardware=hardware)
    brightness = model.light.brightness
    assert brightness is not None and isinstance(brightness.scale, BrightnessRegister)
    assert decode(model, frame(0xAA, 4, 0)) == Reply((Read.BRIGHTNESS, 0), {"brightness": 0, BRIGHTNESS_NUMBER: 0})


def test_h6102_below_1_03_01_ignores_unasked_reports() -> None:
    model = resolve_for(MODELS["H6102"], protocol="1/1", firmware="1.03.00", hardware="1.00.01")
    assert decode(model, frame(0xEE, 0x20, 0x80)) is None
    assert decode(model, frame(0xAA, 4, 0x80)) is not None


@pytest.mark.parametrize("sku", MODELS)
def test_a_mode_is_named_only_where_the_model_describes_it(sku: str) -> None:
    model = _current(sku)
    for mode in range(256):
        reply = frame(0xAA, 5, mode, 1, 0x0B, 0xB8)
        event, found = decode(model, reply), explain(model, reply)
        if isinstance(event, Reply) and found is not None and found.reportable:
            assert event.fields["mode"] == ("unknown", None), hex(mode)


# Current standalone observations, independent of the commands each lamp accepts.
_STATIC_REPLIES = {
    (0x0D,): ("H6022", "H6093", "H70B1"),
    (0x15,): (
        "H1A42",
        "H1A43",
        "H1AB2",
        "H6042",
        "H605C",
        "H607C",
        "H6097",
        "H6099",
        "H61E5",
        "H61F5",
        "H66A0",
        "H7020",
        "H7025",
        "H7029",
        "H7046",
        "H705A",
        "H705F",
        "H70C2",
        "H8604",
    ),
    (0x02, 0x0D, 0x14, 0x15): (*_NAME_CHOSEN_STRIPS, "H6179", "H6181", "H6182", "H6195"),
    (0x0B, 0x15): ("H6125", "H6199"),
    (0x0D, 0x15): ("H1771", "H6020", "H6046", "H6053", "H60A1", "H60A4", "H60A6"),
    (0x0D, 0x2C): ("H60B0",),
    (0x14, 0x15): ("H6072", "H6076", "H60B2"),
    (0x02, 0x0B, 0x0D, 0x15): ("H6102", "H6117", "H6127"),
    (0x02, 0x0B, 0x0D, 0x14, 0x15): (*_BULB_PAGE, *_STRIP_PAGE),
}


@pytest.mark.parametrize("sku", MODELS)
def test_standalone_static_observations(sku: str) -> None:
    (expected,) = (selectors for selectors, skus in _STATIC_REPLIES.items() if sku in skus)
    for model in MODELS[sku].variants:
        observed = []
        for selector in range(256):
            event = decode(model, frame(0xAA, 5, selector, bytes(4)))
            if isinstance(event, Reply) and isinstance(mode := event.fields.get("mode"), tuple) and mode[0] == "static":
                observed.append(selector)
        explicit = (0x02, 0x0D, 0x14, 0x15)
        later = sku in _REMAPPED_STRIPS and not model.status.unused_modes
        wanted = explicit if later or sku in (*_STRIP_PAGE, *_BULB_PAGE) else expected
        if sku == "H6125" and 0x15 in model.status.unused_modes:
            wanted = (0x0B,)
        assert tuple(observed) == wanted


@pytest.mark.parametrize(
    "sku",
    [
        "H1A42",
        "H1A43",
        "H1AB2",
        "H605C",
        "H607C",
        "H6072",
        "H6076",
        "H61E5",
        "H61F5",
        "H705A",
        "H705F",
        "H70C2",
        "H70B1",
    ],
)
def test_unrecognised_static_layout_does_not_confirm_colour(sku: str) -> None:
    selector = 0x15 if sku == "H70B1" else 0x0D
    event = decode(_current(sku), frame(0xAA, 5, selector, 1, 2, 3, 0x0B, 0xB8))
    assert isinstance(event, Reply)
    assert event.fields == {"mode": ("unknown", None)}


@pytest.mark.parametrize("sku", ["H7020", "H7029"])
def test_outdoor_string_mode_reply_names_its_temperature(sku: str) -> None:
    reply = decode(_current(sku), frame(0xAA, 5, 0x15, 1, 0x0F, 0xA0))
    assert reply == Reply(("colour_mode", 0), {"mode": ("static", 4000)})


@pytest.mark.parametrize("sku", _BULB_PAGE)
@pytest.mark.parametrize("protocol", ["1/1", "2/1"])
def test_bulb_picker_preserves_rgb_and_only_pairs_in_range(sku: str, protocol: str) -> None:
    model = resolve_for(MODELS[sku], protocol=protocol)
    for rgb, tail in (("ffa957", "0a8cffae54"), ("fff9fd", "0000000000")):
        red, green, blue = bytes.fromhex(rgb)
        assert intents.frames(model, intents.Colour((red, green, blue))) == [
            frame(0x33, 5, 0x0D, bytes.fromhex(rgb + tail))
        ]


@pytest.mark.parametrize("sku", _BULB_PAGE)
@pytest.mark.parametrize("tag", [0x02, 0x0B, 0x0D, 0x15])
def test_negative_bulb_temperature_selects_companion_not_direct_rgb(sku: str, tag: int) -> None:
    model = _current(sku)
    reply = decode(model, frame(0xAA, 5, tag, bytes.fromhex("112233ffff445566")))
    kind = "colour_fallback" if tag == 0x0B else "static"
    assert reply == Reply(("colour_mode", 0), {"mode": (kind, -1), ("colour", 1): (68, 85, 102)})
    state = DeviceState(lambda: model, section_pages_report_static_appearance_in_any_mode=False)
    state.observe({("colour", 1): (255, 0, 0), "mode": ("static", 0)})
    state.observe(reply.fields)
    assert state.baseline is not None
    (colour,) = intents.frames(model, intents.PutBack(intents.Snapshot(state.baseline)))
    expected = "33050dff00000000" if tag == 0x0B else "33050d4455660000"
    assert colour[:8] == bytes.fromhex(expected)


@pytest.mark.parametrize(
    "sku",
    (
        "H1A42 H1A43 H1AB2 H605C H6072 H6076 H607C H6097 H6099 H60A1 H60A4 H6199 H61E5 H61F5 "
        "H66A0 H7020 H7025 H7029 H705A H705F H70C2 H8604"
    ).split(),
)
def test_negative_section_temperature_never_becomes_a_high_white(sku: str) -> None:
    for model in MODELS[sku].variants:
        event = decode(model, frame(0xAA, 5, 0x15, 1, 255, 255))
        assert isinstance(event, Reply) and event.fields == {"mode": ("static", -1)}


@pytest.mark.parametrize("sku", ["H6199", "H705A", "H705F"])
def test_reported_group_scenes_do_not_grant_the_editor(sku: str) -> None:
    model = resolve_for(MODELS[sku], firmware="1.00.00", hardware="1.00.00", protocol="1/1")
    packet = frame(0xAA, 5, 0x47, bytes.fromhex("ff ff 01 00 00 00 02 00 03 00 00 80"))
    event = decode(model, packet)
    assert isinstance(event, Reply) and event.fields["mode"] == ("scene_groups", -1)
    assert event.fields[SCENE_ASSIGNMENTS] == (1, 0, 2, 3, -32768)
    assert explain(model, packet) is None
    assert not model.scene_groups_enabled
    assert intents.resumed(model, event.fields["mode"], event.fields.get) is None


@pytest.mark.parametrize("sku", ["H605C", "H6099", "H66A0", "H70C2", "H8604"])
def test_music_indicator_without_a_selection_cannot_name_a_preset(sku: str) -> None:
    model = _current(sku)
    packet = frame(0xAA, 5, 0x16, 3, 0, 50)
    reply = decode(model, packet)
    assert isinstance(reply, Reply) and reply.fields == {"mode": ("music", None)}
    assert explain(model, packet) is None


@pytest.mark.parametrize("sku", ["H6072", "H6076", "H60B2"])
def test_floor_external_music_code_is_not_an_onboard_selection(sku: str) -> None:
    model = resolve_for(MODELS[sku], firmware="1.00.07", hardware="3.05.00", protocol="1/1")
    packet = frame(0xAA, 5, 0x16, 0x34, 0x12, 50)
    reply = decode(model, packet)
    assert isinstance(reply, Reply) and reply.fields == {"mode": ("music", None)}
    body = parse(schema_root(model.schema).Notify, packet, model.segments, model.status.segment_group_size).body.body
    assert body.mode_body.external_id == 0x1234
    assert intents.resumed(model, reply.fields["mode"], reply.fields.get) is None


@pytest.mark.parametrize(
    ("sku", "body", "expected"),
    [
        ("H6076", "14 01", ("static", None)),
        ("H6076", "15 01 0f a0", ("static", None)),
        ("H6076", "0f 4b 63", ("music", 75)),
        ("H6076", "16 34 12", ("music", None)),
        ("H7046", "15 01 0f a0", ("static", None)),
        ("H60A6", "15 01 ff ff", ("static", 0)),
        ("H60A6", "15 01 0f a0", ("static", 4000)),
        ("H60A6", "15 00 0f a0", ("static", 0)),
        ("H60A6", "0d 01 02 03 ff ff", ("static", 0)),
    ],
)
def test_combined_mode_records_use_their_own_colour_and_music_layout(sku, body, expected) -> None:
    record = bytes.fromhex(body)
    (packet,) = bulk_frames(bytes([5, len(record)]) + record)
    reply = decode(_current(sku), packet, BulkAssembly())
    assert isinstance(reply, Reply) and reply.fields["mode"] == expected


@pytest.mark.parametrize("selector", [0x0C, 0x0F])
def test_unrecognised_camera_music_cannot_confirm_a_selection(selector: int) -> None:
    event = decode(_current("H605C"), frame(0xAA, 5, selector, 3, 50))
    assert isinstance(event, Reply) and event.fields == {"mode": ("unknown", None)}


def test_external_video_has_no_invented_settings() -> None:
    event = decode(_current("H70C2"), frame(0xAA, 5, 0, 1, 2, 3))
    assert isinstance(event, Reply) and event.fields == {"mode": ("video", None)}


def test_curtain_negative_temperature_keeps_direct_rgb() -> None:
    event = decode(_current("H70B1"), frame(0xAA, 5, bytes.fromhex("0d 11 22 33 ff ff 44 55 66")))
    assert isinstance(event, Reply)
    assert event.fields == {"mode": ("static", -1), ("colour", 1): (17, 34, 51)}


@pytest.mark.parametrize(("temperature", "expected"), [(b"\x0b\xb8", 3000), (b"\xff\xff", 0)])
def test_ceiling_whole_colour_uses_only_positive_temperature(temperature: bytes, expected: int) -> None:
    event = decode(_current("H60A1"), frame(0xAA, 5, 0x0D, 1, 2, 3, temperature))
    assert isinstance(event, Reply)
    assert event.fields["mode"] == ("static", expected)


@pytest.mark.parametrize("sku", _STRIP_PAGE)
@pytest.mark.parametrize("mode", [0x02, 0x0B, 0x0D, 0x15])
def test_strips_read_every_static_mode_with_one_layout(sku: str, mode: int) -> None:
    model = _current(sku)
    kind = "colour_fallback" if mode == 0x0B else "static"
    event = decode(model, frame(0xAA, 5, mode, 1, 0x0B, 0xB8))
    assert isinstance(event, Reply) and event.fields["mode"] == (kind, 3000)
    state = DeviceState(lambda: model, section_pages_report_static_appearance_in_any_mode=False)
    state.observe(event.fields, source=event.key[0])
    assert state.value(("colour", 1)) == (255, 185, 105)
    negative = decode(model, frame(0xAA, 5, mode, 1, 255, 255))
    assert isinstance(negative, Reply) and negative.fields["mode"] == (kind, -1)


@pytest.mark.parametrize("sku", [*_STRIP_PAGE, *_BULB_PAGE, *_REMAPPED_STRIPS])
def test_shared_page_distinguishes_music_and_static_without_colour(sku: str) -> None:
    for model in MODELS[sku].variants:
        if sku in _REMAPPED_STRIPS and model.status.unused_modes:
            continue
        for selector in (0x03, 0x0C, 0x0E, 0x11, 0x13):
            packet = frame(0xAA, 5, selector, 7, 50)
            event = decode(model, packet)
            assert isinstance(event, Reply) and event.fields == {"mode": ("music", 7)}
            assert explain(model, packet) is None
        packet = frame(0xAA, 5, 0x14, 1, 0x0B, 0xB8, 0x0F, 0xA0)
        event = decode(model, packet)
        assert isinstance(event, Reply) and event.fields["mode"] == ("static", None)
        assert event.fields.get(("colour", 1)) is None
        assert explain(model, packet) is None


@pytest.mark.parametrize("sku", _REMAPPED_STRIPS)
@pytest.mark.parametrize("firmware", ["1.04.00", "1.06.00"])
def test_shared_strip_keeps_mode_tint_until_fresh_rgb(sku: str, firmware: str) -> None:
    model = resolve_for(MODELS[sku], firmware=firmware, hardware="1.00.03", protocol="1/1")
    state = DeviceState(lambda: model, model.product.connection.section_pages_report_static_appearance_in_any_mode)

    def observe(packet: bytes) -> None:
        reply = decode(model, packet)
        assert isinstance(reply, Reply)
        state.observe(reply.fields, source=reply.key[0])

    page = (
        frame(0xAA, 0xA2, 1, bytes((1, 2, 3)) * 4)
        if firmware == "1.04.00"
        else frame(0xAA, 0xA5, 1, bytes((31, 1, 2, 3)) * 3)
    )
    observe(page)
    assert state.value(("colour", 1)) == (1, 2, 3)
    observe(frame(0xAA, 5, 0x15, 1, 0x0F, 0xA0))
    assert state.field(("colour", 1)).observed == (1, 2, 3)
    observe(page)
    assert state.value(("colour", 1)) == (255, 213, 161)
    assert state.field(("colour", 1)).observed == (1, 2, 3)
    if firmware == "1.06.00":
        assert state.value(("level", 1)) == 31
    observe(frame(0xAA, 5, 0x15, 1, 0, 0))
    assert state.value(("colour", 1)) is None
    observe(page)
    assert state.value(("colour", 1)) == (1, 2, 3)


def test_dedicated_h6117_reader_keeps_page_rgb_without_synthesising_tint() -> None:
    model = resolve_for(MODELS["H6117"], firmware="1.03.18", hardware="1.00.01", protocol="1/1")
    state = DeviceState(lambda: model, model.product.connection.section_pages_report_static_appearance_in_any_mode)
    state.observe({"mode": ("static", 4000)}, source=Read.COLOUR_MODE)
    assert state.value(("colour", 1)) is None
    page = decode(model, frame(0xAA, 0xA2, 1, bytes((1, 2, 3)) * 4))
    assert isinstance(page, Reply)
    state.observe(page.fields, source=page.key[0])
    assert state.value(("colour", 1)) == (1, 2, 3)


@pytest.mark.parametrize("sku", _REMAPPED_STRIPS)
def test_strip_mode_reader_changes_only_at_the_controller_boundary(sku: str) -> None:
    if sku == "H6117":
        before, after = ("1.03.18", "1.00.01"), ("1.03.00", "1.00.02")
    else:
        before, after = ("1.03.00", "1.00.03"), ("1.03.01", "1.00.03")
    for pair in protocol_ids(MODELS[sku]):
        before_boundary = resolve_for(MODELS[sku], firmware=before[0], hardware=before[1], protocol=str(pair))
        shared = resolve_for(MODELS[sku], firmware=after[0], hardware=after[1], protocol=str(pair))
        shared_before_boundary = sku in {"H6125", "H6127"} and pair == (10, 3)
        for selector in (0x02, 0x0B, 0x0D, 0x15):
            packet = frame(0xAA, 5, selector, 1, 0x0B, 0xB8)
            expected = ("colour_fallback" if selector == 0x0B else "static", 3000)
            assert decode(shared, packet) == Reply(("colour_mode", 0), {"mode": expected})
            if shared_before_boundary:
                reply = decode(before_boundary, packet)
                assert isinstance(reply, Reply) and reply.fields["mode"] == expected
                assert reply.fields.get(("colour", 1)) == (3000 if sku == "H6127" else None)
            elif sku == "H6125" and selector in (0x02, 0x0D):
                assert explain(before_boundary, packet) is not None
        for selector in (0x0E, 0x14):
            packet = frame(0xAA, 5, selector, 7, 50)
            assert (explain(before_boundary, packet) is None) == shared_before_boundary
            assert explain(shared, packet) is None
        packet = frame(0xAA, 5, 0x07, 1, 50)
        assert decode(shared, packet) == Reply(("colour_mode", 0), {"mode": ("unknown", None)})
        assert explain(shared, packet) is not None


@pytest.mark.parametrize("sku", _BULB_PAGE)
@pytest.mark.parametrize("mode", [0x02, 0x0B, 0x0D, 0x15])
def test_bulbs_read_the_colour_in_every_static_mode(sku: str, mode: int) -> None:
    model = _current(sku)
    for body, colour in (("11 22 33", (0x11, 0x22, 0x33)), ("ff ff ff 0f a0 ff d1 a3", 4000)):
        event = decode(model, frame(0xAA, 5, mode, bytes.fromhex(body)))
        assert isinstance(event, Reply)
        assert event.fields["mode"][0] == ("colour_fallback" if mode == 0x0B else "static")  # type: ignore[index]
        assert event.fields["colour", 1] == colour


@pytest.mark.parametrize("lamp", _BULB_PAGE, indirect=True)
def test_static_indicator_does_not_restore_the_bulbs_previous_colour(listening_device, lamp) -> None:
    device, notify = listening_device
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    notify(frame(0xAA, 5, 0x0D, 10, 20, 30))
    assert device.static_snapshot() is not None
    notify(frame(0xAA, 5, 0x11, 7, 50))
    notify(frame(0xAA, 5, 0x14, 10, 20, 30))
    assert device.state.value("mode") == ("static", None)
    assert device.state.value(("colour", 1)) is None
    assert device.static_snapshot() is None


@pytest.mark.parametrize("lamp", _STRIP_PAGE, indirect=True)
def test_static_temperature_survives_page_colours_until_a_new_colour(listening_device, lamp) -> None:
    device, notify = listening_device
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    page = frame(0xAA, 0xA5, 1, bytes((31, 1, 2, 3)) * lamp.speaks.group_size)
    notify(frame(0xAA, 5, 0x0B, 1, 0x0F, 0xA0))
    notify(frame(0xAA, 5, 0x13, 1, 50))
    notify(page)
    assert device.state.value(("colour", 1)) == (255, 213, 161)
    notify(frame(0xAA, 5, 0x14))
    notify(page)
    assert device.state.value(("colour", 1)) == (255, 213, 161)
    assert device.state.value(("level", 1)) == 31
    notify(frame(0xAA, 5, 0x15, 1, 255, 255))
    notify(page)
    assert device.state.value(("colour", 1)) == (1, 2, 3)


@pytest.mark.parametrize("sku", ["H6072", "H6076"])
@pytest.mark.parametrize("protocol", ["1/1", "2/1"])
def test_floor_lamp_power_uses_the_low_bit_regardless_of_detail_prefix(sku: str, protocol: str) -> None:
    model = resolve_for(MODELS[sku], protocol=protocol)
    for prefix, flags, power in ((1, 1, True), (2, 0x81, True), (2, 0xFE, False), (3, 1, True), (0xFF, 0, False)):
        event = decode(model, frame(0xEE, 0x30, prefix, flags, 1))
        assert isinstance(event, Reply) and event.fields == {"power": power}


@pytest.mark.parametrize(
    "sku",
    [
        "H1A42",
        "H1A43",
        "H1AB2",
        "H61E5",
        "H61F5",
        "H705A",
        "H705F",
        "H70B1",
        "H60A1",
        "H70C2",
        "H7020",
        "H7025",
        "H7029",
        "H7046",
        "H6199",
    ],
)
def test_power_report_uses_the_low_bit_whatever_its_prefix(sku: str) -> None:
    model = resolve_for(MODELS[sku], protocol=min(protocol_ids(MODELS[sku])))
    for prefix, flags, power in ((1, 1, True), (2, 0x81, True), (3, 0xFE, False)):
        event = decode(model, frame(0xEE, 0x30, prefix, flags))
        assert isinstance(event, Reply) and event.fields == {"power": power}


def test_h60a6_power_report_carries_both_parts_whatever_its_prefix() -> None:
    model = resolve_for(MODELS["H60A6"], protocol="1/2")
    for prefix in (1, 2):
        event = decode(model, frame(0xEE, 0x30, prefix, 1, 0, 1))
        assert isinstance(event, Reply) and event.fields == {"power": True, ("part", 0): False, ("part", 1): True}


@pytest.mark.parametrize("sku", ["H6006", "H6008", "H600A", "H600B", "H601C", "H6042", "H6102", "H6179"])
def test_lamps_without_a_power_report_ignore_it(sku: str) -> None:
    model = resolve_for(MODELS[sku], protocol=min(protocol_ids(MODELS[sku])))
    assert decode(model, frame(0xEE, 0x30, 1, 1)) is None


@pytest.mark.parametrize("sku", ["H6072", "H6076"])
def test_floor_lamps_read_the_earlier_static_mode(sku: str) -> None:
    event = decode(_current(sku), frame(0xAA, 5, 0x14, 1, 0x0B, 0xB8))
    assert isinstance(event, Reply) and event.fields["mode"] == ("static", 3000)


@pytest.mark.parametrize("lamp", ["H6072", "H6076"], indirect=True)
async def test_floor_tint_uses_the_report_table_not_the_picker(listening_device, lamp) -> None:
    device, notify = listening_device
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    device.identity.update({"firmware": "1.02.00", "hardware": "3.01.00"})
    page = bytes([1]) + bytes((31, 1, 2, 3)) * lamp.speaks.group_size
    for kelvin, tint in ((1900, (255, 135, 0)), (9500, (212, 221, 255))):
        notify(frame(0xAA, 5, 0x14, 1, kelvin.to_bytes(2)))
        assert device.state.value(("colour", 1)) == tint
        notify(frame(0xAA, 0xA5, page))
        assert device.state.value(("colour", 1)) == tint
    if device.identity.current.status.bulk:
        lamp.mode = bytes([0x14, 1])
        lamp.segments = [(31, (1, 2, 3))] * device.state.segments
        await device.commands.read([intents.Query(Read.COLOUR_MODE)], once=True)
        assert device.state.value(("colour", 1)) == (1, 2, 3)
        notify(frame(0xAA, 0xA5, page))
        assert device.state.value(("colour", 1)) == (1, 2, 3)


@pytest.mark.parametrize("lamp", ["H617A", "H60B2"], indirect=True)
async def test_section_confirmation_uses_the_page_not_a_temperature_tint(hass, setup_entry, lamp, monkeypatch) -> None:
    device = (await setup_entry(lamp.speaks.model.sku)).runtime_data.device
    temperature = frame(0xAA, 5, 0x15, 1, 0x0F, 0xA0)
    tint = (255, 213, 161)
    device.commands.power_changed_outside()
    async with lamp.pause_poll(device):
        edit = asyncio.create_task(device.submit(intents.SegmentColour((((1,), (1, 2, 3)),))))
        await asyncio.sleep(0)
        lamp.clients[-1].notify(temperature)
    assert await edit
    assert device.state.value(("colour", 1)) == (1, 2, 3)

    handle = lamp.handle

    def temperature_before_page(client, packet):
        if packet[:2] == b"\xaa\xa5":
            client.notify(temperature)
        handle(client, packet)

    monkeypatch.setattr(lamp, "handle", temperature_before_page)
    lamp.ignore_writes = True
    assert not await device.submit(intents.SegmentColour((((1,), tint),)))
    assert not device.state.field(("colour", 1)).confirmed
    assert device.state.value(("colour", 2)) == tint


@pytest.mark.parametrize(
    ("lamp", "observed"),
    [*((sku, ("colour_fallback", 0)) for sku in _BULB_PAGE), ("H61E5", None), ("H7020", None), ("H70B1", None)],
    indirect=["lamp"],
)
def test_an_earlier_static_mode_updates_colour_only_when_recognised(listening_device, lamp, observed: object) -> None:
    device, notify = listening_device
    protocol = max(protocol_ids(device.identity.model))
    device.identity.observe(protocol, lamp.speaks.name)
    device.identity.update({"firmware": "2.04.00", "hardware": "3.02.01"})
    red: dict[FieldKey, object] = {
        (kind, n): value for n in range(1, device.state.segments + 1) for kind, value in _RED_AND_LEVEL
    }
    device.state.observe({"mode": ("static", 0), **red})
    assert device.static_snapshot() is not None
    notify(frame(0xAA, 5, 4, 3, 1))
    device.state.finish(device.state.request({"mode": ("static", None)}))
    notify(frame(0xAA, 5, 0x0B, 0, 0, 0xFF))
    if observed is None:
        assert device.state.field("mode").observed == ("unknown", None)
        assert not device.state.field("mode").confirmed
    else:
        assert device.state.field("mode").observed == observed
        assert not device.state.field("mode").confirmed
        assert device.state.value(("colour", 1)) == (0, 0, 255)
        snapshot = device.static_snapshot()
        assert snapshot is not None and snapshot.appearance["colour", 1] == (255, 0, 0)


@pytest.mark.parametrize("sku", MODELS)
def test_mode_reply_identities(sku: str) -> None:
    """Exercise reply layouts independently of command builders, including combined-only status."""
    base = MODELS[sku]
    model = resolve_for(
        base,
        firmware="2.04.00",
        hardware="3.02.01",
        protocol=str(max(protocol_ids(base))),
        wifi_firmware="2.04.00",
        wifi_hardware="3.02.01",
    )

    def check(body: bytes, name: str, code: int | None = None) -> None:
        if sku == "H60A6":
            bulk = BulkAssembly()
            event = None
            for packet in bulk_frames(bytes((5, len(body))) + body):
                event = decode(model, packet, bulk)
        else:
            event = decode(model, frame(0xAA, 5, body))
        assert isinstance(event, Reply)
        mode = event.fields["mode"]
        assert isinstance(mode, tuple) and mode[0] == name
        if code is not None:
            assert event.fields["mode"] == (name, code)

    check(bytes.fromhex("04 03 01"), "scene", 259)
    check(bytes.fromhex("0a 03 01"), "diy", 259)
    if sku == "H60A6":
        check(bytes((0x15,)) + bytes(15), "static")
    else:
        (selectors,) = (tags for tags, skus in _STATIC_REPLIES.items() if sku in skus)
        for tag in selectors:
            fallback = tag == 0x0B and sku in (*_REMAPPED_STRIPS, *_STRIP_PAGE, *_BULB_PAGE)
            check(bytes((tag, 17, 34, 51, 0, 0, 0, 0)), "colour_fallback" if fallback else "static")
    if sku in (*_NAME_CHOSEN_STRIPS, "H6182"):
        check(bytes.fromhex("03 01 25 11 22 33"), "music", 1)
    if sku == "H6042":
        check(bytes.fromhex("13 25 03 00 00 00 00 00"), "music", 3)
    elif sku != "H6093":
        check(bytes.fromhex("13 01 25 00 00 00 00 00"), "music", 1)
    for selector, skus in (
        (0x01, ("H6102", "H6117", "H6127")),
        (0x0C, ("H6125", "H6046", "H6053", "H6199")),
        (0x0E, (*_NAME_CHOSEN_STRIPS, "H6179", "H6195")),
        (0x0F, ("H6072", "H6076", "H60B2")),
        (0x11, ("H6102", "H6117", "H6125", "H6127", "H6144")),
    ):
        if sku in skus:
            check(bytes((selector, 1, 37, 0, 0)), "music", 1)


@pytest.mark.parametrize(
    ("lamp", "advertised"),
    [(sku, False) for sku in (*_NAME_CHOSEN_STRIPS, "H6179")]
    + [(sku, True) for sku in (*_NAME_CHOSEN_STRIPS, "H6179", "H6181", "H6182")],
    indirect=["lamp"],
)
def test_music_reply_replaces_previous_settings(listening_device, advertised: bool) -> None:
    device, notify = listening_device
    sku = device.identity.model.sku
    pair = (2, 1) if sku in {"H6159", "H6182"} else (10, 1)
    device.identity.observe(
        ProtocolId(*pair) if advertised else _unstyled_id(sku),
        f"{'GBK' if advertised else 'ihoment'}_{sku}_EEFF",
    )
    device.identity.settle()
    device.identity.update({"firmware": "2.04.00" if advertised else "1.06.99", "hardware": "2.01.00"})
    selector, style = (0x13, b"\x00") if advertised else (0x0E, b"")
    for code in (0, 1):
        for detail in (b"\x01\x11\x22\x33", b"\x00"):
            body = bytes((5, selector, code, 37)) + style + detail
            notify(frame(0xAA, body))
            observed = device.state.inline_music
            assert observed is not None and observed.sensitivity == 37
            assert observed.colour == ((17, 34, 51) if detail[0] else None)
        notify(frame(0xAA, 5, selector, code, 100, style, 0))
        observed = device.state.inline_music
        expected = 99 if sku == "H6179" and not advertised else 100
        assert observed is not None and observed.sensitivity == expected and observed.colour is None
        if advertised:
            assert observed.style == code
            revision = device.state.appearance_revision
            notify(frame(0xAA, 5, selector, code, 100, 1, 0))
            assert device.state.appearance_revision == revision
    if advertised:
        notify(frame(0xAA, 5, selector, 48, 37))
        revision = device.state.appearance_revision
        notify(frame(0xAA, 5, selector, 48, 38))
        assert device.state.appearance_revision > revision
    if not advertised and sku in _NAME_CHOSEN_STRIPS:
        device.identity.update({"firmware": "1.07.00"})
        notify(frame(0xAA, 5, 0x0E, 1, 37, 1, 17, 34, 51))
        observed = device.state.inline_music
        assert observed is not None and not observed.complete


@pytest.mark.parametrize("sku", MODELS)
def test_reads_and_colour_confirmation_ignore_command_settings(sku: str) -> None:
    key = ("colour", 1)
    for model in MODELS[sku].variants:
        aliases = not (model.commands.whites and model.commands.whites.palette_aliases)
        commands = replace(model.commands, whites=KelvinRange(3000, 5000, palette_aliases=aliases))
        alternate = replace(model)
        with patch("custom_components.ha_govee_led_ble.models.product.bind_commands", return_value=commands):
            assert alternate.commands is commands
        assert alternate.reads == model.reads
        for read in model.reads:
            query = intents.Query(read, 1)
            assert intents.frames(alternate, query) == intents.frames(model, query)

        def confirmed(lamp: Resolved, request: object, observation: object) -> tuple[bool, object]:
            state = DeviceState(lambda: lamp, False)
            generations = state.request({key: request})
            state.finish(generations)
            state.observe({key: observation})
            matched = state.confirmed(generations)
            state.settle()
            return matched, state.value(key)

        for requested, observed in ((2200, (255, 152, 41)), (4000, (255, 209, 163)), ((247, 245, 255), 7000)):
            assert confirmed(alternate, requested, observed) == confirmed(model, requested, observed)


@pytest.mark.parametrize("selector", [0x0D, 0x15])
@pytest.mark.parametrize(("colour", "kelvin"), [((247, 245, 255), 7000), ((245, 243, 255), 7000), ((255, 51, 0), 2000)])
def test_paired_rgb_outside_the_temperature_picker(selector: int, colour: tuple[int, int, int], kelvin: int) -> None:
    model = resolve_for(MODELS["H6053"], firmware="1.00.11", hardware="1.00.00", protocol="1/1")
    key = ("colour", 1)
    intent = intents.SegmentColour((((1,), colour),))
    assert intents.frames(model, intent)[0][:9] == bytes((0x33, 5, 13, 1, *colour)) + kelvin.to_bytes(2)
    state = DeviceState(lambda: model, False)
    generations = state.request(requested_fields(model, intent))
    state.finish(generations)
    for temperature, expected in ((6500, False), (kelvin, True)):
        reply = decode(model, frame(0xAA, 5, selector, *colour, temperature.to_bytes(2)))
        assert isinstance(reply, Reply)
        state.observe(reply.fields)
        assert state.confirmed(generations) is expected
    assert state.value(key) == colour


@pytest.mark.parametrize("selector", [0x0D, 0x15])
def test_paired_reply_layout_follows_the_controller(selector: int) -> None:
    packet = frame(0xAA, 5, selector, bytes.fromhex("000fa01b591122330000"))
    paired = decode(resolve_for(MODELS["H6053"], firmware="1.00.11", hardware="1.00.00", protocol="2/1"), packet)
    segmented = decode(resolve_for(MODELS["H6053"], firmware="1.00.12", hardware="1.00.00", protocol="2/1"), packet)
    assert isinstance(paired, Reply) and isinstance(segmented, Reply)
    assert paired.fields["colour", 1] is None
    assert paired.fields["colour", 2] == (17, 34, 51)
    assert segmented.fields["bar_kelvin", 1] == 4000
    assert segmented.fields["bar_kelvin", 2] == 7001


def test_any_nonzero_power_memory_reads_as_on() -> None:
    assert decode(_current("H7020"), frame(0xAA, 0x41, 2)) == Reply(
        ("power_on_behaviour", 0), {"power_on_behaviour": 1}
    )


@pytest.mark.parametrize("sku", _NAME_CHOSEN_STRIPS)
def test_music_observation_is_independent_of_writer(sku: str) -> None:
    model = resolve_for(MODELS[sku], _unstyled_id(sku), firmware="1.06.99", hardware="1.00.00")
    packet = frame(0xAA, 5, 14, 0, 37, 1, 17, 34, 51)
    expected = decode(model, packet)
    assert isinstance(expected, Reply) and expected.inline_music
    writers = replace(model.commands.writers, music_selector=lambda *_: b"")
    with patch(
        "custom_components.ha_govee_led_ble.models.product.bind_commands",
        return_value=replace(model.commands, writers=writers),
    ):
        assert decode(replace(model), packet) == expected


@pytest.mark.parametrize("sku", _NAME_CHOSEN_STRIPS)
@pytest.mark.parametrize("code", [0, 1])
def test_name_chosen_music_colour_boundary(sku: str, code: int) -> None:
    packet = frame(0xAA, 5, 14, code, 37, 1, 17, 34, 51)
    before = decode(resolve_for(MODELS[sku], _unstyled_id(sku), firmware="1.06.99", hardware="1.00.00"), packet)
    after = decode(resolve_for(MODELS[sku], _unstyled_id(sku), firmware="1.07.00", hardware="1.00.00"), packet)
    assert isinstance(before, Reply) and before.inline_music
    assert before.inline_music.colour == (17, 34, 51)
    assert isinstance(after, Reply) and after.inline_music
    assert after.inline_music.sensitivity == 37
    assert after.inline_music.colour is None and not after.inline_music.complete


@pytest.mark.parametrize(("sku", "pair"), [("H613B", "65535/255"), ("H6195", "1/1")])
def test_styled_rhythm_keeps_the_reported_colour(sku: str, pair: str) -> None:
    model = resolve_for(MODELS[sku], protocol=pair, firmware="1.07.00", hardware="1.00.01")
    reply = decode(model, frame(0xAA, 5, 0x0E, 3, 37, 1, 17, 34, 51))
    assert isinstance(reply, Reply) and reply.inline_music
    assert reply.inline_music.colour == (17, 34, 51)


@pytest.mark.parametrize("mode", [0x00, 0x0F, 0x15, 0x47, 0x7B])
def test_h70b1_is_never_sent_a_mode_it_does_not_have(mode: int) -> None:
    with pytest.raises(RefusedFrameError):
        guard("h70b1", [frame(0x33, 0x05, mode)], frozenset({Transfer.BYTE_INDEX}))


_MEMBERS = {"dreamview_members": (1, 2, 0, 0, 0, 0, 0, 0, 0, 0)}


@pytest.mark.parametrize(
    ("sku", "reply", "fields"),
    [
        *(
            (sku, reply, fields)
            for sku in ("H6097", "H6099", "H605C", "H6199", "H607C", "H8604", "H66A0")
            for reply, fields in (
                ("ee 40 01 02", _MEMBERS),
                ("ee 60 01 01", {"dreamview": True}),
                ("ee 60 01 00", {"dreamview": False}),
            )
        ),
        ("H8604", "ee 30 03 02 04 f5", {"hdmi_input": 4, "hdmi_connected": 15}),
        ("H6020", "ee 30 01 00 01", {"power": True}),
        ("H6020", "ee 30 01 01 00", {"power": True}),
        ("H6020", "ee 30 01 00 00", {"power": False}),
        ("H617A", "aa 01 02", {"power": False}),
        ("H617E", "aa a3 02", {"gradual": 0}),
        ("H617E", "aa a3 01", {"gradual": 1}),
        *(
            (sku, "aa 05 15 ff 89 0e 01 ff 89 12", {"mode": ("static", 511)})
            for sku in ("H6006", "H600A", "H600B", "H601C")
        ),
    ],
)
def test_corrected_reports_and_replies(sku: str, reply: str, fields: dict[str, object]) -> None:
    model = resolve_for(MODELS[sku], firmware="2.05.00", hardware="3.02.10", protocol=min(protocol_ids(MODELS[sku])))
    decoded = decode(model, frame(*bytes.fromhex(reply)))
    assert isinstance(decoded, Reply)
    assert {key: decoded.fields.get(key) for key in fields} == fields


@pytest.mark.parametrize(("sku", "sections"), [("H1A42", 5), ("H1A43", 15), ("H1AB2", 10)])
def test_installed_length_can_exceed_nominal_without_adding_sections(sku: str, sections: int) -> None:
    product = MODELS[sku]
    reply = decode(resolve_for(product, protocol="1/1"), frame(0xAA, 0x40, 0, 101))
    assert isinstance(reply, Reply)
    model = resolve_for(product, protocol="1/1", lights=int(reply.identity["physical_ic_count"]))
    assert (model.paint_count, model.segments) == (101, sections)


@pytest.mark.parametrize("lamp", ["H6042"], indirect=True)
async def test_bar_power_recovery_reads_mode_brightness_then_both_pages(setup_entry, lamp) -> None:
    device = (await setup_entry("H6042")).runtime_data.device
    await device.refresh()
    try:
        device.commands.power_changed_outside()
        lamp.written.clear()
        await device.commands.refresh()
    finally:
        await device.link.release()
    assert [packet[1] for packet in lamp.written] == [5, 4, 0xA5, 0xA5]
    assert [packet[2] for packet in lamp.written[-2:]] == [1, 2]


@pytest.mark.parametrize("sku", ["H1A42", "H1A43", "H1AB2", "H61E5", "H61F5", "H66A0"])
def test_each_white_report_refills_sections_until_their_page_arrives(sku: str) -> None:
    model = _current(sku)
    state = DeviceState(lambda: model, model.product.connection.section_pages_report_static_appearance_in_any_mode)
    event = decode(model, frame(0xAA, 5, 0x15, 1, 0x0F, 0xA0))
    assert isinstance(event, Reply)
    for _ in range(2):
        state.observe(event.fields, source=Read.COLOUR_MODE)
        assert state.value(("colour", 1)) == (255, 213, 161)
        assert state.value(("level", 1)) == 100
        state.observe({("colour", 1): (1, 2, 3), ("level", 1): 31}, source=Read.SEGMENTS)
        assert state.value(("colour", 1)) == (1, 2, 3)
        assert state.value(("level", 1)) == 31
        assert state.value(("level", 5)) == 100
        assert state.field(("level", 5)).observed is None


@pytest.mark.parametrize("lamp", ["H6042"], indirect=True)
def test_matching_bars_refill_colour_and_reuse_last_matching_kelvin(listening_device, lamp) -> None:
    device, notify = listening_device
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    notify(frame(0xAA, 5, 0x15, 1, 0x0F, 0xA0, 0x0F, 0xA0))
    assert device.state.value(("colour", 1)) == (255, 213, 161)
    assert device.state.field(("colour", 1)).observed is None
    assert device.state.value(("level", 1)) == 100
    notify(frame(0xAA, 0xA5, 1, bytes((31, 1, 2, 3)) * 4))
    assert device.state.value(("colour", 1)) == (1, 2, 3)
    assert device.state.value(("level", 1)) == 31
    assert device.state.value(("colour", 5)) == (255, 213, 161)
    notify(frame(0xAA, 5, 0x15, 1, 0x0F, 0xA0, 0x0F, 0xA0))
    assert device.state.value(("colour", 1)) == (255, 213, 161)
    assert device.state.value(("level", 1)) == 100
    notify(frame(0xAA, 0xA5, 1, bytes((31, 1, 2, 3)) * 4))
    notify(frame(0xAA, 5, 0x15, 1, 0x0A, 0x8C, 0x19, 0x64))
    assert device.state.value(("colour", 1)) == (255, 213, 161)
    assert device.state.value(("colour", 5)) == (255, 213, 161)
    assert device.state.value(("level", 1)) == 100
    notify(frame(0xAA, 5, 0x15, 1, 0x0F, 0xA0, 0x0F, 0xA0))
    assert device.state.value(("colour", 1)) == (255, 213, 161)


@pytest.mark.parametrize(("sku", "temperature"), [("H6020", 0), ("H617A", -1)])
@pytest.mark.parametrize("reconnect", [False, True])
def test_restoration_waits_for_fresh_rgb_after_kelvin(sku: str, temperature: int, reconnect: bool) -> None:
    model = _current(sku)
    state = DeviceState(lambda: model, model.product.connection.section_pages_report_static_appearance_in_any_mode)
    last = ("colour", model.segments)
    state.observe({"mode": ("static", 4000)}, source=Read.COLOUR_MODE)
    size = model.status.page_size

    def page(group: int, rgb: tuple[int, int, int]) -> None:
        reply = decode(model, frame(0xAA, 0xA5, group, bytes((31, *rgb)) * size))
        assert isinstance(reply, Reply)
        state.observe(reply.fields, source=reply.key[0])

    groups = segment_pages(model, range(1, model.segments + 1))
    for group in groups:
        page(group, (1, 2, 3))
    if reconnect:
        state.invalidate_mode()
    before = state.baseline
    assert before is not None
    state.observe({"mode": ("static", temperature)}, source=Read.COLOUR_MODE)
    page(1, (4, 5, 6))
    state.observe({"mode": ("static", temperature)}, source=Read.COLOUR_MODE)
    assert state.value(("colour", 1)) == (4, 5, 6)
    assert state.value(last) is None
    assert state.field(last).observed == (1, 2, 3)
    partial = state.baseline
    assert partial is None
    for group in groups[1:]:
        page(group, (7, 8, 9))
    baseline = state.baseline
    assert baseline is not None
    assert baseline[last] == (7, 8, 9)
    assert baseline["level", model.segments] == 31


def test_rgb_mode_retires_acknowledged_kelvin_before_any_page() -> None:
    model = _current("H6020")
    state = DeviceState(lambda: model, model.product.connection.section_pages_report_static_appearance_in_any_mode)

    def acknowledge(values: dict[FieldKey, object]) -> None:
        accepted = state.request(values)
        state.start_evidence(accepted)
        state.delivered(values)
        state.confirm(accepted)
        state.finish(accepted)

    acknowledge(requested_fields(model, intents.ColourTemp(4000)))
    state.observe({"mode": ("static", 4000)}, source=Read.COLOUR_MODE)
    assert state.value(("colour", 6)) == 4000
    state.observe({"mode": ("static", 0)}, source=Read.COLOUR_MODE)
    assert state.value(("colour", 6)) is None
    assert state.field(("colour", 6)).observed is None

    state.invalidate_mode()
    state.observe({"mode": ("static", 4000)}, source=Read.COLOUR_MODE)
    acknowledge({("colour", 2): (7, 8, 9)})
    pending = state.request({("colour", 1): (4, 5, 6)})
    state.start_evidence(pending)
    state.observe({"mode": ("static", 0)}, source=Read.COLOUR_MODE)
    assert state.value(("colour", 1)) == (4, 5, 6)
    assert state.value(("colour", 2)) == (7, 8, 9)
    assert state.value(("colour", 6)) is None
    assert not state.confirmed(pending)
    state.observe({("colour", 1): (4, 5, 6)}, source=Read.SEGMENTS)
    state.finish(pending)
    assert state.confirmed(pending)


@pytest.mark.parametrize("lamp", ["H6020"], indirect=True)
@pytest.mark.parametrize("mode_first", [True, False])
def test_standalone_page_cannot_replace_whole_kelvin_with_stale_rgb(listening_device, lamp, mode_first) -> None:
    device, notify = listening_device
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    mode = frame(0xAA, 5, 0x15, 1, 0x0F, 0xA0)
    if mode_first:
        notify(mode)
    for group in (1, 2):
        notify(frame(0xAA, 0xA5, group, bytes((48, 11, 22, 33)) * 3))
    if not mode_first:
        notify(mode)
        # Levels received before the mode was known are no part of the steady look.
        assert device.state.baseline is not None and ("level", 1) not in device.state.baseline
        notify(frame(0xAA, 0xA5, 1, bytes((48, 11, 22, 33)) * 3))
    assert device.state.value(("colour", 1)) == 4000
    notify(frame(0xAA, 5, 0x15, 1, 0x0B, 0xB8))
    page = frame(0xAA, 0xA5, 2, bytes((31, 1, 2, 3)) * 3)
    notify(page)
    assert device.state.value(("colour", 6)) == 3000
    assert device.state.field(("colour", 6)).observed == (1, 2, 3)
    assert device.state.value(("level", 6)) == 31
    assert device.state.baseline is not None
    sent = intents.frames(device.identity.current, intents.PutBack(intents.Snapshot(device.state.baseline)))
    assert sent[0] == frame(0x33, 5, 0x15, 1, 0xFF, 0xFF, 0xFF, 0x0B, 0xB8, 0xFF, 0xB9, 0x69, 0x3F)  # as 3000 K
    notify(frame(0xAA, 5, 0x15, 1, 0, 0))
    notify(page)
    assert device.state.value(("colour", 6)) == (1, 2, 3)
    device.state.invalidate_mode()
    notify(frame(0xAA, 5, 0x15, 1, 0x0F, 0xA0))
    notify(frame(0xAA, 0xA5, 2, bytes((41, 4, 5, 6)) * 3))
    assert device.state.value(("colour", 6)) == 4000


@pytest.mark.parametrize(("left", "right", "power"), [(0, 0, False), (1, 0, True), (0, 1, True), (2, 2, False)])
def test_bar_heartbeat_reports_whole_lamp_power(left, right, power) -> None:
    decoded = decode(_current("H6042"), frame(0xAA, 0x36, left, right))
    assert isinstance(decoded, Reply)
    assert decoded.fields == {"power": power, ("part", 0): left == 1, ("part", 1): right == 1}


def test_only_matching_bars_report_a_fresh_temperature() -> None:
    for reply, kelvin in (
        ("aa 05 15 01 0a 8c 0a 8c", 2700),
        ("aa 05 15 01 0a 8c 19 64", None),
        ("aa 05 15 01 ff ff ff ff", -1),
        ("aa 05 15 01 00 00 00 00", 0),
    ):
        decoded = decode(_current("H6042"), frame(*bytes.fromhex(reply)))
        assert isinstance(decoded, Reply)
        assert decoded.fields["mode"] == ("static", kelvin)


@pytest.mark.parametrize(
    ("sku", "protocol", "minimums"),
    [
        ("H60B0", (1, 1), {"bloom": 2, "flowing_light": 2, "luminous": 4, "shiny": 1}),
        ("H61F5", (2, 2), {"spring": 2, "meteor": 4, "splash": 1}),
        ("H1A42", (1, 1), {"spring": 2, "meteor": 4, "splash": 1}),
        ("H1A43", (1, 1), {"spring": 2, "meteor": 4, "splash": 1}),
        ("H1AB2", (1, 1), {"spring": 1, "meteor": 1}),
        ("H6072", (2, 1), {"skittles": 2, "candy_crush": 3, "fusion": 2, "shiny": 4, "separation": 2, "torch": 1}),
        ("H6076", (2, 1), {"skittles": 2, "candy_crush": 3, "fusion": 2, "shiny": 4, "separation": 2, "torch": 1}),
        ("H70C2", (1, 1), {"sprawl": 2, "graffiti": 2}),
    ],
)
def test_music_colour_minimums_belong_to_each_lamp(
    sku: str, protocol: tuple[int, int], minimums: dict[str, int]
) -> None:
    model = resolve_for(
        registry.MODELS[sku], firmware="2.05.00", hardware="3.02.00", protocol=str(ProtocolId(*protocol))
    )
    assert model.music is not None
    modes = {mode.slug: mode for mode in model.music.modes}
    for slug, minimum in minimums.items():
        assert modes[slug].palette_range == (minimum, 8)
        intents.frames(model, intents.MusicIntent(slug, 50, palette=((255, 0, 0),) * minimum))
        if minimum > 1:
            with pytest.raises(ValueError, match="palette must contain"):
                intents.frames(model, intents.MusicIntent(slug, 50, palette=((255, 0, 0),) * (minimum - 1)))


@pytest.mark.parametrize(
    ("sku", "mode", "sent"),
    [
        ("H7020", "rhythm", "33 05 13 03 32 01"),
        ("H6099", "energetic", "a300 01 02 41 05 07"),
        ("H70C2", "energetic", "a300 01 02 41 05 07"),
        ("H61E5", "day_and_night", "a300 01 02 41 37 07"),
        ("H61E5", "energetic", "a300 01 02 41 05 07"),
    ],
)
def test_corrected_music_commands(sku: str, mode: str, sent: str) -> None:
    model = resolve_for(registry.MODELS[sku], firmware="2.05.00", hardware="3.02.00", protocol=str(ProtocolId(1, 1)))
    first, *rest = intents.frames(model, intents.MusicIntent(mode, 50))
    assert first.startswith(bytes.fromhex(sent))
    if mode == "day_and_night":
        assert rest[0][11:14] == bytes((6, 20, 0))


@pytest.mark.parametrize("sku", ["H6117", "H60A6", "H1771"])
def test_an_unknown_mode_is_reported_however_the_lamp_sends_it(sku: str) -> None:
    model, bulk, messages = _current(sku), BulkAssembly(), UnexpectedMessages()

    def receive(mode: int) -> None:
        single = [frame(0xAA, 0x05, mode, 1)]
        for sent in single if sku == "H6117" else bulk_frames(bytes((5, 3, mode, 1, 0))):
            decoded = decode(model, sent, bulk) is not None
            messages.note(model, sent, bulk.take(), decoded=decoded)

    for _ in range(2):
        receive(0x7B)
        receive(0x04)  # another mode read in between does not hide it
    assert {found.message for found in messages.reportable} == {"mode 0x7b"}


@pytest.mark.parametrize("sku", ["H61E5", "H6102", "H6117", "H6125", "H6127", "H6181", "H1771", "H60B2", "H60A6"])
def test_day_sync_is_a_named_mode_and_not_unexpected(sku: str) -> None:
    model, bulk, messages = _current(sku), BulkAssembly(), UnexpectedMessages()
    sent = [frame(0xAA, 0x05, 0xF0)] if sku != "H1771" else bulk_frames(bytes((5, 2, 0xF0, 0)))
    events = [decode(model, each, bulk) for each in sent]
    for each, event in zip(sent, events, strict=True):
        messages.note(model, each, bulk.take(), decoded=event is not None)
    assert [event.fields["mode"] for event in events if isinstance(event, Reply)] == [DAY_SYNC]
    assert not messages.reportable


def test_an_unreadable_combined_record_is_named() -> None:
    found = explain_combined(_current("H60A6"), bytes.fromhex("0101010528 04"))
    assert found is not None and (found.message, found.reportable) == ("mode 0x04", True)


@pytest.mark.parametrize(("count", "accepted"), [(72, 72), (0, 0), (-1, 0), (0x7FFF, None)])
def test_only_a_usable_count_the_lamp_was_not_asked_for_is_accepted(count: int, accepted: int | None) -> None:
    model = resolve_for(MODELS["H705A"], firmware="9.99.99", hardware="9.99.99", protocol=str(ProtocolId(1, 1)))
    event = decode(model, frame(0xEE, 0x21, *count.to_bytes(2, signed=True)))
    if accepted is None:
        assert event is None
        return
    assert isinstance(event, Reply) and event.fields["physical_ic_count"] == count
    assert event.identity["physical_ic_count"] == str(accepted)


@pytest.mark.parametrize("sku", ["H6042", "H6046", "H6053"])
def test_a_bar_power_reply_is_the_only_power_poll(sku: str) -> None:
    model = resolve_for(MODELS[sku])
    read, domain, on = ("bar_power", 0x36, (1, 0)) if sku == "H6042" else (Read.PARTS, 0x33, (0x01,))

    assert Read.POWER not in {step.read for step in model.status.polled}
    assert read in {step.read for step in model.status.polled}
    for data, expected in ((on, True), ((0,), False)):
        reply = decode(model, frame(0xAA, domain, *data))
        assert isinstance(reply, Reply)
        assert reply.fields["power"] is expected


@pytest.mark.parametrize(
    ("sku", "how", "any_value"),
    [
        ("H70B1", {}, True),
        *(
            (sku, {}, False)
            for sku in ("H1771", "H6020", "H6072", "H6076", "H60A4", "H6159", "H617A", "H7020", "H7025")
        ),
        ("H6102", {"firmware": "1.03.00"}, True),
        ("H6102", {"firmware": "1.03.01"}, False),
    ],
)
def test_power_reads_as_on_only_for_the_values_the_lamp_states(sku, how, any_value) -> None:
    model = resolve_for(MODELS[sku], **how)
    for value, on in ((0, False), (1, True), (2, any_value)):
        reply = decode(model, frame(0xAA, 0x01, value))
        assert isinstance(reply, Reply) and reply.fields == {"power": on}


@pytest.mark.parametrize("sku", ["H1771", "H6020", "H6076", "H60A4", "H60A6", "H60B0", "H7025", "H7046"])
def test_combined_power_reads_as_on_for_anything_but_zero(sku) -> None:
    model = resolve_for(MODELS[sku], **({"protocol": "2/1"} if sku == "H6076" else {}))
    for value in (0, 1, 2):
        (packet,) = bulk_frames(bytes((1, 1, value)))
        reply = decode(model, packet, BulkAssembly())
        assert isinstance(reply, Reply) and reply.fields["power"] is (value != 0)


@pytest.mark.parametrize("sku", ["H60A4", "H60B0", "H7025", "H7046"])
def test_a_combined_record_for_a_setting_the_lamp_lacks_is_passed_over(sku) -> None:
    (packet,) = bulk_frames(bytes((0xA3, 1, 1, 1, 1, 1)))
    reply = decode(resolve_for(MODELS[sku]), packet, BulkAssembly())
    assert isinstance(reply, Reply) and reply.fields == {"power": True}


@pytest.mark.parametrize(
    ("sku", "upload", "subtype", "position"),
    [
        ("H6042", "layered", 0x02, 2),
        ("H6046", "layered", 0x02, 2),
        ("H6072", "layered", 0x02, 2),
        ("H6076", "layered", 0x02, 2),
        ("H607C", "layered", 0x02, 2),
        ("H7020", "layered", 0x02, 2),
        ("H7029", "layered", 0x02, 2),
        ("H7020", "preset", 0x02, 3),
        ("H7029", "preset", 0x02, 3),
        ("H617A", "layered", 0x02, 3),
        ("H70B1", "drawing", 0x53, 3),
        ("H70B1", "palette", 0x54, 3),
        ("H70B1", "gif", 0x5C, 2),
        ("H6022", "drawing", 0x58, 3),
        ("H6022", "breathing", 0x70, 3),
        ("H607C", "breathing", 0x70, 3),
    ],
)
def test_the_byte_that_answers_an_upload(sku: str, upload: str, subtype: int, position: int) -> None:
    lamp = next(each for each in MODELS[sku].variants if upload in ("breathing", "preset") or upload in each.effects)
    if upload == "breathing":
        said = {action.upload.reply for action in lamp.actions if action.upload}
    elif upload == "preset":
        said = {
            preset.reply
            for preset in import_module(
                f"custom_components.ha_govee_led_ble.models.{MODELS[sku].folder}.effects"
            ).LAYERS
        }
    else:
        said = {lamp.effects[upload].upload_reply}
    (reply,) = said
    refused_at = {2: bytes((1, 0)), 3: bytes((0, 1))}
    for byte, answered in refused_at.items():
        ack = decode(lamp, frame(0xA3, subtype, answered))
        assert isinstance(ack, Ack)
        accepted = ack.ok if reply == "status" else ack.template_ok
        assert accepted is (byte != position)
