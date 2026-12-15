"""Representative checks for the generated Kaitai protocol parsers."""

from __future__ import annotations

import io
import os
import sys
import time
from dataclasses import replace
from importlib import import_module
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, call

import pytest
from homeassistant.components.light import ColorMode
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.restore_state import RestoredExtraData
from kaitaistruct import KaitaiStream, KaitaiStructError

from custom_components.ha_govee_led_ble import generated_protocol_adapter, protocol_core, protocol_transforms
from custom_components.ha_govee_led_ble.const import (
    MODEL_PROFILES,
    UNSUPPORTED_PROFILE,
    ModelProfile,
    ReadDomain,
    device_profile,
    get_profile,
)
from custom_components.ha_govee_led_ble.coordinator import GoveeBLECoordinator
from custom_components.ha_govee_led_ble.coordinator_expectations import expectations_from_packet
from custom_components.ha_govee_led_ble.coordinator_refresh import RefreshRequest
from custom_components.ha_govee_led_ble.coordinator_segments import SegmentPaintRequest
from custom_components.ha_govee_led_ble.coordinator_status import ParsedMode, parse_color_mode
from custom_components.ha_govee_led_ble.generated_protocol_adapter import table_kelvin_rgb
from custom_components.ha_govee_led_ble.light import GoveeBLELight
from custom_components.ha_govee_led_ble.light_commands import (
    build_color_rgb,
    build_color_temp,
    build_segment_color,
)
from custom_components.ha_govee_led_ble.protocol_core import ProtocolParseRejection
from custom_components.ha_govee_led_ble.transport import WRITE_UUID, xor_checksum

_GENERATED_DIR = os.environ.get("KAITAI_GENERATED_DIR")
if _GENERATED_DIR:
    sys.path.insert(0, _GENERATED_DIR)

_MODULE_PREFIX = "" if _GENERATED_DIR else "custom_components.ha_govee_led_ble.generated_protocol."


@pytest.mark.parametrize(
    "module,class_name,payload,envelope",
    [
        ("h6139_wire_write", "H6139WireWrite", "330502ffffff01ffae547f", True),
        ("h6139_wire_write", "H6139WireWrite", "33050301630102037f", True),
        ("h6139_wire_write", "H6139WireWrite", "33050e0132010102037f", True),
        ("h6139_wire_write", "H6139WireWrite", "33051331327f", True),
        ("h6139_status_reply", "H6139StatusReply", "aa0502ffffff01ffae547f", True),
        ("h6139_status_reply", "H6139StatusReply", "aa050e30327f", True),
        ("h6139_status_reply", "H6139StatusReply", "aa050dffffff0a8cffae547f", True),
        ("h6182_command_write", "H6182CommandWrite", "33050dffffff0a8cffae547f", True),
        ("h6182_command_write", "H6182CommandWrite", "330502ffffff01ffae547f", True),
        ("h6182_command_write", "H6182CommandWrite", "33050301630102037f", True),
        ("h6182_status_reply", "H6182StatusReply", "aa050dffffff01ffae547f", True),
        ("h6182_status_reply", "H6182StatusReply", "aa050301630102037f", True),
        ("h6182_modern_status_reply", "H6182ModernStatusReply", "aa050dffffff0a8cffae547f", True),
        ("h6182_modern_status_reply", "H6182ModernStatusReply", "aa051330327f", True),
        ("h6182_diy_body", "H6182DiyBody", "2a00003203ff0000007f", False),
        ("h6159_wire_write", "H6159WireWrite", "330502ffffff01ffae547f", True),
        ("h6159_wire_write", "H6159WireWrite", "33050301630102037f", True),
        ("h6159_wire_write", "H6159WireWrite", "33050e0132010102037f", True),
        ("h6159_status_reply", "H6159StatusReply", "aa0502ffffff01ffae547f", True),
        ("h6159_status_reply", "H6159StatusReply", "aa050e30327f", True),
        ("h6181_command_write", "H6181CommandWrite", "33050d01020300000000007f", True),
        ("h6181_status_query", "H6181StatusQuery", "aa05017f", True),
        ("h6181_status_reply", "H6181StatusReply", "aa050d010203000405067f", True),
        ("h6181_modern_status_reply", "H6181ModernStatusReply", "aa050dffffff0a8cffae547f", True),
        ("h6181_command_ack", "H6181CommandAck", "a102007f", True),
        ("h6181_diy_body", "H6181DiyBody", "2a00003203ff0000007f", False),
        ("h6181_music_body", "H6181MusicBody", "0102413001ff00000a507f", False),
    ],
)
def test_whole_strip_exact_model_roots_preserve_unqualified_suffixes(module, class_name, payload, envelope):
    raw = bytes.fromhex(payload)
    if envelope:
        raw = raw.ljust(19, b"\0")
        raw += bytes([xor_checksum(raw)])
    root = getattr(import_module(f"{_MODULE_PREFIX}{module}"), class_name).from_bytes(raw)
    root._read()
    assert root._io.is_eof()
    protocol_core._check_tree(root)
    assert protocol_core._write(root, len(raw)) == raw


@pytest.mark.parametrize("header", [0x33, 0xAA])
@pytest.mark.parametrize(
    "operation,payload,fields",
    [
        (
            "timer",
            "01081e160001a57f",
            {
                "state": 1,
                "open_hour": 8,
                "open_minute": 30,
                "close_hour": 22,
                "close_minute": 0,
                "slot": 1,
                "repeat_mask": 165,
            },
        ),
        ("sleep", "01801e0f7f", {"state": 1, "start_brightness": 128, "duration_minutes": 30, "remaining_minutes": 15}),
        (
            "wake",
            "01fe071ee1147f",
            {"state": 1, "target_brightness": 254, "hour": 7, "minute": 30, "repeat_mask": 225, "duration_minutes": 20},
        ),
    ],
)
def test_h6139_schedules_are_typed_losslessly_without_runtime_admission(header, operation, payload, fields):
    command = header == 0x33
    module, name = ("h6139_wire_write", "H6139WireWrite") if command else ("h6139_status_reply", "H6139StatusReply")
    opcode = {"timer": 0x0A, "sleep": 0x11, "wake": 0x12}[operation]
    raw = (bytes([header, opcode]) + bytes.fromhex(payload)).ljust(19, b"\0")
    raw += bytes([xor_checksum(raw)])
    root = getattr(import_module(f"{_MODULE_PREFIX}{module}"), name).from_bytes(raw)
    root._read()
    assert {field: getattr(root.body, field) for field in fields} == fields
    assert root.body.opaque == b"\x7f" + bytes(16 - len(fields))
    protocol_core._check_tree(root)
    assert protocol_core._write(root, len(raw)) == raw
    if command:
        with pytest.raises(ValueError):
            generated_protocol_adapter.require_profile_packet(raw, device_profile("H6139", 1, 1))


@pytest.mark.parametrize(
    "enabled,command,reply",
    [
        (False, "330e00000000000000000000000000000000003d", "aa0e0000000000000000000000000000000000a4"),
        (True, "330e01000000000000000000000000000000003c", "aa0e0100000000000000000000000000000000a5"),
    ],
)
def test_h6179_synthetic_current_adaptation_bytes(enabled, command, reply):
    profile = device_profile("H6179", 1, 1)
    assert generated_protocol_adapter.build_boolean_control(
        "limit", enabled, "H6179", profile=profile
    ) == bytes.fromhex(command)
    assert generated_protocol_adapter.build_boolean_control_query("limit", "H6179", profile=profile) == bytes.fromhex(
        "aa0e0000000000000000000000000000000000a4"
    )
    from custom_components.ha_govee_led_ble.coordinator_status import decode_status_frame, status_is_authorized

    decoded = decode_status_frame(bytes.fromhex(reply), "H6179", profile=profile)
    assert decoded is not None and status_is_authorized(decoded, profile)
    assert generated_protocol_adapter.parse_boolean_control(decoded.generated, "H6179", profile=profile) == {
        "limit": enabled
    }
    assert not status_is_authorized(decoded, device_profile("H6179", 10, 1))


def test_h6179_kelvin_command_uses_table_companion():
    assert build_color_temp(2000, "H6179") == bytes.fromhex("33050dffffff07d0ff8d0b00000000000000006a")


@pytest.mark.parametrize(
    "mixed,first",
    [
        (False, "a30001020400006403ff0000000000000000003c"),
        (True, "a300010204ff003206ff00000000ff0400000269"),
    ],
)
def test_h6179_newer_diy_synthetic_bytes(mixed, first):
    from custom_components.ha_govee_led_ble.effect_compiler import compile_effect
    from custom_components.ha_govee_led_ble.effect_domain import (
        EffectPair,
        LibraryItem,
        TypedMixedDiyEffect,
        TypedSingleDiyEffect,
    )

    content = (
        TypedMixedDiyEffect("H6179", (EffectPair(0, 0), EffectPair(2, 0)), 50, ((255, 0, 0), (0, 0, 255)))
        if mixed
        else TypedSingleDiyEffect("H6179", 0, 0, 100, ((255, 0, 0),))
    )
    compiled = compile_effect(
        LibraryItem.new("Synthetic revision fixture", content),
        "H6179",
        diy_code=0x1234,
        profile=device_profile("H6179", 10, 1),
    )
    assert compiled.upload_packets == (bytes.fromhex(first), bytes.fromhex("a3ff00000000000000000000000000000000005c"))


def _generated(module: str, class_name: str) -> type[Any]:
    return getattr(import_module(f"{_MODULE_PREFIX}{module}"), class_name)


@pytest.mark.parametrize(
    ("module", "class_name", "prefix"),
    [
        ("h60b0_command_write", "H60b0CommandWrite", "33300301"),
        ("h60b0_command_write", "H60b0CommandWrite", "33052c020101020300000100"),
        ("h60b0_status_query", "H60b0StatusQuery", "aa42"),
        ("h60b0_status_reply", "H60b0StatusReply", "aa42d00bb81e0fa028"),
        ("h60b0_command_ack", "H60b0CommandAck", "a30a00"),
        ("h60b0_command_ack", "H60b0CommandAck", "a35a00"),
        ("h60b0_command_ack", "H60b0CommandAck", "a3413300"),
    ],
)
def test_h60b0_candidate_roots_preserve_unqualified_suffixes(module, class_name, prefix):
    content = bytes.fromhex(prefix)
    padding = bytes(19 - len(content)) if module == "h60b0_status_query" else bytes(range(1, 20 - len(content)))
    content += padding
    data = content + bytes((xor_checksum(content),))
    parsed = _generated(module, class_name).from_bytes(data)
    parsed._read()
    assert protocol_core.serialize_native_body(parsed) == data


@pytest.mark.parametrize("selector", [0, 1])
@pytest.mark.parametrize("enabled", [0, 1])
def test_h1771_candidate_source_switch_preserves_unknown_tail(selector, enabled):
    tail = bytes(range(1, 16))
    payload = bytes((0x33, 0x36, selector, enabled)) + tail
    data = payload + bytes((xor_checksum(payload),))
    root = _generated("h1771_command_write", "H1771CommandWrite").from_bytes(data)
    root._read()
    assert int(root.body.source) == selector
    assert root.body.enabled == enabled
    assert root.body.unknown_tail == tail
    assert protocol_core.serialize_native_body(root) == data


@pytest.mark.parametrize(
    ("prefix", "sub", "field", "expected"),
    [
        ("3305150101020300000000000f00", "static", "mask", 15),
        ("33051502050300", "static", "mask", 3),
        ("33051503010a141e28", "static", "segment_percent", [10, 20, 30, 40]),
        ("330513ae63", "music", "mode", 174),
        ("33050afe00", "diy", "code", 254),
    ],
)
def test_h1771_candidate_command_fields_and_unknown_tail(prefix, sub, field, expected):
    content = bytes.fromhex(prefix)
    data = content + bytes(range(1, 20 - len(content)))
    data += bytes((xor_checksum(data),))
    root = _generated("h1771_command_write", "H1771CommandWrite").from_bytes(data)
    root._read()
    assert root.body.sub.name == sub
    detail = root.body.sub_body.static_body if sub == "static" else root.body.sub_body
    value = getattr(detail, field)
    assert (value.bits if field == "mask" else value) == expected
    assert detail.unknown_tail and detail.unknown_tail[-1] != 0
    assert protocol_core.serialize_native_body(root) == data


def test_h1771_candidate_bulk_source_flags_preserve_unknown_bits():
    raw = bytes.fromhex("360185dead")
    root = _generated("h1771_bulk", "H1771Bulk")()
    payload = root.Payload(KaitaiStream(io.BytesIO(raw)), _root=root)
    with pytest.raises(EOFError):
        payload._read()
    record = root.Record(KaitaiStream(io.BytesIO(raw)), _root=root)
    record._read()
    assert record.body.master_enabled and not record.body.source_0_enabled and record.body.source_1_enabled
    assert record.body.unknown_mask == 0x80


@pytest.mark.parametrize(("prefix", "field"), [("aa0501", "selector"), ("aaa501", "group")])
def test_h1771_candidate_query_preserves_unknown_tail(prefix, field):
    content = bytes.fromhex(prefix)
    data = content + bytes(range(1, 20 - len(content)))
    data += bytes((xor_checksum(data),))
    parsed = _generated("h1771_status_query", "H1771StatusQuery").from_bytes(data)
    parsed._read()
    assert getattr(parsed.body, field) == 1
    assert parsed.body.unknown_tail[-1] != 0
    assert protocol_core.serialize_native_body(parsed) == data


def test_h1771_candidate_mode_and_segment_readback():
    mode = bytes.fromhex("aa050d010fa0").ljust(19, b"\x7f")
    mode += bytes((xor_checksum(mode),))
    parsed = _generated("h1771_status_reply", "H1771StatusReply").from_bytes(mode)
    parsed._read()
    assert parsed.body.detail.kelvin == 4000
    assert parsed.body.detail.unknown_tail == bytes([0x7F]) * 13
    assert protocol_core.serialize_native_body(parsed) == mode

    segments = bytes.fromhex("aaa50164010203500405063c070809280a0b0c")
    segments += bytes((xor_checksum(segments),))
    parsed = _generated("h1771_status_reply", "H1771StatusReply").from_bytes(segments)
    parsed._read()
    assert [segment.brightness for segment in parsed.body.segments] == [100, 80, 60, 40]
    assert protocol_core.serialize_native_body(parsed) == segments


def test_h1771_candidate_diy_sections_and_scene_wrapper_round_trip():
    body = bytes.fromhex("1300060001013264a4060900010b31ff0001010203")
    root = _generated("h1771_diy_body", "H1771DiyBody").from_bytes(body + b"\xde\xad")
    root._read()
    assert root.body.first.body.kelvin == 1700
    assert root.body.first.body.brightness == 100
    assert root.body.second.body.parameter_1 == 255
    assert root.body.second.body.palette.colours[0].red == 1
    assert root.unknown_tail == b"\xde\xad"
    assert protocol_core.serialize_native_body(root) == body + b"\xde\xad"
    scene = _generated("h1771_diy_body", "H1771DiyBody").Scene(KaitaiStream(io.BytesIO(b"\x50" + body)), _root=root)
    scene._read()
    assert protocol_core.serialize_native_body(scene) == b"\x50" + body


def test_h1771_candidate_diy_preserves_unknown_section_types():
    body = bytes.fromhex("0a000300017faa030000dead")
    root = _generated("h1771_diy_body", "H1771DiyBody").from_bytes(body)
    root._read()
    assert root.body.first.body == b"\xaa"
    assert root.body.second.unknown_tail == b"\xde\xad"
    assert protocol_core.serialize_native_body(root) == body


@pytest.mark.parametrize(
    ("body", "background"),
    [
        ("0d0000000900010720010201010203", None),
        ("0e0000000a0001082009080701010203", (9, 8, 7)),
    ],
)
def test_h1771_candidate_diy_additional_palette_layouts(body, background):
    data = bytes.fromhex(body)
    root = _generated("h1771_diy_body", "H1771DiyBody").from_bytes(data)
    root._read()
    effect = root.body.second.body
    if background is not None:
        assert (effect.background.red, effect.background.green, effect.background.blue) == background
    assert (effect.palette.colours[0].red, effect.palette.colours[0].green, effect.palette.colours[0].blue) == (1, 2, 3)
    assert protocol_core.serialize_native_body(root) == data


@pytest.mark.parametrize(
    ("body", "mode", "style", "tail"),
    [
        ("040201020304050601dead", "rhythm", 1, bytes.fromhex("dead")),
        ("ae01010203beef", "expansion", None, bytes.fromhex("beef")),
    ],
)
def test_h1771_candidate_music_palette_preserves_suffix(body, mode, style, tail):
    data = bytes.fromhex(body)
    root = _generated("h1771_music_body", "H1771MusicBody").from_bytes(data)
    root._read()
    assert root.mode.name == mode
    assert (root.palette[0].red, root.palette[0].green, root.palette[0].blue) == (1, 2, 3)
    assert getattr(root.tail, "style", None) == style
    assert root.tail.unknown_tail == tail
    assert protocol_core.serialize_native_body(root) == data


@pytest.mark.parametrize(
    ("prefix", "mode", "field", "expected"),
    [
        ("330406", None, "register", 6),
        ("3305020c2238", "whole_device_colour", "rgb", (12, 34, 56)),
        ("33050b0c22380140", "legacy_colour", "segment_mask", 0x4001),
        ("3305111032", "legacy_music", "mode_id", "energetic"),
        ("3305111232010c2238", "legacy_music", "mode_id", "rolling"),
        ("3305111332010c2238", "legacy_music", "mode_id", "spectrum"),
        ("3305130532", "music", "mode_id", "energetic"),
        ("330504383f02", "scene", "code", 16184),
        ("330515010c223800000000000140", "static", "static_sub", 1),
    ],
)
def test_h6117_reconstructed_wire_fields_round_trip(prefix, mode, field, expected):
    """Reconstructed vectors, not captured H6117 commands."""
    data = bytes.fromhex(prefix).ljust(19, b"\x00")
    data += bytes((xor_checksum(data),))
    root = _generated("h6117_wire_write", "H6117WireWrite").from_bytes(data)
    root._read()
    assert protocol_core.serialize_native_body(root) == data
    if mode is None:
        assert getattr(root.body, field) == expected
    else:
        assert root.body.sub.name == mode
        body = root.body.sub_body.selector if mode == "music" else root.body.sub_body
        value = getattr(body, field)
        if field == "rgb":
            value = (value.red, value.green, value.blue)
        elif field == "mode_id":
            value = value.name
        assert value == expected


@pytest.mark.parametrize(
    "prefix",
    ["330406", "330504383f02", "33050afe00", "33051305320000", "330515010c223800000000000140"],
)
def test_h6117_candidate_writes_preserve_nonzero_unknown_tails(prefix):
    data = bytes.fromhex(prefix).ljust(19, b"\x87")
    data += bytes((xor_checksum(data),))
    root = _generated("h6117_wire_write", "H6117WireWrite").from_bytes(data)
    root._read()
    assert protocol_core.serialize_native_body(root) == data


@pytest.mark.parametrize(
    ("domain", "payload", "count", "tail"),
    [
        (0xA2, bytes((4, 1, 2, 3, 4, 5, 6, 7, 8, 9)) + b"\x87" * 7, 3, b"\x87" * 7),
        (0xA5, bytes((5, 10, 1, 2, 3, 20, 4, 5, 6, 30, 7, 8, 9)) + b"\x87" * 4, 3, None),
    ],
)
def test_h6117_candidate_pages_preserve_geometry_and_unused_bytes(domain, payload, count, tail):
    """Candidate pages do not establish device readback availability."""
    data = bytes((0xAA, domain)) + payload
    data += bytes((xor_checksum(data),))
    root = _generated("h6117_status_reply", "H6117StatusReply").from_bytes(data)
    root._read()
    assert len(root.body.segments) == count
    assert protocol_core.serialize_native_body(root) == data
    if tail is None:
        assert root.body.unused == [0x87] * 4
    else:
        assert root.body.unknown_tail == tail


@pytest.mark.parametrize("selector", [0x02, 0x0B, 0xFE])
def test_h6117_unqualified_static_and_unknown_mode_details_stay_opaque(selector):
    data = bytes((0xAA, 0x05, selector)) + b"\x87" * 16
    data += bytes((xor_checksum(data),))
    root = _generated("h6117_status_reply", "H6117StatusReply").from_bytes(data)
    root._read()
    assert root.body.mode_body == b"\x87" * 16
    assert protocol_core.serialize_native_body(root) == data


def test_h607c_endpoint_scene_keeps_named_v2_trailer_and_opaque_extensions():
    """Exact-SKU catalogue selector 16183, not device-verified."""
    raw = bytes.fromhex("0a01220000000400019797000014140300140201fa01ff96371000fa0000800000020001ff")
    root = _generated("h607c_scene_body", "H607cSceneBody").from_bytes(raw)
    root._read()
    assert root.num_records == 1
    record = root.records[0]
    trailer = _generated("h607c_scene_body", "H607cSceneBody").LayerTrailer.from_bytes(record.body.excess)
    trailer._read()
    assert (trailer.sub_device, trailer.extension, trailer.tail, trailer.unknown) == (0, b"\x00\x01", 255, b"")
    assert protocol_core.serialize_native_body(root) == raw
    runtime_root = protocol_core.H607cSceneBody.from_bytes(raw)
    runtime_root._read()
    for malformed in (b"", b"\x00\x02\x01", b"\x00\x02\x00\x01"):
        runtime_root.records[0].body.excess = malformed
        with pytest.raises(KaitaiStructError):
            generated_protocol_adapter.serialize_scene_body_param(runtime_root)


@pytest.mark.parametrize(
    ("module", "name", "raw"),
    [
        ("h607c_command_write", "H607cCommandWrite", "3305150111223300000000000110000000000033"),
        ("h607c_control", "H607cControl", "3330000100000000000000000000000000000002"),
        ("h607c_control", "H607cControl", "33a3000000000000000000000000000000000090"),
        ("h607c_control", "H607cControl", "33a3010000000000000000000000000000000091"),
        ("h607c_control", "H607cControl.GradualQuery", "aaa3000000000000000000000000000000000009"),
        ("h607c_status_query", "H607cStatusQuery", "aa070300000000000000000000000000000000ae"),
        ("h607c_status_reply", "H607cStatusReply", "aa07082585000000000000000000000000000005"),
        ("h607c_status_reply", "H607cStatusReply", "aaa3010000000000000000000000000000000008"),
        ("h607c_command_ack", "H607cCommandAck", "a3413300000000000000000000000000000000d1"),
        ("h607c_diy_body", "H607cDiyBody", "0b996a09593202ff00000000ff0000"),
        ("h607c_paint_body", "H607cPaintBody", "0900640000000102ff0000008f"),
        ("h607c_dreamview_group", "H607cDreamviewGroup", "010100076655443322110d"),
    ],
)
def test_h607c_reconstructed_fields_round_trip(module, name, raw):
    """Reconstructed vectors, not owner-verified."""
    data = bytes.fromhex(raw)
    parent, _, child = name.partition(".")
    root_type = _generated(module, parent)
    root = (getattr(root_type, child) if child else root_type).from_bytes(data)
    root._read()
    assert root._io.is_eof()
    assert protocol_core.serialize_native_body(root) == data


def test_h607c_reconstructed_native_notification_uses_the_ee_envelope():
    """Reconstructed asynchronous native flags, not a device reply."""
    data = bytes.fromhex("ee3025850000000000000000000000000000007e")
    root = _generated("h607c_control", "H607cControl").ZoneNotification.from_bytes(data)
    root._read()
    assert root.body.flags.mask == 0x85 and root.body.unknown_prefix == 37
    assert protocol_core.serialize_native_body(root) == data


@pytest.mark.parametrize(
    ("raw", "operation"),
    [
        ("3301010000000000000000000000000000000033", "power"),
        ("3304010000000000000000000000000000000036", "brightness"),
        ("3304640000000000000000000000000000000053", "brightness"),
        ("33050d112233000000000000000000000000003b", "mode"),
        ("33050dffffff0a8cffae54000000000000000047", "mode"),
        ("33050490110000000000000000000000000000b3", "mode"),
        ("33050a010000000000000000000000000000003d", "mode"),
    ],
)
def test_h600a_reconstructed_whole_bulb_commands(raw, operation):
    """Source-derived logical vectors, not owner-verified."""
    packet = bytes.fromhex(raw)
    root = _generated("h600a_command_write", "H600aCommandWrite").from_bytes(packet)
    root._read()
    assert root.opcode.name == operation and xor_checksum(packet) == 0
    generated_protocol_adapter.require_profile_packet(packet, get_profile("H600A"))
    if root.is_static:
        actual = (
            build_color_temp(int(root.body.detail.kelvin), "H600A")
            if root.body.detail.kelvin
            else build_color_rgb(17, 34, 51, "H600A")
        )
        assert actual == packet


@pytest.mark.parametrize(
    ("raw", "subtype", "success"),
    [
        ("a3010000000000000000000000000000000000a2", 1, True),
        ("a3040000000000000000000000000000000000a7", 4, True),
        ("a3040100000000000000000000000000000000a6", 4, False),
    ],
)
def test_h600a_reconstructed_upload_results(raw, subtype, success):
    """Source-derived A3 results establish acceptance only, not rendering."""
    packet = bytes.fromhex(raw)
    root = _generated("h600a_command_ack", "H600aCommandAck").from_bytes(packet)
    root._read()
    assert xor_checksum(packet) == 0 and root.is_upload
    assert generated_protocol_adapter.upload_ack_success(root, subtype, protocol=0xA3) is success


@pytest.mark.parametrize(
    ("on", "command", "reply"),
    [
        (True, "3301010000000000000000000000000000000033", "aa010100000000000000000000000000000000aa"),
        (False, "3301000000000000000000000000000000000032", "aa010000000000000000000000000000000000ab"),
    ],
)
def test_h6006_power(on: bool, command: str, reply: str) -> None:
    profile = get_profile("H6006")
    assert generated_protocol_adapter.build_power(on, "H6006") == bytes.fromhex(command)
    frame = bytes.fromhex(reply)
    parsed = generated_protocol_adapter.parse_status(frame, profile=profile)
    assert parsed is not None and parsed.domain.name == "power" and parsed.body.is_on == int(on)
    assert generated_protocol_adapter.parse_status(frame[:-1], profile=profile) is None
    assert generated_protocol_adapter.parse_status(frame[:-1] + b"\x00", profile=profile) is None


@pytest.mark.parametrize("kelvin", [2700, 4000, 6500])
def test_h6006_basic_commands(kelvin: int) -> None:
    profile = get_profile("H6006")
    for packet in (
        build_color_temp(kelvin, "H6006"),
        build_color_rgb(17, 34, 51, "H6006"),
        generated_protocol_adapter.build_brightness(50, "H6006"),
    ):
        generated_protocol_adapter.require_profile_packet(packet, profile)


@pytest.mark.parametrize("model", ["H600A", "H6006"])
def test_whole_bulb_reconstructed_static_reply_preserves_unknowns(model):
    packet = bytes.fromhex("aa050d11223300000000000000000000000000a2")
    root = _generated("h600a_status_reply", "H600aStatusReply").from_bytes(packet)
    root._read()
    assert root.body.mode.name == "static_colour" and root.body.detail.kelvin == 0
    parsed = parse_color_mode(root, model)
    assert parsed.rgb_color == (17, 34, 51) and parsed.color_temp_kelvin is None


@pytest.mark.parametrize(
    ("raw", "group", "count", "brightness"),
    [
        ("aaa501640102033204050600000000000000005f", 1, 3, True),
        ("aaa50300000000630d0e0f000000000000000063", 3, 2, True),
        ("aaa201010203040506000000000000000000000e", 1, 3, False),
        ("aaa2030000000d0e0f0000000000000000000007", 3, 2, False),
    ],
)
def test_h6072_reconstructed_three_record_pages(raw, group, count, brightness):
    root = _generated("h6072_status_reply", "H6072StatusReply").from_bytes(bytes.fromhex(raw))
    root._read()
    assert root.body.group == group and root.body.num_segments == count
    assert len(root.body.segments) == count
    assert hasattr(root.body.segments[0], "brightness") is brightness
    assert root._io.is_eof()


@pytest.mark.parametrize(
    ("raw", "legacy"),
    [
        ("330514ffffff0898ff982900ff000000000000fc", True),
        ("33051501ffffff0898ff9829ff000000000000fc", False),
    ],
)
def test_h6072_reconstructed_kelvin_commands(raw, legacy):
    root = _generated("h6072_command_write", "H6072CommandWrite").from_bytes(bytes.fromhex(raw))
    root._read()
    body = root.body.sub_body if legacy else root.body.sub_body.static_body
    assert body.kelvin == 2200
    assert (body.rgb_direct.red, body.rgb_direct.green, body.rgb_direct.blue) == (255, 255, 255)
    assert (body.mask if legacy else body.mask.bits) == 0xFF


def test_h6097_synthetic_frames_keep_unknown_music_and_ordinary_setting_fields():
    # Structural hypotheses, not hardware-verified.
    status_root = _generated("h6097_status_reply", "H6097StatusReply")
    setting = status_root.from_bytes(bytes.fromhex("aa410201000000000000000000000000000000e8"))
    setting._read()
    assert setting.domain.name == "power_on_behaviour"
    assert setting.body.availability == 2 and setting.body.state.name == "on"
    music = status_root.from_bytes(bytes.fromhex("aa0513052a0101ff00000000000000000000006c"))
    music._read()
    assert music.body.detail.mode.name == "energetic" and music.body.detail.sensitivity == 42
    assert not music.body.detail.is_legacy
    assert music.body.detail.unknown_tail.startswith(bytes.fromhex("0101ff0000"))
    write_root = _generated("h6097_music_write", "H6097MusicWrite")
    selector = write_root.from_bytes(bytes.fromhex("330513052a00000000000000000000000000000a"))
    selector._read()
    assert not selector.selector.is_legacy
    assert not hasattr(selector.selector, "rgb")


CommandWrite = _generated("command_write", "CommandWrite")
StatusReply = _generated("status_reply", "StatusReply")
StatusQuery = _generated("status_query", "StatusQuery")
H6199StatusQuery = _generated("h6199_status_query", "H6199StatusQuery")
H6199StatusReply = _generated("h6199_status_reply", "H6199StatusReply")
H6199CommandAck = _generated("h6199_command_ack", "H6199CommandAck")
H6099DreamviewFrame = _generated("h6099_dreamview_frame", "H6099DreamviewFrame")
H6199DreamviewFrame = _generated("h6199_dreamview_frame", "H6199DreamviewFrame")
H6199Pact1WireWrite = _generated("h6199_pact1_wire_write", "H6199Pact1WireWrite")
H6179CommandWrite = _generated("h6179_command_write", "H6179CommandWrite")
H6179DiyBody = _generated("h6179_diy_body", "H6179DiyBody")
H6179StatusQuery = _generated("h6179_status_query", "H6179StatusQuery")
H6179StatusReply = _generated("h6179_status_reply", "H6179StatusReply")
H6125StatusReply = _generated("h6125_status_reply", "H6125StatusReply")
H6125WireWrite = _generated("h6125_wire_write", "H6125WireWrite")
H60aBulk = _generated("h60a_bulk", "H60aBulk")
H60a6Control = _generated("h60a6_control", "H60a6Control")
H60a6CommandAck = _generated("h60a6_command_ack", "H60a6CommandAck")
H60a6LegacyWrite = _generated("h60a6_legacy_write", "H60a6LegacyWrite")
H6076MusicBody = _generated("h6076_music_body", "H6076MusicBody")
H6076MusicWrite = _generated("h6076_music_write", "H6076MusicWrite")
H6076StatusReply = _generated("h6076_status_reply", "H6076StatusReply")
H6102StatusReply = _generated("h6102_status_reply", "H6102StatusReply")
H6102WireWrite = _generated("h6102_wire_write", "H6102WireWrite")
H7025MusicBody = _generated("h7025_music_body", "H7025MusicBody")
H7025MusicWrite = _generated("h7025_music_write", "H7025MusicWrite")
H6179ScheduleWrite = _generated("h6179_schedule_write", "H6179ScheduleWrite") if _GENERATED_DIR else None
DiyType03 = _generated("diy_type03", "DiyType03")
DiyType04 = _generated("diy_type04", "DiyType04")
H6199EffectUpload = _generated("h6199_effect_upload", "H6199EffectUpload")
WorkshopBody = _generated("workshop_body", "WorkshopBody")
SceneType1Body = _generated("scene_type1_body", "SceneType1Body")
SceneBody = _generated("scene_body", "SceneBody")
MusicBody = _generated("music_body", "MusicBody")
MusicStream = _generated("music_stream", "MusicStream")
H6199WifiBody = _generated("h6199_wifi_body", "H6199WifiBody")
H6199WifiProvision = _generated("h6199_wifi_provision", "H6199WifiProvision")
H6199WifiResult = _generated("h6199_wifi_result", "H6199WifiResult")

COMMAND_STATIC = bytes.fromhex("330515010000000e10ffcb8dff7f000000000005")
# 2020 public H6125 boot log: brightness register write 0xfe and the 0x14 register reply.
H6125_BRIGHTNESS_WRITE = bytes.fromhex("3304fe00000000000000000000000000000000c9")
H6125_BRIGHTNESS_REPLY = bytes.fromhex("aa041400000000000000000000000000000000ba")
# Submode 0x11 layouts follow the reconstructed layout; no identified H6125 evidence exists.
H6125_MUSIC_WRITE = bytes.fromhex("33051111320101ff0000000000000000000000fb")
H6125_MUSIC_STATUS = bytes.fromhex("aa051111320101ff000000000000000000000062")
# Reporter's decrypted HCI frames.  The selector fields were listed before padding and checksum.
H6076_ENERGETIC = bytes.fromhex("33050f006301ff000000000000000000000000a4")
H6076_RHYTHM_AT_LEFT = bytes.fromhex("33050f040001000000000000000000000000003c")
H6076_TORCH_SELECTOR = bytes.fromhex("33050f506300000000000000000000000000000a")
H6076_TORCH_BODY = (
    bytes.fromhex("a3000102415007ff0000ff7f00ffff0000ff0036"),
    bytes.fromhex("a3ff0000ff00ffff8b00ff0000000000000000d7"),
)
# Owner-reported H6076 segment group 2 reply (3 rendered-white records + 4 zero bytes).
H6076_SEGMENT_GROUP2_STATUS = bytes.fromhex("aaa50264ff922764ff922764ff92270000000037")
H6076_STATIC_KELVIN_STATUS = bytes.fromhex("aa0515010a8c000000000000000000000000003d")
# Firmware 1.04.05: static status has a gradual bit but no Kelvin echo.
H6076_STATIC_NO_KELVIN_STATUS = bytes.fromhex("aa051501000000000000000000000000000000bb")
STATUS_SEGMENTS = bytes.fromhex("aaa50164ff880d64ff880d64ff880d0000000010")
H617A_SEGMENT_QUERY = bytes.fromhex("aaa505000000000000000000000000000000000a")
H6199_SEGMENT_QUERY = bytes.fromhex("aaa504000000000000000000000000000000000b")
H6199_POWER_ACK = bytes.fromhex("3301000000000000000000000000000000000032")
H6199_MODE_ACK = bytes.fromhex("3305000000000000000000000000000000000036")
H6199_DISPLAY_ACK = bytes.fromhex("33a900000000000000000000000000000000009a")
H6199_RELATIVE_BRIGHTNESS_ACK = bytes.fromhex("33ae00000000000000000000000000000000009d")
H6179_MODE_QUERY = bytes.fromhex("aa050100000000000000000000000000000000ae")
H6179_STATIC = bytes.fromhex("33050d0a141e000000000000000000000000003b")
H6179_LEGACY_COLOUR = bytes.fromhex("3305020a141e0000000000000000000000000034")
H6179_STATUS = bytes.fromhex("aa050d12345600000000000000000000000000d2")
H6179_DIY = bytes.fromhex("feff003206ff00000000ff0400000200")
H6179_SCHEDULE = bytes.fromhex("33091314040401091e000000000000000000002b")


@pytest.mark.parametrize(
    "frame",
    (
        "aa050e006300ff0000000000000000000000003d",
        "aa050e016300ff0000000000000000000000003c",
    ),
)
def test_h6179_automatic_music_consumes_inactive_stored_colour(frame):
    # Synthetic full frames reconstructed from the abbreviated owner report.
    parsed = _parse(H6179StatusReply, bytes.fromhex(frame))
    detail = parsed.body.detail
    assert detail.automatic_colour
    assert (detail.fixed_colour.red, detail.fixed_colour.green, detail.fixed_colour.blue) == (255, 0, 0)
    assert not any(detail.opaque)


# Identical H6199 notification observed three times on 2026-09-17.
H6199_DIY_UPLOAD_ACK = bytes.fromhex("a3040000000000000000000000000000000000a7")
# H6199 Pact 1 producer fixtures, not physical-device verified.
H6199_PACT1_BRIGHTNESS_WRITE = bytes.fromhex("33048800000000000000000000000000000000bf")
H6199_PACT1_RGB_WRITE = bytes.fromhex("33050b2060a00000ff7f0000000000000000005d")
TYPE03_PAINTED = bytes.fromhex(
    "0105030900640101010f01ff7f000001ff9a000101ffb0000201ffc3000301ffd4000401ffe3000501fff2000601ffff000701eeff000801dbff000901c6ff000a01adff000b0190ff000c0169ff000d0100ff000e"
)
TYPE04_FLAT = bytes.fromhex("0102040000640cff0000ff7d00ffff0000ff00000000000000000000000000000000")
TYPE04_COMBO = bytes.fromhex("010204ff003315ff0000ff7f00ffff0000ff000000ff00ffff8b00ff040000010000")
H6199_DIY = bytes.fromhex("01020400005c15ff0000ff7d00ffff0000ff000000ff00ffff8b00ff000000000000")
WORKSHOP = bytes.fromhex(
    "01030201200001000f1001ff000080141401801403ff00000000ff00ff00000080000080000000000000000000000000000000"
)
SCENE_TYPE1 = bytes.fromhex(
    "0103018306fff5000500ffffff0500ffe9ff0500ffffff0500ffe9d90500fff8ff060004ff1e00ff5a00ff3200ff7800000000"
)
SCENE_TYPE2 = bytes.fromhex(
    "01070203260001000a0201ff1901b40a0a02c8140500ff000000ffffffff0000ff00ff6b140196000000002300020f050201ff1401fb000001fa0a0400fffb00ff4b4747ff00ff1b000000000000001a000000010201ff0501c8141402ee140100ffff0000000000000000000000000000000000000000"
)
MUSIC_BODY = bytes.fromhex("0102413007ff0000ff7f00ffff0000ff000000ff00ffff8b00ff0a14000000000000")
MUSIC_STREAM = bytes.fromhex("a5028356000080")
WIFI_BODY = bytes.fromhex(
    "0746414b454e4554083132333435363738000a0000001868747470733a2f2f6465766963652e676f7665652e636f6d0000"
)
WIFI_PROVISION = bytes.fromhex("a111010746414b454e45540831323334353637d8")
WIFI_RESULT_SUCCESS = bytes.fromhex("ee110000000000000000000000000000000000ff")
WIFI_RESULT_FAILURE = bytes.fromhex("ee110100000000000000000000000000000000fe")


def _parse(root_type: type[Any], data: bytes) -> Any:
    stream = KaitaiStream(io.BytesIO(data))
    parsed = root_type(stream)
    parsed._read()
    assert stream.pos() == len(data)
    return parsed


@pytest.mark.parametrize("header", ["33", "aa"])
@pytest.mark.parametrize(("values", "apply_area", "content_mode"), [("0100", 1, 0), ("07fe", 7, 254)])
def test_dreamview_video_settings_fields_preserve_unknown_codes(header, values, apply_area, content_mode):
    payload = bytes.fromhex(f"{header}600a{values}1234").ljust(19, b"\x00")
    packet = payload + bytes((xor_checksum(payload),))
    parsed = H6099DreamviewFrame(False, KaitaiStream(io.BytesIO(packet)))
    parsed._read()
    assert parsed.command is H6099DreamviewFrame.Command.video_settings
    assert parsed.body.apply_area == apply_area
    assert parsed.body.content_mode == content_mode
    assert parsed.body.unknown == bytes.fromhex("1234") + b"\x00" * 12
    parsed._check()


def test_h6199_legacy_dreamview_reply_and_negative_completion():
    reply = bytes.fromhex("aa5207fe12340000000000000000000000000027")
    parsed = H6199DreamviewFrame(False, KaitaiStream(io.BytesIO(reply)))
    parsed._read()
    assert parsed.command.name == "video_settings"
    assert (parsed.body.apply_area, parsed.body.content_mode) == (7, 254)
    assert parsed.body.unknown == bytes.fromhex("1234") + bytes(13)
    rejected = _parse(H6199DreamviewFrame.Acknowledgement, bytes.fromhex("a3500100000000000000000000000000000000f2"))
    assert rejected.operation.name == "replace_group" and not rejected.is_success


def test_h6102_owner_register_reply_and_candidate_write():
    for raw, legacy, reply_hex in (
        (235, 235, "aa04eb0000000000000000000000000000000045"),
        (255, 254, "aa04ff0000000000000000000000000000000051"),
    ):
        reply = bytes.fromhex(reply_hex)
        assert xor_checksum(reply) == 0
        parsed = _parse(H6102StatusReply, reply)
        assert parsed.body.register == raw
        assert parsed.body.legacy_register == legacy
        assert parsed.body.unknown_tail == bytes(16)
    write = bytes.fromhex("33048800000000000000000000000000000000bf")
    assert xor_checksum(write) == 0
    assert _parse(H6102WireWrite, write).body.register == 136
    for mode_name, frame_hex in (
        ("energetic", "3305111032000000000000000000000000000005"),
        ("rhythm", "3305111132000000000000000000000000000004"),
        ("spectrum", "3305111232000000000000000000000000000007"),
        ("rolling", "3305111332000000000000000000000000000006"),
        ("bloom", "3305113032000000000000000000000000000025"),
        ("shiny", "3305113132000000000000000000000000000024"),
        ("separation", "3305113232000000000000000000000000000027"),
        ("hopping", "3305113332000000000000000000000000000026"),
        ("piano_keys", "3305113432000000000000000000000000000021"),
        ("fountain", "3305113532000000000000000000000000000020"),
        ("day_and_night", "3305113732000000000000000000000000000022"),
    ):
        music_frame = bytes.fromhex(frame_hex)
        assert xor_checksum(music_frame) == 0
        parsed_music = _parse(H6102WireWrite, music_frame)
        assert parsed_music.body.sub == H6102WireWrite.ModeSub.music
        assert parsed_music.body.sub_body.mode_id.name == mode_name
        assert parsed_music.body.sub_body.sensitivity == 50
    legacy_rgb = bytes.fromhex("33050b0c2238ff7f0000000000000000000000ab")
    assert xor_checksum(legacy_rgb) == 0
    parsed_rgb = _parse(H6102WireWrite, legacy_rgb)
    assert parsed_rgb.body.sub == H6102WireWrite.ModeSub.legacy_colour
    assert parsed_rgb.body.sub_body.segment_mask == 0x7FFF


@pytest.fixture
def h7020_profile():
    return get_profile("H7020")


@pytest.mark.parametrize(
    ("requested_kelvin", "kelvin", "companion"),
    [(2000, 2300, "ff9d33"), (4000, 4000, "ffd5a1"), (9000, 6700, "fefaff")],
)
def test_h7020_kelvin_and_four_byte_masks(h7020_profile, requested_kelvin, kelvin, companion):
    from custom_components.ha_govee_led_ble.light_commands import parse_static_write

    for mask in (0x7FFF, 0x3FFFFFFF):
        profile = replace(h7020_profile, segment_count=mask.bit_count())
        packet = build_color_temp(requested_kelvin, "H7020", profile=profile)
        expected = b"\x33\x05\x15\x01\xff\xff\xff" + kelvin.to_bytes(2, "big")
        expected += bytes.fromhex(companion) + mask.to_bytes(4, "little") + bytes(3)
        assert packet == expected + bytes([xor_checksum(expected)])
        static = parse_static_write(packet, profile=profile)
        assert static is not None and static.whole_strip
        assert static.kelvin == kelvin and static.rgb is None
        assert static.kelvin_companion_rgb == tuple(bytes.fromhex(companion))
        generated_protocol_adapter.require_profile_packet(packet, profile)


def test_h7020_mask_bounds_preserve_legacy_encoding(h7020_profile):
    from custom_components.ha_govee_led_ble.light_commands import build_segment_color, parse_static_write

    packet = build_segment_color([1, 16, 30], 1, 2, 3, profile=h7020_profile)
    parsed = parse_static_write(packet, profile=h7020_profile)
    assert parsed is not None and parsed.segment_mask == 0x20008001
    generated_protocol_adapter.require_profile_packet(packet, h7020_profile)
    fifteen = replace(h7020_profile, segment_count=15)
    assert build_color_rgb(1, 2, 3, profile=fifteen) == build_color_rgb(1, 2, 3, "H617A")
    with pytest.raises(ValueError, match="geometry"):
        generated_protocol_adapter.require_profile_packet(packet, fifteen)
    with pytest.raises(ValueError, match="out of range"):
        build_segment_color([31], 1, 2, 3, profile=h7020_profile)


def test_h7020_configuration_and_paged_roots(h7020_profile):
    adapter = generated_protocol_adapter
    assert adapter.build_colour_mode_query(profile=h7020_profile) == bytes.fromhex(
        "aa050100000000000000000000000000000000ae"
    )
    query = adapter.build_configured_strings_query(h7020_profile)
    assert query == bytes.fromhex("aa0f0000000000000000000000000000000000a5")
    command = adapter.build_configured_strings(2, h7020_profile)
    assert command == bytes.fromhex("330f02000000000000000000000000000000003e")
    for count in (0, 3, True):
        with pytest.raises(ValueError):
            adapter.build_configured_strings(count, h7020_profile)
    raw = bytes.fromhex("aa0f02") + bytes(range(16))
    parsed = adapter.parse_status(raw + bytes([xor_checksum(raw)]), profile=h7020_profile)
    assert parsed.body.count == 2 and parsed.body.unknown_tail == bytes(range(16))
    raw = bytes.fromhex("aaa50a250102032604050627070809aabbccdd")
    parsed = adapter.parse_status(raw + bytes([xor_checksum(raw)]), profile=h7020_profile)
    assert parsed.body.group == 10 and parsed.body.num_segments == 3
    assert parsed.body.unused == [0xAA, 0xBB, 0xCC, 0xDD]
    assert [segment.brightness for segment in parsed.body.segments] == [37, 38, 39]
    for group in (0, 11):
        with pytest.raises(ValueError):
            adapter.build_segment_query(group, profile=h7020_profile)


@pytest.mark.parametrize("count", (8, 16, 23, 24))
def test_h7029_configuration_carries_exact_bulb_geometry(count):
    adapter = generated_protocol_adapter
    profile = get_profile("H7029")

    command = adapter.build_configured_strings(count, profile)
    raw = command[:-1]
    assert raw[:3] == bytes((0x33, 0x0F, count)) and command[-1] == xor_checksum(raw)

    reply = bytes((0xAA, 0x0F, count)) + bytes(range(16))
    parsed = adapter.parse_status(reply + bytes([xor_checksum(reply)]), profile=profile)
    assert parsed.body.count == count


def test_h7029_configuration_rejects_unsupported_geometry():
    profile = get_profile("H7029")
    for count in (1, 2, 7, 15, 25, True):
        with pytest.raises(ValueError):
            generated_protocol_adapter.build_configured_strings(count, profile)


def test_h7020_power_memory_ack_is_not_state(h7020_profile):
    adapter = generated_protocol_adapter
    packet = adapter.build_boolean_control("power_off_memory", True, "H7020", profile=h7020_profile)
    assert packet == bytes.fromhex("3341010000000000000000000000000000000073")
    reply = bytes.fromhex("aa410100000000000000000000000000000000ea")
    parsed = adapter.parse_status(reply, profile=h7020_profile)
    assert adapter.parse_boolean_control(parsed, "H7020", profile=h7020_profile) == {"power_off_memory": True}
    ack = bytes.fromhex("3341000000000000000000000000000000000072")
    assert adapter.parse_status(ack, profile=h7020_profile) is None
    assert adapter.parse_command_ack_result(ack, "H7020", profile=h7020_profile).parsed.is_success


@pytest.mark.parametrize(
    ("literal", "protocol", "success"),
    [
        ("a3587f0000000000000000000000000000000084", 0xA3, True),
        ("a3580001000000000000000000000000000000fa", 0xA3, False),
        ("a4580000000000000000000000000000000000fc", 0xA4, True),
        ("a4580100000000000000000000000000000000fd", 0xA4, False),
    ],
)
def test_h60a6_native_ack_status_offsets(literal, protocol, success):
    frame = bytes.fromhex(literal)
    parsed = _parse(H60a6CommandAck, frame)
    assert parsed.protocol_id == protocol and parsed.is_success is success
    result = generated_protocol_adapter.parse_command_ack_result(frame, "H60A6")
    assert result.rejection is None and result.parsed is not None
    assert generated_protocol_adapter.upload_ack_success(result.parsed, 0x58, protocol=protocol) is success
    assert generated_protocol_adapter.upload_ack_success(result.parsed, 0x58, protocol=0x33) is None


def test_h60a_bulk_and_native_zone_direct_bytes():
    """Synthetic producer fixtures, not physical-device verified."""
    parsed = _parse(H60aBulk, bytes.fromhex("ac000100050300050304630000000000000000ca"))
    assert parsed.body.frame_count == 1 and parsed.body.final_size == 5
    payload = _parse(H60aBulk.Payload, parsed.body.payload[: parsed.body.final_size])
    assert payload.records[0].body.detail.scene_id == 99
    zones = _parse(H60a6Control.ZoneNotification, bytes.fromhex("ee3001018001000000000000000000000000005f"))
    assert zones.is_on and not zones.panel_enabled and zones.ring_enabled
    assert zones.panel_flags == 0x80


@pytest.mark.parametrize(
    ("literal", "rgb", "kelvin", "preview"),
    [
        ("33050d010203000000000000000000000000003b", (1, 2, 3), 0, (0, 0, 0)),
        ("33050dffffff0fa0ffcea60000000000000000fc", (255, 255, 255), 4000, (255, 206, 166)),
    ],
)
def test_h60a6_legacy_whole_device_direct_bytes(literal, rgb, kelvin, preview):
    parsed = _parse(H60a6LegacyWrite, bytes.fromhex(literal))
    assert (parsed.rgb_direct.red, parsed.rgb_direct.green, parsed.rgb_direct.blue) == rgb
    assert parsed.kelvin == kelvin
    assert (parsed.rgb_preview.red, parsed.rgb_preview.green, parsed.rgb_preview.blue) == preview


@pytest.mark.parametrize("kelvin", [None, 4000])
def test_h60a6_legacy_transform_preserves_whole_device_colour(kelvin):
    profile = device_profile("H60A6", 1, 1)
    logical = (
        build_color_rgb(1, 2, 3, "H60A6", profile=profile)
        if kelvin is None
        else build_color_temp(kelvin, "H60A6", profile=profile)
    )
    wire = protocol_transforms.h60a6_legacy_outbound_transform(logical)
    parsed = _parse(H60a6LegacyWrite, wire)
    assert parsed.kelvin == (kelvin or 0) and xor_checksum(wire) == 0
    assert (parsed.rgb_direct.red, parsed.rgb_direct.green, parsed.rgb_direct.blue) == (
        (1, 2, 3) if kelvin is None else (255, 255, 255)
    )
    segmented = device_profile("H60A6", 1, 2)
    masked = build_segment_color([2], 1, 2, 3, "H60A6", profile=segmented)
    with pytest.raises(ValueError):
        protocol_transforms.h60a6_legacy_outbound_transform(masked)


@pytest.mark.parametrize("selector", [0, 1])
def test_shared_colour_mode_query_selectors(selector: int) -> None:
    packet = generated_protocol_adapter.build_colour_mode_query(selector=selector)
    parsed = _parse(StatusQuery, packet)
    assert parsed.domain.name == "colour_mode" and parsed.body.selector == selector
    assert parsed.body.zeros == [0] * 16


@pytest.mark.parametrize("model,opcode", [("H607C", 0x30), ("H60B2", 0x36)])
def test_native_source_codec_rejects_unknown_selector(model, opcode) -> None:
    payload = bytes((0x33, opcode, 0xFF, 1)).ljust(19, b"\0")
    frame = payload + bytes((xor_checksum(payload),))
    result = generated_protocol_adapter.parse_command_result(frame, model)
    assert result.parsed is None and result.rejection is ProtocolParseRejection.SEMANTIC_REJECTED
    with pytest.raises(ValueError):
        generated_protocol_adapter.require_profile_packet(frame, get_profile(model))


def test_three_head_mode_only_status_does_not_invent_static_colour(hass) -> None:
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H60B2", configuration_url=None)
    coordinator.install_static_color(kelvin=4000)
    prior = coordinator.rgb_color
    mode_only = bytes.fromhex("aa051500000000000000000000000000000000ba")
    coordinator._notify_callback(None, bytearray(mode_only))
    assert coordinator.color_mode is ParsedMode.COLOUR
    assert coordinator.rgb_color == prior and coordinator.color_temp_kelvin == 4000
    assert coordinator.segment_state_source == "initial"
    assert "rgb_color" not in coordinator._field_revisions
    assert "color_temp_kelvin" not in coordinator._field_revisions


def test_three_head_power_register_and_notification_are_distinct_observations(hass) -> None:
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H60B2", configuration_url=None)
    coordinator._notify_started_monotonic = 0.0
    register = bytes.fromhex("aa360100017f").ljust(19, b"\0")
    coordinator._notify_callback(None, bytearray(register + bytes([xor_checksum(register)])))
    assert coordinator.boolean_control_state == {
        "bottom_enabled": True,
        "middle_enabled": False,
        "top_enabled": True,
    }
    assert "is_on" not in coordinator._field_revisions
    notification = bytes.fromhex("ee30017d").ljust(19, b"\0")
    coordinator._notify_callback(None, bytearray(notification + bytes([xor_checksum(notification)])))
    assert coordinator.is_on is True
    assert coordinator.boolean_control_state == {
        "bottom_enabled": False,
        "middle_enabled": True,
        "top_enabled": True,
    }
    prior = coordinator.capture_effect_control_state()
    from custom_components.ha_govee_led_ble.effect_deployments import PriorControlState

    assert prior.middle_enabled is True
    assert PriorControlState.from_dict(prior.to_dict()).middle_enabled is True


def test_h617a_direct_register_replay_not_device_verified(hass) -> None:
    """H617A HW 3.01.01/FW 3.02.24, direct queries on 2026-09-16."""
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H617A", configuration_url=None)
    coordinator.install_static_color(kelvin=4000)
    static = bytes.fromhex("aa051500000000000000000000000000000000ba")
    detail = _parse(StatusReply, static).body.mode_body
    assert detail.kelvin == 0 and detail.unknown_tail == bytes(13)
    coordinator._notify_callback(None, bytearray(static))
    # Both AA0500 and AA0501 returned this mode-only reply after a 4000 K write.
    pages = [
        "aaa501640000ff64ffcda664ffcda60000000095",
        "aaa50264ffcda664ffcda664ffcda600000000fd",
        "aaa50364ffcda664ffcda664ffcda600000000fc",
        "aaa50464ffcda664ffcda664ffcda600000000fb",
        "aaa50564ffcda664ffcda664ffcda600000000fa",
    ]
    for first, expected in (
        (pages[0], (0, 0, 255)),
        ("aaa50164ffb96964ffcda664ffcda60000000045", (255, 185, 105)),
    ):
        for raw in (first, *pages[1:]):
            packet = bytes.fromhex(raw)
            assert xor_checksum(packet) == 0
            coordinator._notify_callback(None, bytearray(packet))
        assert coordinator.segment_colors == [expected] + [(255, 205, 166)] * 14
        assert coordinator.segment_brightness == [100] * 15
        assert coordinator.segment_state_source == "observed"

    for raw, mode in (
        ("aa0513043200012060a00000000000000000006b", "spectrum"),
        ("aa0513063200012060a000000000000000000069", "rolling"),
    ):
        packet = bytes.fromhex(raw)
        assert xor_checksum(packet) == 0
        parsed = parse_color_mode(_parse(StatusReply, packet), "H617A")
        assert parsed.music_mode == mode
        assert parsed.music_sensitivity == 50
        assert parsed.music_color == (32, 96, 160)

    count = _parse(StatusReply, bytes.fromhex("aa0f0f00000000000000000000000000000000aa"))
    assert count.domain == 0x0F and count.body.light_count == 15
    assert count.body.is_valid and count.body.unknown == bytes(16)
    # The count reply is currently raw/unnamed, not a physical-IC observation.


def test_h617a_schema_counterexamples_are_synthetic() -> None:
    """Document current parser limits, without claiming these replies occurred live."""
    query = _parse(StatusQuery, bytes.fromhex("aa050100000000000000000000000000000000ae"))
    assert query.body.selector == 1
    hopping = _parse(MusicBody, bytes.fromhex("0102413301ff0000ff0000326101030206"))
    assert hopping.tail.speed == 0x61
    assert (hopping.tail.piece_length_min, hopping.tail.piece_length_max) == (1, 3)
    assert (hopping.tail.piece_count_min, hopping.tail.piece_count_max) == (2, 6)
    piano = _parse(MusicBody, bytes.fromhex("0102413401ff0000000f0b0407"))
    assert (piano.tail.gradient, piano.tail.key_count, piano.tail.speed) == (0, 15, 11)
    assert (piano.tail.off_minimum, piano.tail.off_maximum) == (4, 7)
    # New music reads ID/sensitivity only; the synthetic suffix stays opaque.
    music = _parse(StatusReply, bytes.fromhex("aa0513303200012060a00000000000000000005f"))
    selector = music.body.mode_body
    assert selector.mode_id.name == "bloom" and selector.sensitivity == 50
    assert not selector.is_legacy
    assert not hasattr(selector, "has_fixed_colour") and not hasattr(selector, "rgb")
    assert music.body._raw_mode_body[2:] == bytes.fromhex("00012060a0000000000000000000")
    parsed = parse_color_mode(music, "H617A")
    assert parsed.music_color is None and not parsed.music_color_present and parsed.music_calm is None
    # A real successful ordinary ACK parses as a write, but is never state evidence.
    ack = _parse(CommandWrite, H6199_POWER_ACK)
    assert ack.body.is_on == 0
    flat = _parse(DiyType04, bytes.fromhex("01020401003203ff000000"))
    assert flat.body.padding == [0]  # This octet is the empty sequence length.


def test_h6199_direct_register_extensions_not_device_verified() -> None:
    diy = _parse(H6199StatusReply, bytes.fromhex("aa050afe0000000000000000000000000000005b"))
    assert diy.body.mode.name == "diy" and diy.body.detail.code == 254
    static = _parse(H6199StatusReply, bytes.fromhex("aa051501000000000000000000000000000000bb"))
    assert static.body.detail.gradient == 1
    for raw, domain, value in (
        ("aa3001000000000000000000000000000000009b", "strip_direction", 1),
        ("aa3101000000000000000000000000000000009a", "camera_position", 1),
        ("aa32010000000000000000000000000000000099", "camera_status", 1),
        ("aaa3010000000000000000000000000000000008", "gradient", 1),
    ):
        packet = bytes.fromhex(raw)
        assert xor_checksum(packet[:-1]) == packet[-1]
        parsed = _parse(H6199StatusReply, packet)
        assert parsed.domain.name == domain and parsed.body.value == value
    for raw, opcode in (
        ("3330000000000000000000000000000000000003", "strip_direction"),
        ("3331000000000000000000000000000000000002", "camera_position"),
        ("33a3000000000000000000000000000000000090", "gradient"),
    ):
        assert _parse(H6199CommandAck, bytes.fromhex(raw)).opcode.name == opcode


@pytest.fixture
def static_coordinator(hass, monkeypatch):
    if not _GENERATED_DIR:
        pytest.skip("Synthetic static layout is an all-schema fixture, not a runtime root")
    schema = "synthetic_static_status_reply"
    monkeypatch.setitem(
        protocol_core._STATUS_ROOTS,
        "test-static",
        (schema, _generated(schema, "SyntheticStaticStatusReply")),
    )
    monkeypatch.setitem(
        MODEL_PROFILES,
        "H7001",
        ModelProfile(
            "Synthetic static colour fixture",
            color_temp_range=(2000, 9000),
            command_grammar="H617A",
            status_grammar="test-static",
            read_domains=frozenset({ReadDomain.COLOUR_MODE, ReadDomain.SEGMENTS}),
            supports_rgb=True,
            supports_color_temperature=True,
            static_readback_echoes_color=True,
            static_readback_kelvin=True,
            segment_count=15,
            segment_group_size=3,
            supports_segment_writes=True,
            whole_device_mask_override=0x7FFF,
        ),
    )
    return GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H7001", configuration_url=None)


def _static_reply(*, rgb=None, kelvin=None):
    payload = bytes((0xAA, 5, 0x15, int(rgb is not None) | (int(kelvin is not None) << 1)))
    if rgb is not None:
        payload += bytes(rgb)
    if kelvin is not None:
        payload += kelvin.to_bytes(2, "little")
    payload = payload.ljust(19, b"\x00")
    return bytearray(payload + bytes((xor_checksum(payload),)))


def _static_segments(coordinator, rgb):
    for group in range(1, 6):
        payload = bytes((0xAA, 0xA5, group, *([100, *rgb] * 3))).ljust(19, b"\x00")
        coordinator._notify_callback(None, bytearray(payload + bytes((xor_checksum(payload),))))


def _static_scene_reply(selector=65000):
    payload = (bytes.fromhex("aa0504") + selector.to_bytes(2, "little")).ljust(19, b"\x00")
    return bytearray(payload + bytes((xor_checksum(payload),)))


@pytest.mark.parametrize("method", ["refresh", "observe"])
@pytest.mark.parametrize("kelvin", [None, 4200])
@pytest.mark.parametrize("return_static", [False, True])
async def test_static_verification_rejects_newer_mode(static_coordinator, virtual_clock, method, kelvin, return_static):
    coord = static_coordinator
    field = "rgb_color" if kelvin is None else "color_temp_kelvin"
    value = (1, 2, 3) if kelvin is None else kelvin

    async def write(_uuid, _packet, **_kwargs):
        coord._notify_callback(None, _static_reply(rgb=(1, 2, 3), kelvin=kelvin))
        coord._notify_callback(None, _static_scene_reply())
        if return_static:
            coord._notify_callback(None, _static_reply())

    coord._client = MagicMock(is_connected=True, write_gatt_char=AsyncMock(side_effect=write))
    coord._ensure_connected = AsyncMock(return_value=coord._client)
    if method == "refresh":
        assert await coord.refresh_state(RefreshRequest(**{field: value}, timeout=0.01)) is (
            None if return_static else False
        )
    else:
        assert await coord.async_observe_effect({field: value}, timeout=0.01) is not True
    assert not coord._expected_state
    assert coord.color_mode is (ParsedMode.COLOUR if return_static else ParsedMode.SCENE)

    async def current_write(_uuid, _packet, **_kwargs):
        coord._notify_callback(None, _static_reply(rgb=(1, 2, 3), kelvin=kelvin))

    coord._client.write_gatt_char.side_effect = current_write
    if method == "refresh":
        assert await coord.refresh_state(RefreshRequest(**{field: value}, timeout=0.01)) is True
    else:
        assert await coord.async_observe_effect({field: value}, timeout=0.01) is True


@pytest.mark.parametrize("rgb", [(1, 2, 3), table_kelvin_rgb(4200)])
def test_static_mode_roundtrip_releases_historical_authority(static_coordinator, rgb):
    coord = static_coordinator
    light = GoveeBLELight(coord)
    coord._notify_callback(None, _static_reply(kelvin=4200))
    coord._notify_callback(None, _static_scene_reply())
    assert coord.color_temp_kelvin == 4200 and coord.color_temp_kelvin_source == "retained"
    coord._notify_callback(None, _static_reply())
    _static_segments(coord, rgb)
    assert coord.rgb_color == rgb and coord.rgb_color_source == "segment"
    assert coord._field_revisions["color_temp_kelvin"] == 1
    assert light.color_mode is (ColorMode.COLOR_TEMP if rgb == table_kelvin_rgb(4200) else ColorMode.RGB)


def test_static_mode_only_repeat_keeps_current_direct_precedence(static_coordinator):
    coord = static_coordinator
    coord._notify_callback(None, _static_reply(kelvin=4200))
    coord._notify_callback(None, _static_reply())
    _static_segments(coord, (1, 2, 3))
    assert coord.color_temp_kelvin == 4200 and coord.color_temp_kelvin_source == "observed"
    assert coord._field_revisions["color_temp_kelvin"] == 1


@pytest.mark.parametrize(
    ("model", "frame"),
    [
        ("H617A", "aa05049d0800000000000000000000000000003e"),
        ("H617A", "aa050a2003000000000000000000000000000086"),
        ("H617A", "aa051303580100000000000000000000000000e6"),
        ("H6199", "aa050000012a01370000000000000000000000b2"),
    ],
)
def test_every_nonstatic_notification_demotes_direct_authority(static_coordinator, model, frame):
    coord = static_coordinator
    coord._notify_callback(None, _static_reply(rgb=(1, 2, 3), kelvin=4200))
    coord.model, coord.profile = model, MODEL_PROFILES[model]
    if model == "H6199":
        coord.pact_type, coord.pact_code = 2, 1
        coord._confirmed_identity_fields.add("pact")
    coord._notify_callback(None, bytearray.fromhex(frame))
    assert coord.color_mode is not ParsedMode.COLOUR
    assert coord.rgb_color_source == coord.color_temp_kelvin_source == "retained"
    assert coord.rgb_color == (1, 2, 3) and coord.color_temp_kelvin == 4200
    assert coord._field_revisions["rgb_color"] == coord._field_revisions["color_temp_kelvin"] == 1


def test_local_mode_command_releases_direct_authority(static_coordinator):
    coord = static_coordinator
    coord._notify_callback(None, _static_reply(kelvin=4200))
    coord._arm_expected(generated_protocol_adapter.build_h617a_scene(65000))
    assert coord.color_temp_kelvin_source == "retained" and coord.color_temp_kelvin == 4200
    coord._expected_state.clear()
    coord._notify_callback(None, _static_reply())
    _static_segments(coord, (1, 2, 3))
    assert coord.color_temp_kelvin is None and coord.rgb_color == (1, 2, 3)


@pytest.mark.parametrize(
    ("model", "frame"),
    [
        ("H617A", "aa05049d0800000000000000000000000000003e"),
        ("H617A", "aa051303580100000000000000000000000000e6"),
        ("H6199", "aa050000012a01370000000000000000000000b2"),
    ],
)
async def test_static_failure_never_restores_stale_mode_siblings(hass, model, frame):
    coord = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", model, configuration_url=None)
    if model == "H6199":
        coord.pact_type, coord.pact_code = 2, 1
        coord._confirmed_identity_fields.add("pact")
        coord._resolve_device_profile()
        coord.async_prepare_identity_gated_control = AsyncMock(return_value=lambda: None)
    coord.is_on = True
    coord._notify_callback(None, bytearray.fromhex(frame))
    assert coord.active_mode != "colour"

    async def send(_packet, **_kwargs):
        coord._notify_callback(None, bytearray.fromhex("aa051501000000000000000000000000000000bb"))
        raise RuntimeError("failed with fresh static mode")

    coord.send_command = AsyncMock(side_effect=send)
    with pytest.raises(HomeAssistantError):
        await GoveeBLELight(coord).async_turn_on(rgb_color=(1, 2, 3))
    assert coord.active_mode == "colour" and coord.color_mode is ParsedMode.COLOUR
    assert coord.effect is None and coord.scene_code is None and coord.diy_code is None
    assert coord.music_mode == coord.video_mode == "off"


@pytest.mark.parametrize("fail", [False, True])
async def test_clear_effect_preserves_newer_scene_notification(static_coordinator, monkeypatch, fail):
    coord = static_coordinator
    coord.profile = replace(coord.profile, segment_count=0, supports_segment_writes=False)
    monkeypatch.setitem(MODEL_PROFILES, coord.model, coord.profile)
    coord.is_on = True
    coord._notify_callback(None, _static_reply(rgb=(1, 2, 3)))
    coord._pre_mode_snapshot = coord._capture_static_state()

    async def read(_uuid, _packet, **_kwargs):
        coord._notify_callback(None, _static_scene_reply(2))

    coord._client = MagicMock(is_connected=True, write_gatt_char=AsyncMock(side_effect=read))
    coord._ensure_connected = AsyncMock(return_value=coord._client)
    coord._notification_token = object()
    coord._notify_started_monotonic = time.monotonic() - 1

    async def send(packets, *, write_guard, **_kwargs):
        for _packet in packets:
            write_guard()
            coord.control_write_attempts += 1
            coord._notify_callback(None, _static_scene_reply())
            if fail:
                raise RuntimeError("effect-off write failed")

    coord.async_write_effect_sequence = AsyncMock(side_effect=send)
    with pytest.raises((RuntimeError, ValueError), match="effect-off write failed|Static restoration context changed"):
        await coord.async_restore_pre_mode()
    assert coord.color_mode is ParsedMode.SCENE and coord.scene_code == 65000
    assert coord.active_mode == "scene"


@pytest.mark.parametrize("model", ["H617A", "H7001"])
@pytest.mark.parametrize("kelvin", [None, 4200])
@pytest.mark.parametrize("new_reply", ["none", "static", "scene", "segments", "partial_segments"])
async def test_static_failure_rolls_back_coherent_state(static_coordinator, model, kelvin, new_reply):
    coord = static_coordinator
    coord.model, coord.profile = model, MODEL_PROFILES[model]
    coord.is_on = True
    coord._notify_callback(None, _static_scene_reply())
    _static_segments(coord, (9, 8, 7))
    coord._segment_groups_observed.add(1)
    coord._segment_query_colors = list(coord.segment_colors)
    coord._segment_query_brightness = list(coord.segment_brightness)
    before = (coord.segment_state_observed_at, set(coord._segment_groups_observed), list(coord._segment_query_colors))
    light = GoveeBLELight(coord)

    async def send(_packet, **_kwargs):
        if new_reply == "static":
            coord._notify_callback(None, _static_reply(rgb=(1, 2, 3)) if model == "H7001" else _static_reply())
        elif new_reply == "scene":
            coord._notify_callback(None, _static_scene_reply())
        elif new_reply == "segments":
            _static_segments(coord, (4, 5, 6))
        elif new_reply == "partial_segments":
            coord._notify_callback(None, bytearray.fromhex("aaa50164ff880d64ff880d64ff880d0000000010"))
        raise RuntimeError("static write failed")

    coord.send_command = AsyncMock(side_effect=send)
    with pytest.raises(HomeAssistantError):
        await light.async_turn_on(**({"rgb_color": (1, 2, 3)} if kelvin is None else {"color_temp_kelvin": kelvin}))
    if new_reply == "none":
        assert coord.active_mode == "scene" and coord.color_mode is ParsedMode.SCENE and coord.scene_code == 65000
        assert coord.segment_state_source == "observed" and coord.segment_colors == [(9, 8, 7)] * 15
        assert (coord.segment_state_observed_at, coord._segment_groups_observed, coord._segment_query_colors) == before
    elif new_reply in {"scene", "segments", "partial_segments"}:
        assert coord.active_mode == "scene" and coord.scene_code == 65000
        if new_reply == "segments":
            assert coord.segment_colors == [(4, 5, 6)] * 15 and coord.segment_state_source == "observed"
        elif new_reply == "partial_segments":
            assert coord.segment_colors == [(9, 8, 7)] * 15 and coord.segment_state_source == "observed"
            assert coord.segment_state_observed_at == before[0]
            assert coord._segment_groups_observed == {1}
            assert coord._segment_query_colors[:3] == [(255, 136, 13)] * 3
    else:
        assert coord.active_mode == "colour" and coord.color_mode is ParsedMode.COLOUR and coord.scene_code is None
        assert coord.effect is None and coord.music_mode == coord.video_mode == "off"


def test_static_direct_notification_provenance_and_projection(static_coordinator):
    coord = static_coordinator
    coord.is_on = True
    light = GoveeBLELight(coord)
    rgb = table_kelvin_rgb(4200)
    frame = _static_reply(rgb=rgb, kelvin=4200)
    parsed = generated_protocol_adapter.parse_status_result(bytes(frame), coord.model)
    assert parse_color_mode(parsed.parsed, coord.model).color_temp_kelvin == 4200
    coord._notify_callback(None, frame)
    assert coord.rgb_color == rgb and coord.color_temp_kelvin == 4200
    assert coord.rgb_color_source == coord.color_temp_kelvin_source == "observed"
    assert coord._field_revisions["rgb_color"] == coord._field_revisions["color_temp_kelvin"] == 1
    assert light.color_mode is ColorMode.COLOR_TEMP and light.color_temp_kelvin == 4200
    assert light.state_attributes["color_mode"] is ColorMode.COLOR_TEMP
    _static_segments(coord, (1, 2, 3))
    assert coord.segment_state_source == "observed"
    assert coord.rgb_color == rgb and coord.color_temp_kelvin == 4200
    coord._notify_callback(None, _static_reply(rgb=rgb))
    assert coord.color_temp_kelvin == 4200 and coord.color_temp_kelvin_source == "retained"
    assert coord._field_revisions["color_temp_kelvin"] == 1
    coord._notify_callback(None, _static_reply(rgb=(1, 2, 3)))
    assert coord.color_temp_kelvin is None and coord.color_temp_kelvin_source == "initial"
    assert coord._field_revisions["color_temp_kelvin"] == 1
    assert light.color_mode is ColorMode.RGB and light.rgb_color == (1, 2, 3)
    assert light.state_attributes["color_mode"] is ColorMode.RGB
    coord._notify_callback(None, _static_reply(kelvin=5000))
    assert light.color_mode is ColorMode.COLOR_TEMP and light.color_temp_kelvin == 5000


@pytest.mark.parametrize("kelvin", [None, 4200])
async def test_static_verification_needs_fresh_accepted_fields(static_coordinator, virtual_clock, kelvin):
    coord = static_coordinator
    rgb = (1, 2, 3) if kelvin is None else None
    field = "rgb_color" if rgb is not None else "color_temp_kelvin"
    value = rgb if rgb is not None else kelvin
    coord.install_static_color(rgb=rgb, kelvin=kelvin)
    coord._arm_expected(build_color_rgb(*rgb, coord.model) if rgb else build_color_temp(kelvin, coord.model))
    coord._client = MagicMock(is_connected=True)
    coord._ensure_connected = AsyncMock(return_value=coord._client)
    frame = _static_reply(rgb=(9, 8, 7), kelvin=2000)

    async def query(**kwargs):
        assert kwargs["query_color_mode"]
        coord._notify_callback(None, frame)
        return True

    coord._send_state_queries = AsyncMock(side_effect=query)
    assert await coord.async_observe_effect({field: value}, timeout=0.001) is None
    assert field not in coord._field_revisions
    frame = _static_reply()
    assert not await coord.refresh_state(RefreshRequest(**{field: value}, timeout=0.001))
    frame = _static_reply(rgb=rgb, kelvin=kelvin)
    assert await coord.refresh_state(RefreshRequest(**{field: value}, timeout=0.01))
    assert await coord.async_observe_effect({field: value}, timeout=0.01) is True
    revision = coord._field_revisions[field]
    coord._notify_callback(None, _static_reply(rgb=(9, 8, 7), kelvin=2000))
    assert coord._field_revisions[field] == revision and getattr(coord, field) == value
    coord._expected_state.clear()
    frame = _static_reply(rgb=(9, 8, 7), kelvin=2000)
    assert await coord.async_observe_effect({field: value}, timeout=0.01) is False


@pytest.mark.parametrize("during", ["before", "state", "extra", "segments"])
@pytest.mark.parametrize("observation", ["rgb", "kelvin", "segments", "mode"])
async def test_static_restore_cannot_overwrite_notifications(static_coordinator, during, observation):
    coord = static_coordinator
    light = GoveeBLELight(coord)
    stored = {
        "color_mode": ColorMode.COLOR_TEMP,
        "color_temp_kelvin": 4200,
        "segment_colors": [[4, 5, 6]] * 15,
        "segment_brightness": [50] * 15,
    }

    def notify():
        if observation == "segments":
            coord.color_mode = ParsedMode.COLOUR
            _static_segments(coord, (1, 2, 3))
        elif observation == "mode":
            coord.color_mode = ParsedMode.MUSIC
        else:
            coord._notify_callback(
                None, _static_reply(rgb=(1, 2, 3)) if observation == "rgb" else _static_reply(kelvin=5000)
            )

    async def state():
        if during in {"state", "segments"}:
            notify()
        return SimpleNamespace(attributes={} if during == "extra" else stored)

    async def extra():
        notify()
        return RestoredExtraData(stored)

    light.async_get_last_state = AsyncMock(side_effect=state)
    light.async_get_last_extra_data = AsyncMock(side_effect=extra)
    if during == "before":
        notify()
    if during != "segments":
        await light._async_restore_static_color()
    await light._async_restore_segments()
    assert coord.color_temp_kelvin != 4200
    assert coord.segment_state_source != "restored"
    if observation == "rgb":
        assert light.rgb_color == (1, 2, 3) and light.color_mode is ColorMode.RGB
    elif observation == "kelvin":
        assert light.color_temp_kelvin == 5000 and light.color_mode is ColorMode.COLOR_TEMP
    elif observation == "segments":
        assert coord.segment_colors == [(1, 2, 3)] * 15
    else:
        assert coord.color_mode is ParsedMode.MUSIC


def test_static_segment_companion_retains_but_does_not_observe_kelvin(static_coordinator):
    coord = static_coordinator
    coord.color_mode = ParsedMode.COLOUR
    coord.install_static_color(kelvin=4200, source="restored")
    _static_segments(coord, table_kelvin_rgb(4200))
    assert coord.color_temp_kelvin == 4200 and coord.color_temp_kelvin_source == "restored"
    assert coord.rgb_color_source == "segment" and coord._field_revisions["rgb_color"] == 1
    assert "color_temp_kelvin" not in coord._field_revisions
    _static_segments(coord, (1, 2, 3))
    assert coord.color_temp_kelvin is None and "color_temp_kelvin" not in coord._field_revisions
    coord._notify_callback(None, _static_reply(kelvin=5000))
    assert coord.color_temp_kelvin == 5000 and coord.color_temp_kelvin_source == "observed"


@pytest.mark.parametrize("rgb", [True, False])
async def test_static_local_write_keeps_notification_source(static_coordinator, rgb):
    coord = static_coordinator
    coord.is_on = True
    coord._power_known = True
    light = GoveeBLELight(coord)
    light.async_write_ha_state = MagicMock()
    frame = _static_reply(rgb=(1, 2, 3)) if rgb else _static_reply(kelvin=4200)

    async def send(packet, **_kwargs):
        coord._arm_expected(packet)
        coord._notify_callback(None, frame)

    coord.send_command = AsyncMock(side_effect=send)
    coord.refresh_state = AsyncMock(return_value=True)
    await light.async_turn_on(**({"rgb_color": (1, 2, 3)} if rgb else {"color_temp_kelvin": 4200}))
    field = "rgb_color" if rgb else "color_temp_kelvin"
    assert getattr(coord, f"{field}_source") == "observed"
    assert coord._field_revisions[field] == 1
    assert light.color_mode is (ColorMode.RGB if rgb else ColorMode.COLOR_TEMP)


@pytest.mark.parametrize("restore", ["pre_mode", "recovery"])
async def test_static_command_restoration_is_not_observation(static_coordinator, monkeypatch, restore):
    coord = static_coordinator
    # Direct-colour recovery is separate from observed per-segment restoration.
    coord.profile = replace(coord.profile, segment_count=0, supports_segment_writes=False)
    monkeypatch.setitem(MODEL_PROFILES, coord.model, coord.profile)
    coord.segment_colors = []
    coord.segment_brightness = []
    coord.is_on = True
    coord._notify_callback(None, _static_reply(kelvin=4200))
    prior = coord.capture_effect_control_state()
    coord._pre_mode_snapshot = coord._capture_static_state()
    coord.install_static_color(rgb=(1, 2, 3))
    coord._client = MagicMock(is_connected=True, write_gatt_char=AsyncMock())
    coord._ensure_connected = AsyncMock(return_value=coord._client)
    monkeypatch.setattr(coord, "_renew_foreground_lease", lambda: None)
    coord.refresh_state = AsyncMock(return_value=True)
    if restore == "pre_mode":
        coord._notification_token = object()
        coord._notify_started_monotonic = time.monotonic() - 1

        async def refresh(request):
            if request.required_domains is not None:
                coord._notify_callback(None, _static_scene_reply())
            return True

        coord.refresh_state.side_effect = refresh
        await coord.async_restore_pre_mode()
    else:
        assert await coord.async_restore_effect_control_state(prior, overwritten_diy_code=None)
    assert coord.color_temp_kelvin == 4200 and coord.color_temp_kelvin_source == "optimistic"
    assert coord._field_revisions["color_temp_kelvin"] == 1
    if restore == "recovery":
        coord.refresh_state.assert_awaited_once_with(RefreshRequest(color_temp_kelvin=4200))
    assert coord._client.write_gatt_char.await_args.args[1] == build_color_temp(4200, coord.model)


async def test_static_verification_uses_actual_colour_query(static_coordinator):
    coord = static_coordinator

    async def write(_uuid, packet, **_kwargs):
        assert packet == generated_protocol_adapter.build_colour_mode_query(coord.model)
        coord._notify_callback(None, _static_reply(rgb=(1, 2, 3), kelvin=4200))

    coord._client = MagicMock(is_connected=True, write_gatt_char=AsyncMock(side_effect=write))
    coord._ensure_connected = AsyncMock(return_value=coord._client)
    assert await coord.refresh_state(RefreshRequest(rgb_color=(1, 2, 3), color_temp_kelvin=4200))
    assert await coord.async_observe_effect({"rgb_color": (1, 2, 3), "color_temp_kelvin": 4200}) is True


@pytest.mark.parametrize("method", ["refresh", "observe"])
@pytest.mark.parametrize("segment_rgb", [(1, 2, 3), (4, 5, 6)])
async def test_direct_rgb_verification_rejects_segment_only_evidence(
    static_coordinator, virtual_clock, method, segment_rgb
):
    coord = static_coordinator
    coord.install_static_color(rgb=(1, 2, 3))

    async def write(_uuid, packet, **_kwargs):
        assert packet == generated_protocol_adapter.build_colour_mode_query(coord.model)
        coord._notify_callback(None, _static_reply())
        _static_segments(coord, segment_rgb)

    coord._client = MagicMock(is_connected=True, write_gatt_char=AsyncMock(side_effect=write))
    coord._ensure_connected = AsyncMock(return_value=coord._client)
    if method == "refresh":
        assert await coord.refresh_state(RefreshRequest(rgb_color=(1, 2, 3), timeout=0.01)) is None
    else:
        assert await coord.async_observe_effect({"rgb_color": (1, 2, 3)}, timeout=0.01) is None
    assert coord.rgb_color == segment_rgb and coord.rgb_color_source == "segment"
    assert coord._field_revisions["rgb_color"] > 0
    assert coord._field_revisions["segment_colors"] > 0


def test_static_readback_requires_qualified_fields_and_valid_kelvin(static_coordinator):
    coord = static_coordinator
    coord._notify_callback(None, _static_reply(kelvin=0))
    assert coord.color_mode is ParsedMode.COLOUR
    assert "color_temp_kelvin" not in coord._field_revisions
    coord._notify_callback(None, _static_reply(kelvin=1))
    assert coord.packet_log[-1]["reason"] == "semantic_rejected"
    coord.profile = replace(coord.profile, static_readback_echoes_color=False, static_readback_kelvin=False)
    coord._notify_callback(None, _static_reply(rgb=(1, 2, 3), kelvin=4200))
    assert "rgb_color" not in coord._field_revisions and "color_temp_kelvin" not in coord._field_revisions


async def test_static_failed_write_rollback_keeps_fresh_notification(static_coordinator):
    coord = static_coordinator
    coord.is_on = True
    light = GoveeBLELight(coord)

    async def send(_packet, **_kwargs):
        coord._notify_callback(None, _static_reply(rgb=(1, 2, 3)))
        raise RuntimeError("write failed after notification")

    coord.send_command = AsyncMock(side_effect=send)
    with pytest.raises(HomeAssistantError):
        await light.async_turn_on(color_temp_kelvin=4200)
    assert coord.rgb_color == (1, 2, 3) and coord.rgb_color_source == "observed"
    assert coord.color_temp_kelvin is None and light.color_mode is ColorMode.RGB


def test_static_segment_write_releases_direct_precedence(static_coordinator):
    coord = static_coordinator
    coord._notify_callback(None, _static_reply(rgb=(1, 2, 3), kelvin=4200))
    coord.mark_segment_state_optimistic(colours=[(4, 5, 6)] * 15)
    assert coord.rgb_color_source == coord.color_temp_kelvin_source == "retained"
    _static_segments(coord, (4, 5, 6))
    assert coord.rgb_color == (4, 5, 6) and coord.rgb_color_source == "segment"
    assert coord.color_temp_kelvin is None and coord._field_revisions["color_temp_kelvin"] == 1


@pytest.mark.parametrize("kelvin", [None, 4200])
async def test_failed_segment_write_preserves_fresh_static_provenance(static_coordinator, kelvin):
    coord = static_coordinator
    coord.install_static_color(rgb=(9, 8, 7))

    async def send(_packet, *, write_guard, on_write=None):
        write_guard()
        coord._notify_callback(None, _static_reply(rgb=(1, 2, 3), kelvin=kelvin))
        raise RuntimeError("segment write failed after notification")

    coord.send_command = AsyncMock(side_effect=send)
    coord.async_refresh_segments = AsyncMock(return_value=False)
    with pytest.raises(RuntimeError, match="segment write failed"):
        await coord.async_paint_segments(SegmentPaintRequest([([1], (4, 5, 6))]))
    assert coord.rgb_color_source == "observed"
    if kelvin is not None:
        assert coord.color_temp_kelvin_source == "observed"
    _static_segments(coord, (4, 5, 6))
    assert coord.rgb_color == (1, 2, 3) and coord.color_temp_kelvin == kelvin
    assert coord.rgb_color_source == "observed"


@pytest.mark.parametrize("extra", [False, True])
@pytest.mark.parametrize("change", ["companion", "mode_roundtrip"])
async def test_static_restore_rechecks_companion_and_mode_revision(static_coordinator, extra, change):
    coord = static_coordinator
    coord.color_mode = ParsedMode.COLOUR
    light = GoveeBLELight(coord)
    stored = {"color_mode": ColorMode.COLOR_TEMP, "color_temp_kelvin": 4200}

    def notify():
        if change == "companion":
            _static_segments(coord, table_kelvin_rgb(4200))
        else:
            coord.color_mode = ParsedMode.MUSIC
            coord._mark_received(ReadDomain.COLOUR_MODE, "color_mode")
            coord._notify_callback(None, _static_reply())

    async def state():
        if not extra:
            notify()
        return SimpleNamespace(attributes={} if extra else stored)

    async def extra_data():
        notify()
        return RestoredExtraData(stored)

    light.async_get_last_state = AsyncMock(side_effect=state)
    light.async_get_last_extra_data = AsyncMock(side_effect=extra_data)
    await light._async_restore_static_color()
    if change == "companion":
        assert coord.color_temp_kelvin == 4200 and coord.color_temp_kelvin_source == "restored"
        assert light.color_mode is ColorMode.COLOR_TEMP
    else:
        assert coord.color_temp_kelvin is None
    assert "color_temp_kelvin" not in coord._field_revisions


@pytest.mark.parametrize("model", ["H617A", "H6199"])
async def test_static_direct_verification_is_not_enabled_for_existing_models(hass, model):
    coord = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", model, configuration_url=None)
    coord._ensure_connected = AsyncMock()
    assert not await coord.refresh_state(RefreshRequest(rgb_color=(1, 2, 3)))
    assert not await coord.refresh_state(RefreshRequest(color_temp_kelvin=4200))
    assert await coord.async_observe_effect({"rgb_color": (1, 2, 3)}) is None
    assert await coord.async_observe_effect({"color_temp_kelvin": 4200}) is None
    coord._ensure_connected.assert_not_called()


REPRESENTATIVE_ROOTS = (
    pytest.param(
        _generated("h605c_static_write", "H605cStaticWrite"),
        bytes.fromhex("33051501ffffff0bb8ffb969ff7f0000000000c1"),
        id="H605C public nominal 3000K wider-mask observation",
    ),
    pytest.param(
        _generated("h605c_effect_upload", "H605cEffectUpload"),
        TYPE03_PAINTED,
        id="H605C candidate shared physical paint structure",
    ),
    pytest.param(
        _generated("h605c_effect_upload", "H605cEffectUpload"),
        TYPE04_COMBO,
        id="H605C candidate mixed palette structure",
    ),
    pytest.param(
        _generated("h605c_music_write", "H605cMusicWrite"),
        bytes.fromhex("330513032a00011122330000000000000000000d"),
        id="H605C candidate Rhythm selector",
    ),
    pytest.param(
        H7025MusicWrite,
        bytes.fromhex("330513032a01011122330000000000000000000c"),
        id="H7025 synthetic explicit Rhythm",
    ),
    pytest.param(
        H7025MusicBody,
        bytes.fromhex("010241340201020304050600050a0404"),
        id="H7025 reported Piano tail with synthetic palette",
    ),
    pytest.param(
        H7025MusicBody,
        bytes.fromhex("010241480201020304050601010103aabb"),
        id="H7025 synthetic Hopping unknown tail",
    ),
    pytest.param(CommandWrite, COMMAND_STATIC, id="H617A command"),
    pytest.param(StatusReply, STATUS_SEGMENTS, id="H617A status"),
    pytest.param(StatusQuery, H617A_SEGMENT_QUERY, id="H617A segment query"),
    pytest.param(H6199StatusQuery, H6199_SEGMENT_QUERY, id="H6199 segment query"),
    pytest.param(H6199CommandAck, H6199_DISPLAY_ACK, id="H6199 command acknowledgement"),
    pytest.param(H6199CommandAck, H6199_DIY_UPLOAD_ACK, id="H6199 DIY upload acknowledgement"),
    pytest.param(H6199Pact1WireWrite, H6199_PACT1_BRIGHTNESS_WRITE, id="H6199 Pact 1 brightness producer fixture"),
    pytest.param(H6199Pact1WireWrite, H6199_PACT1_RGB_WRITE, id="H6199 Pact 1 RGB producer fixture"),
    pytest.param(
        H6199Pact1WireWrite,
        bytes.fromhex("33050b2060a00000ff7f0102030405060708095c"),
        id="H6199 Pact 1 synthetic unknown RGB tail",
    ),
    pytest.param(
        H6199Pact1WireWrite,
        bytes.fromhex("3304880102030405060708090a0b0c0d0e0f10af"),
        id="H6199 Pact 1 synthetic unknown brightness tail",
    ),
    pytest.param(H6179CommandWrite, H6179_STATIC, id="H6179 command"),
    pytest.param(H6179CommandWrite, H6179_LEGACY_COLOUR, id="H6179 legacy colour evidence"),
    pytest.param(H6179DiyBody, H6179_DIY, id="H6179 DIY"),
    pytest.param(H6179StatusQuery, H6179_MODE_QUERY, id="H6179 status query"),
    pytest.param(H6179StatusReply, H6179_STATUS, id="H6179 status"),
    pytest.param(H6125WireWrite, H6125_BRIGHTNESS_WRITE, id="H6125 brightness register write"),
    pytest.param(H6125StatusReply, H6125_BRIGHTNESS_REPLY, id="H6125 brightness register reply"),
    pytest.param(H6125WireWrite, H6125_MUSIC_WRITE, id="H6125 submode 0x11 music write"),
    pytest.param(H6125StatusReply, H6125_MUSIC_STATUS, id="H6125 submode 0x11 music status"),
    pytest.param(H6076StatusReply, H6076_SEGMENT_GROUP2_STATUS, id="H6076 owner segment group 2 status"),
    pytest.param(H6076StatusReply, H6076_STATIC_KELVIN_STATUS, id="H6076 static Kelvin status"),
    pytest.param(H6076StatusReply, H6076_STATIC_NO_KELVIN_STATUS, id="H6076 owner zero Kelvin status"),
    *(
        (pytest.param(H6179ScheduleWrite, H6179_SCHEDULE, id="H6179 schedule evidence"),)
        if H6179ScheduleWrite is not None
        else ()
    ),
    pytest.param(DiyType03, TYPE03_PAINTED, id="Type03 painted"),
    pytest.param(DiyType04, TYPE04_FLAT, id="Type04 flat"),
    pytest.param(DiyType04, TYPE04_COMBO, id="Type04 combo"),
    pytest.param(H6199EffectUpload, H6199_DIY, id="H6199 DIY effect"),
    pytest.param(WorkshopBody, WORKSHOP, id="Workshop"),
    pytest.param(SceneType1Body, SCENE_TYPE1, id="scene type 1"),
    pytest.param(SceneBody, SCENE_TYPE2, id="scene type 2"),
    pytest.param(MusicBody, MUSIC_BODY, id="music body"),
    pytest.param(MusicStream, MUSIC_STREAM, id="music stream"),
    pytest.param(H6199WifiBody, WIFI_BODY, id="Wi-Fi body"),
    pytest.param(H6199WifiProvision, WIFI_PROVISION, id="Wi-Fi provision"),
    pytest.param(H6199WifiResult, WIFI_RESULT_SUCCESS, id="Wi-Fi result"),
)


@pytest.mark.parametrize(("root_type", "data"), REPRESENTATIVE_ROOTS)
def test_representative_roots_round_trip_and_consume_input(root_type: type[Any], data: bytes) -> None:
    parsed = _parse(root_type, data)
    parsed._fetch_instances()
    parsed._check()

    output = KaitaiStream(io.BytesIO(bytes(len(data))))
    parsed._write(output)

    assert output.to_byte_array() == data


@pytest.mark.parametrize("modern,prefix", [(False, "aa520100aabb"), (True, "aa600a0100aabb")])
def test_h605c_dreamview_revision_wrappers_retain_unknown_reply_fields(modern, prefix):
    payload = bytes.fromhex(prefix).ljust(19, b"\0")
    packet = payload + bytes((xor_checksum(payload),))
    root = _generated("h605c_dreamview", "H605cDreamview")
    parsed = root(modern, False, KaitaiStream(io.BytesIO(packet)))
    parsed._read()
    selected = parsed.current if modern else parsed.legacy
    assert selected.body.unknown.startswith(bytes.fromhex("aabb"))
    parsed._fetch_instances()
    parsed._check()
    output = KaitaiStream(io.BytesIO(bytes(20)))
    parsed._write(output)
    assert output.to_byte_array() == packet


@pytest.mark.parametrize("query,prefix", [(True, "aaa3"), (False, "aaa301aabb")])
def test_h605c_gradual_query_and_nonzero_reply_suffix_round_trip(query, prefix):
    payload = bytes.fromhex(prefix).ljust(19, b"\0")
    packet = payload + bytes((xor_checksum(payload),))
    root = _generated("h605c_gradual", "H605cGradual")
    parsed = root(query, KaitaiStream(io.BytesIO(packet)))
    parsed._read()
    if not query:
        assert parsed.flag == 1 and parsed.unknown_tail.startswith(bytes.fromhex("aabb"))
    parsed._check()
    output = KaitaiStream(io.BytesIO(bytes(20)))
    parsed._write(output)
    assert output.to_byte_array() == packet


@pytest.mark.parametrize(
    ("frame", "opcode"),
    [
        (H6199_POWER_ACK, "power"),
        (H6199_MODE_ACK, "mode"),
        (H6199_DISPLAY_ACK, "display_setting"),
        (H6199_RELATIVE_BRIGHTNESS_ACK, "relative_brightness"),
    ],
)
def test_h6199_generic_command_acknowledgements_are_distinct_from_writes(frame: bytes, opcode: str) -> None:
    parsed = _parse(H6199CommandAck, frame)

    assert parsed.opcode.name == opcode
    assert parsed.status == 0
    assert generated_protocol_adapter.parse_command_ack_result(frame, "H6199").parsed is not None
    if opcode in {"display_setting", "relative_brightness"}:
        assert generated_protocol_adapter.parse_command_result(frame, "H6199").parsed is None


@pytest.mark.parametrize("status,tail", [(0, bytes(16)), (1, bytes(16)), (0xFF, bytes(range(16)))])
def test_h6199_diy_upload_notification_is_not_state(hass, status: int, tail: bytes) -> None:
    # Only the all-zero response is live evidence; other values probe reconstructed semantics
    # and unknown-byte preservation without assigning meanings to the tail.
    frame = bytearray(H6199_DIY_UPLOAD_ACK)
    frame[2] = status
    frame[3:19] = tail
    frame[-1] = xor_checksum(frame[:-1])
    parsed = _parse(H6199CommandAck, bytes(frame))
    assert parsed.upload.opcode == 4 and parsed.upload.status == status
    assert parsed.upload.is_success is (status == 0)
    assert parsed.upload.unknown_tail == tail
    result = generated_protocol_adapter.parse_command_ack_result(bytes(frame), "H6199")
    assert generated_protocol_adapter.upload_ack_success(result.parsed, 4, protocol=0xA3) is (status == 0)
    assert generated_protocol_adapter.upload_ack_success(result.parsed, 2, protocol=0xA3) is None
    assert generated_protocol_adapter.upload_ack_success(result.parsed, 4, protocol=0x33) is None
    parsed._fetch_instances()
    parsed._check()
    output = KaitaiStream(io.BytesIO(bytes(20)))
    parsed._write(output)
    assert output.to_byte_array() == frame

    coord = GoveeBLECoordinator(hass, "11:22:33:44:55:66", "H6199", configuration_url=None)
    coord.is_on = True
    coord.color_mode = ParsedMode.VIDEO
    coord._notify_callback(None, frame)
    assert coord.packet_log[-1]["reason"] == "command_ack_parsed"
    assert coord.packet_log[-1]["parser"] == "h6199_command_ack"
    assert coord.packet_log[-1]["raw"] == frame.hex()
    assert coord.is_on and coord.color_mode is ParsedMode.VIDEO
    assert coord._field_revisions == coord._domain_revisions == {}
    assert generated_protocol_adapter.parse_status_result(bytes(frame), "H6199").parsed is None


@pytest.mark.parametrize(
    "frame,reason",
    [
        (H6199_DIY_UPLOAD_ACK[:-1], "invalid_length"),
        (H6199_DIY_UPLOAD_ACK + b"\0", "invalid_length"),
        (H6199_DIY_UPLOAD_ACK[:-1] + b"\0", "invalid_checksum"),
        (bytes.fromhex("a39900000000000000000000000000000000003a"), "schema_rejected"),
        (bytes.fromhex("a3050000000000000000000000000000000000a6"), "schema_rejected"),
    ],
)
def test_h6199_upload_ack_rejection_remains_diagnostic(hass, frame: bytes, reason: str) -> None:
    result = generated_protocol_adapter.parse_command_ack_result(frame, "H6199")
    assert result.parsed is None and result.rejection == reason
    coord = GoveeBLECoordinator(hass, "11:22:33:44:55:66", "H6199", configuration_url=None)
    coord._notify_callback(None, bytearray(frame))
    assert coord.packet_log[-1]["outcome"] == "rejected"
    assert coord.packet_log[-1]["reason"] == reason
    assert coord.packet_log[-1]["raw"] == frame.hex()
    assert coord._field_revisions == coord._domain_revisions == {}


def test_h6199_command_acknowledgement_rejects_unobserved_opcodes() -> None:
    frame = bytearray(H6199_DISPLAY_ACK)
    frame[1] = 0x99
    frame[-1] = xor_checksum(frame[:-1])

    assert generated_protocol_adapter.parse_command_ack_result(bytes(frame), "H6199").parsed is None


@pytest.mark.parametrize("grammar", [None, "unknown"])
@pytest.mark.parametrize("direction", ["command", "status"])
def test_missing_or_unknown_grammar_fails_closed_only_in_its_direction(monkeypatch, grammar, direction) -> None:
    monkeypatch.setitem(
        MODEL_PROFILES,
        "H617A",
        replace(
            MODEL_PROFILES["H617A"],
            read_domains=frozenset(),
            setup_required_read_domains=frozenset(),
            **{f"{direction}_grammar": grammar},
        ),
    )
    command = generated_protocol_adapter.parse_command_result(COMMAND_STATIC)
    status = generated_protocol_adapter.parse_status_result(STATUS_SEGMENTS)
    rejected, accepted = (command, status) if direction == "command" else (status, command)
    assert rejected.parsed is None and rejected.parser is None
    assert rejected.rejection is ProtocolParseRejection.UNSUPPORTED_MODEL
    assert accepted.parsed is not None and accepted.rejection is None

    if direction == "command":
        assert expectations_from_packet(COMMAND_STATIC, "H617A") == {}
        for build, args in (
            (generated_protocol_adapter.build_power, (True,)),
            (generated_protocol_adapter.build_brightness_query, ()),
            (generated_protocol_adapter.build_segment_query, (1,)),
            (generated_protocol_adapter.build_segment_colour, (1, 10, 20, 30)),
        ):
            with pytest.raises(
                ValueError,
                match="readback" if build is generated_protocol_adapter.build_segment_query else "grammar",
            ):
                build(*args)
    else:
        assert generated_protocol_adapter.build_power(True) == bytes.fromhex("3301010000000000000000000000000000000033")
        with pytest.raises(ValueError, match="readback"):
            generated_protocol_adapter.build_segment_query(5)


def test_h6199_pact1_wire_fields_are_meaningful() -> None:
    brightness = _parse(H6199Pact1WireWrite, H6199_PACT1_BRIGHTNESS_WRITE)
    assert (brightness.opcode.name, brightness.body.register) == ("brightness", 136)
    colour = _parse(H6199Pact1WireWrite, H6199_PACT1_RGB_WRITE)
    assert colour.opcode.name == "mode" and colour.body.sub_mode.name == "static_colour"
    detail = colour.body.detail
    assert (detail.rgb.red, detail.rgb.green, detail.rgb.blue) == (32, 96, 160)
    assert detail.kelvin == 0 and detail.segment_mask == 0x7FFF


def test_h6125_wire_and_status_fields_are_meaningful() -> None:
    brightness = _parse(H6125WireWrite, H6125_BRIGHTNESS_WRITE)
    assert (brightness.opcode.name, brightness.body.register) == ("brightness", 0xFE)
    assert _parse(H6125StatusReply, H6125_BRIGHTNESS_REPLY).body.register == 0x14

    write = _parse(H6125WireWrite, H6125_MUSIC_WRITE)
    selector = write.body.sub_body
    assert (write.body.sub.name, selector.mode_id.name, selector.sensitivity) == ("music", "rhythm", 50)
    assert (selector.settings.style, selector.settings.has_fixed_colour) == (1, 1)
    assert (selector.settings.rgb.red, selector.settings.rgb.green, selector.settings.rgb.blue) == (255, 0, 0)

    status = _parse(H6125StatusReply, H6125_MUSIC_STATUS).body
    assert status.mode.name == "music" and status.mode_body.mode_id.name == "rhythm"
    assert (status.mode_body.is_legacy, status.mode_body.style, status.mode_body.has_fixed_colour) == (True, 1, 1)
    assert status.mode_body.rgb.red == 255


def test_h6076_selector_and_companion_fields_match_the_reporter_report() -> None:
    energetic = _parse(H6076MusicWrite, H6076_ENERGETIC).selector
    assert (energetic.mode_id.name, energetic.sensitivity, energetic.settings.has_fixed_colour) == ("energetic", 99, 1)
    assert (energetic.is_legacy, energetic.has_fixed_colour) == (True, 1)
    assert (energetic.rgb.red, energetic.rgb.green, energetic.rgb.blue) == (255, 0, 0)

    rhythm = _parse(H6076MusicWrite, H6076_RHYTHM_AT_LEFT).selector
    assert (rhythm.mode_id.name, rhythm.sensitivity) == ("rhythm", 0)
    assert (rhythm.settings.dynamic, rhythm.settings.has_fixed_colour) == (1, 0)
    assert (rhythm.is_legacy, rhythm.style, rhythm.has_fixed_colour) == (True, 0, 0)

    torch = _parse(H6076MusicWrite, H6076_TORCH_SELECTOR).selector
    assert (torch.mode_id.name, torch.sensitivity) == ("torch", 99)
    assert (torch.is_legacy, torch.has_fixed_colour) == (False, 0)
    assert type(torch.settings).__name__ == "OpaqueSettings"

    seg_group2 = _parse(H6076StatusReply, H6076_SEGMENT_GROUP2_STATUS)
    assert seg_group2.domain.name == "segments"
    assert (seg_group2.body.group, seg_group2.body.num_segments, len(seg_group2.body.segments)) == (2, 3, 3)
    assert all(
        (rec.brightness, rec.colour.red, rec.colour.green, rec.colour.blue) == (100, 0xFF, 0x92, 0x27)
        for rec in seg_group2.body.segments
    )

    static_kelvin = _parse(H6076StatusReply, H6076_STATIC_KELVIN_STATUS)
    assert static_kelvin.domain.name == "colormode" and static_kelvin.body.mode.name == "static"
    assert (static_kelvin.body.mode_body.sub, static_kelvin.body.mode_body.kelvin) == (1, 2700)

    static_no_kelvin = _parse(H6076StatusReply, H6076_STATIC_NO_KELVIN_STATUS)
    assert static_no_kelvin.body.mode.name == "static"
    assert (static_no_kelvin.body.mode_body.sub, static_no_kelvin.body.mode_body.kelvin) == (1, 0)

    for frame in H6076_TORCH_BODY:
        assert len(frame) == 20 and xor_checksum(frame) == 0
    body = _parse(H6076MusicBody, b"".join(frame[2:19] for frame in H6076_TORCH_BODY))
    assert (body.mode.name, body.num_palette, body.tail) == ("torch", 7, b"")
    assert [(rgb.red, rgb.green, rgb.blue) for rgb in body.palette] == [
        (255, 0, 0),
        (255, 127, 0),
        (255, 255, 0),
        (0, 255, 0),
        (0, 0, 255),
        (0, 255, 255),
        (139, 0, 255),
    ]


def test_h7025_basic_controls_reuse_only_the_compatible_command_layout():
    profile = get_profile("H7025")
    rgb = build_color_rgb(17, 34, 51, "H7025")
    parsed = generated_protocol_adapter.parse_command(rgb, "H7025")
    assert parsed.body.sub.name == "static"
    colour = parsed.body.sub_body.static_body
    assert (colour.rgb_direct.red, colour.rgb_direct.green, colour.rgb_direct.blue) == (17, 34, 51)
    assert colour.mask.bits == 0x7FFF and colour.kelvin == 0
    assert expectations_from_packet(rgb, "H7025")["rgb_color"] == (17, 34, 51)
    assert profile.supports_segments and profile.supports_scenes and profile.supports_custom_effects
    kelvin = build_color_temp(4200, "H7025")
    kelvin_body = generated_protocol_adapter.parse_command(kelvin, "H7025").body.sub_body.static_body
    assert (kelvin_body.rgb_direct.red, kelvin_body.rgb_direct.green, kelvin_body.rgb_direct.blue) == (255, 255, 255)
    assert (
        kelvin_body.rgb_preview.red,
        kelvin_body.rgb_preview.green,
        kelvin_body.rgb_preview.blue,
    ) == generated_protocol_adapter.table_kelvin_rgb(4200)
    assert expectations_from_packet(kelvin, "H7025")["color_temp_kelvin"] == 4200
    assert generated_protocol_adapter.build_colour_mode_query("H7025") == H6179_MODE_QUERY


@pytest.mark.parametrize(
    "operation,expected",
    [
        ("rgb", "330515011122330000000000ffffff07000000dd"),
        ("kelvin", "330515010000001068ffd9abffffff0700000028"),
        ("brightness", "33051502250000000400000000000000000000"),
    ],
)
def test_permanent_light_static_controls_preserve_four_byte_masks_and_black_kelvin_rgb(operation, expected):
    profile = replace(get_profile("H705A"), physical_ic_count=108, segment_count=27)
    if operation == "rgb":
        packet = build_color_rgb(17, 34, 51, "H705A", profile=profile)
    elif operation == "kelvin":
        packet = build_color_temp(4200, "H705A", profile=profile)
    else:
        packet = generated_protocol_adapter.build_segment_brightness(1 << 26, 37, "H705A", profile=profile)
    payload = bytes.fromhex(expected)[:19]
    assert packet == payload + bytes([xor_checksum(payload)])
    expectations = expectations_from_packet(packet, "H705A", profile=profile)
    assert expectations
    assert generated_protocol_adapter.build_segment_query(7, "H705A", profile=profile) == bytes.fromhex(
        "aaa5070000000000000000000000000000000008"
    )
    with pytest.raises(ValueError):
        generated_protocol_adapter.build_segment_query(8, "H705A", profile=profile)


def test_command_and_status_fields_are_meaningful() -> None:
    command = _parse(CommandWrite, COMMAND_STATIC)
    assert command.opcode.name == "multi"
    assert command.body.sub.name == "static"
    assert command.body.sub_body.static_sub == 1
    assert command.body.sub_body.static_body.kelvin == 3600
    assert (
        command.body.sub_body.static_body.rgb_preview.red,
        command.body.sub_body.static_body.rgb_preview.green,
        command.body.sub_body.static_body.rgb_preview.blue,
    ) == (255, 203, 141)

    status = _parse(StatusReply, STATUS_SEGMENTS)
    assert status.domain.name == "segments"
    assert status.body.group == 1
    assert [
        (segment.brightness, segment.colour.red, segment.colour.green, segment.colour.blue)
        for segment in status.body.segments
    ] == [(100, 255, 136, 13)] * 3

    h617a_query = _parse(StatusQuery, H617A_SEGMENT_QUERY)
    h6199_query = _parse(H6199StatusQuery, H6199_SEGMENT_QUERY)
    assert (h617a_query.domain.name, h617a_query.body.group) == ("segments", 5)
    assert (h6199_query.domain.name, h6199_query.body.group) == ("segments", 4)

    h6179_command = _parse(H6179CommandWrite, H6179_STATIC)
    h6179_legacy = _parse(H6179CommandWrite, H6179_LEGACY_COLOUR)
    h6179_query = _parse(H6179StatusQuery, H6179_MODE_QUERY)
    h6179_status = _parse(H6179StatusReply, H6179_STATUS)
    assert (
        h6179_command.body.payload.rgb_direct.red,
        h6179_command.body.payload.rgb_direct.green,
        h6179_command.body.payload.rgb_direct.blue,
    ) == (10, 20, 30)
    assert (
        h6179_legacy.body.payload.colour.red,
        h6179_legacy.body.payload.colour.green,
        h6179_legacy.body.payload.colour.blue,
    ) == (10, 20, 30)
    assert (h6179_query.domain, h6179_query.body.selector) == (0x05, 0x01)
    assert (
        h6179_status.body.detail.colour.red,
        h6179_status.body.detail.colour.green,
        h6179_status.body.detail.colour.blue,
    ) == (0x12, 0x34, 0x56)


@pytest.mark.parametrize("group", [1, 2, 3, 4])
def test_h6199_segment_pages_preserve_opaque_tail(group: int) -> None:
    records = bytes.fromhex("00000000 64010203 32112233 27abcdef")
    frame = bytes((0xAA, 0xA5, group)) + records
    frame += bytes((xor_checksum(frame),))
    parsed = _parse(H6199StatusReply, frame)
    expected_count = 3 if group == 4 else 4
    assert parsed.body.num_segments == len(parsed.body.segments) == expected_count
    assert parsed.body.segments[0].brightness == 0
    assert parsed.body.unused == (list(records[-4:]) if group == 4 else [])
    parsed._fetch_instances()
    parsed._check()
    output = KaitaiStream(io.BytesIO(bytes(20)))
    parsed._write(output)
    assert output.to_byte_array() == frame


@pytest.mark.skipif(not _GENERATED_DIR, reason="Synthetic layouts are all-schema fixtures, not runtime roots")
@pytest.mark.parametrize(
    ("schema", "class_name", "read_domains"),
    [
        ("h66a0_status_reply", "H66a0StatusReply", frozenset({ReadDomain.SEGMENTS})),
        (
            "synthetic_mixed_status_reply",
            "SyntheticMixedStatusReply",
            frozenset({ReadDomain.POWER, ReadDomain.SEGMENTS}),
        ),
    ],
)
async def test_four_slot_profile_observes_every_declared_domain(
    hass, monkeypatch, virtual_clock, schema, class_name, read_domains
):
    root = _generated(schema, class_name)
    first = bytes.fromhex("aaa50164e5444464ffae5464ffae5464cf2e2e24")
    final = bytes.fromhex("aaa50464dc3b3b64e54444000000000000000032")
    # Pages 2/3 are synthetic, including a meaningful black/off segment.
    second = bytes.fromhex("aaa502 00000000 01010203 02040506 03070809")
    second += bytes((xor_checksum(second),))
    third = bytes.fromhex("aaa503 040a0b0c 050d0e0f 06101112 07131415")
    third += bytes((xor_checksum(third),))
    for frame, count in ((first, 4), (second, 4), (third, 4), (final, 2)):
        parsed = _parse(root, frame)
        assert parsed.body.num_segments == len(parsed.body.segments) == count
        assert len(parsed.body.segments) * 4 + len(parsed.body.unused) == 16
        parsed._fetch_instances()
        parsed._check()
        output = KaitaiStream(io.BytesIO(bytes(20)))
        parsed._write(output)
        assert output.to_byte_array() == frame

    # Unused slots are opaque, not a zero constraint or extra semantic records.
    nonzero_final = final[:11] + bytes.fromhex("deadbeef 12345678")
    nonzero_final += bytes((xor_checksum(nonzero_final),))
    parsed = _parse(root, nonzero_final)
    assert parsed.body.unused == list(bytes.fromhex("deadbeef12345678"))
    parsed._fetch_instances()
    parsed._check()
    output = KaitaiStream(io.BytesIO(bytes(20)))
    parsed._write(output)
    assert output.to_byte_array() == nonzero_final

    # A synthetic exact model reuses outbound H617A bytes and independently selects
    # the speculative layout. Neither the real H66A0 nor H617A changes support.
    model = "H7000"
    status_grammar = "test-four-slot-pages"
    profile = ModelProfile(
        "Synthetic 14-segment device",
        command_grammar="H617A",
        status_grammar=status_grammar,
        read_domains=read_domains,
        segment_count=14,
        segment_group_size=4,
        supports_segment_writes=True,
        whole_device_mask_override=0x3FFF,
    )
    monkeypatch.setitem(MODEL_PROFILES, model, profile)
    monkeypatch.setitem(protocol_core._STATUS_ROOTS, status_grammar, (schema, root))
    coordinator = GoveeBLECoordinator(
        hass, "AA:BB:CC:DD:EE:FF", model, configuration_url="homeassistant://ha-govee-led-ble/editor/test"
    )
    assert coordinator.profile is profile
    command = generated_protocol_adapter.build_power(True, model)
    assert command == bytes.fromhex("3301010000000000000000000000000000000033")
    parsed_command = generated_protocol_adapter.parse_command_result(command, model)
    assert parsed_command.parser == "command_write" and parsed_command.parsed is not None
    assert parsed_command.parsed.body.is_on == 1
    assert generated_protocol_adapter.parse_status_result(first, model).parser == schema
    assert generated_protocol_adapter.parse_status_result(STATUS_SEGMENTS, "H617A").parsed is not None
    assert (
        generated_protocol_adapter.parse_status_result(first, "H617A").rejection
        is ProtocolParseRejection.SCHEMA_REJECTED
    )
    # H66A0 is now an exact-model profile reading through its own four-record root.
    assert get_profile("H66A0") is not UNSUPPORTED_PROFILE
    assert generated_protocol_adapter.parse_status_result(first, "H66A0").parsed is not None
    assert generated_protocol_adapter.parse_command_result(command, "H66A0").parsed is not None

    for frame in (final, first, first, third):
        coordinator._notify_callback(None, bytearray(frame))
        assert coordinator.segment_state_source == "initial"
        assert coordinator._field_revisions.get("segment_colors", 0) == 0

    coordinator._notify_callback(None, bytearray(second))
    assert coordinator.segment_state_source == "observed"
    assert coordinator.segment_state_observed_at is not None
    assert coordinator._field_revisions["segment_colors"] == 1
    assert coordinator.segment_brightness == [100] * 4 + list(range(8)) + [100, 100]
    assert coordinator.segment_colors == [
        (229, 68, 68),
        (255, 174, 84),
        (255, 174, 84),
        (207, 46, 46),
        (0, 0, 0),
        (1, 2, 3),
        (4, 5, 6),
        (7, 8, 9),
        (10, 11, 12),
        (13, 14, 15),
        (16, 17, 18),
        (19, 20, 21),
        (220, 59, 59),
        (229, 68, 68),
    ]
    for frame in (nonzero_final, first, second, third):
        coordinator._notify_callback(None, bytearray(frame))
    assert coordinator._field_revisions["segment_colors"] == 2
    assert len(coordinator.segment_colors) == len(coordinator.segment_brightness) == 14
    assert coordinator.segment_colors[-2:] == [(220, 59, 59), (229, 68, 68)]

    # Exercise real command/query/notification paths, mocking only the BLE connection.
    power_reply = bytes.fromhex("aa010100000000000000000000000000000000aa")
    replies = {}
    if profile.can_read(ReadDomain.POWER):
        replies[generated_protocol_adapter.build_power_query("H617A")] = power_reply
    replies.update(
        (generated_protocol_adapter.build_segment_query(group, "H617A"), frame)
        for group, frame in enumerate((first, second, third, final), 1)
    )

    async def write(_uuid, packet, **_kwargs):
        if packet != command:
            coordinator._notify_callback(None, bytearray(replies[packet]))

    client = MagicMock(is_connected=True, write_gatt_char=AsyncMock(side_effect=write))
    coordinator._client = client
    monkeypatch.setattr(coordinator, "_ensure_connected", AsyncMock(return_value=client))
    monkeypatch.setattr(coordinator, "_reset_disconnect_timer", lambda: None)
    await coordinator.send_command(command)
    client.write_gatt_char.assert_awaited_once_with(WRITE_UUID, command, response=False)
    client.write_gatt_char.reset_mock()
    if profile.can_read(ReadDomain.POWER):
        assert generated_protocol_adapter.parse_status_result(power_reply, "H617A").parsed is not None
        assert await coordinator.refresh_state(RefreshRequest(on=True, timeout=0.05))
        assert coordinator.is_on
    assert await coordinator.async_refresh_segments(timeout=0.05)
    assert coordinator._field_revisions["segment_colors"] == 3
    assert set(coordinator._domain_revisions) == profile.read_domains
    queries = (
        [generated_protocol_adapter.build_power_query("H617A")] if profile.can_read(ReadDomain.POWER) else []
    ) + list(replies)
    assert client.write_gatt_char.await_args_list == [call(WRITE_UUID, query, response=False) for query in queries]


@pytest.mark.parametrize(
    ("model", "group", "count", "module", "name"),
    [
        ("H6022", 5, 3, "h6022_status_reply", "H6022StatusReply"),
        ("H617C", 5, 3, "h617c_status_reply", "H617cStatusReply"),
        ("H619A", 4, 1, "h619a_status_reply", "H619aStatusReply"),
    ],
)
def test_rgbic_status_root_preserves_opaque_tails_and_nonzero_segment_slots(model, group, count, module, name) -> None:
    def _frame(prefix: str) -> bytes:
        body = bytes.fromhex(prefix).ljust(19, b"\x00")
        return body + bytes((xor_checksum(body),))

    segment_frame = _frame(f"aaa5{group:02x}000000006420406032aabbccdeadbeef")
    result = generated_protocol_adapter.parse_status_result(segment_frame, model)
    assert result.rejection is None and result.parser == module
    assert result.parsed is not None
    assert result.parsed.body.group == group and len(result.parsed.body.segments) == count
    assert result.parsed.body.unused == list(segment_frame[3 + count * 4 : 19])
    root = _generated(module, name).from_bytes(segment_frame)
    root._read()
    assert protocol_core.serialize_native_body(root) == segment_frame
    assert (
        generated_protocol_adapter.parse_status_result(segment_frame, "H617A").rejection
        is ProtocolParseRejection.SCHEMA_REJECTED
    )
    for invalid_group in (0, group + 1):
        assert (
            generated_protocol_adapter.parse_status_result(_frame(f"aaa5{invalid_group:02x}"), model).rejection
            is not None
        )
    assert generated_protocol_adapter.build_colour_mode_query(model) == _frame("aa0501")
    ordinary_replies = [
        ("aa0101dead", "is_on", 1),
        ("aa044bdead", "brightness_pct", 75),
        ("aa06332e30322e303200dead", "text", "3.02.02"),
        ("aa0703332e30312e303100dead", "text", "3.01.01"),
    ]
    if model != "H6022":
        ordinary_replies.append(("aaa301dead", "flag", 1))
    for prefix, field, expected in ordinary_replies:
        parsed = generated_protocol_adapter.parse_status_result(_frame(prefix), model).parsed
        assert parsed is not None
        assert getattr(parsed.body, field) == expected
        assert parsed.body.unknown_tail.startswith(b"\xde\xad")
    static = generated_protocol_adapter.parse_status_result(_frame("aa0515010fa0dead"), model).parsed
    assert static is not None and static.body.mode_body.unknown_tail.startswith(b"\xde\xad")
    assert (static.body.mode_body.sub, static.body.mode_body.kelvin) == (1, 4000)


def test_diy_shapes_expose_painted_flat_and_combo_fields() -> None:
    painted = _parse(DiyType03, TYPE03_PAINTED)
    assert painted.effect.name == "clockwise"
    assert (painted.speed, painted.brightness, painted.num_groups) == (0, 100, 15)
    assert painted.groups[-1].segment_indices == [14]

    flat = _parse(DiyType04, TYPE04_FLAT)
    assert (flat.family, flat.body.variant, flat.body.speed, flat.body.len_palette) == (0, 0, 100, 12)
    assert [(colour.red, colour.green, colour.blue) for colour in flat.body.palette.colours] == [
        (255, 0, 0),
        (255, 125, 0),
        (255, 255, 0),
        (0, 255, 0),
    ]

    combo = _parse(DiyType04, TYPE04_COMBO)
    assert (combo.family, combo.body.seqlen) == (255, 4)
    assert [(pair.family, pair.variant) for pair in combo.body.pairs] == [(0, 0), (1, 0)]


def test_effect_workshop_and_scene_fields_preserve_structure() -> None:
    effect = _parse(H6199EffectUpload, H6199_DIY)
    assert (effect.chunk_count, effect.kind.name) == (2, "diy")
    assert (effect.content.family, effect.content.variant, effect.content.speed) == (0, 0, 92)
    assert (effect.content.palette_len, len(effect.content.palette), len(effect.content.padding)) == (21, 7, 6)

    workshop = _parse(WorkshopBody, WORKSHOP)
    layer = workshop.layers[0]
    assert (workshop.header.linecount, workshop.num_layers, layer.len_body) == (3, 1, 32)
    assert layer.body.select_type.name == "select_ic_continuously"
    assert [(colour.red, colour.green, colour.blue) for colour in layer.body.palette] == [
        (255, 0, 0),
        (0, 0, 255),
        (0, 255, 0),
    ]

    type1 = _parse(SceneType1Body, SCENE_TYPE1)
    assert (type1.scene_type, type1.layout, type1.colour_stride, type1.brightness_flag) == (1, 0, 3, True)
    assert (type1.num_steps, type1.num_palette, len(type1.padding)) == (6, 4, 3)

    type2 = _parse(SceneBody, SCENE_TYPE2)
    assert (type2.scene_type.name, type2.num_records) == ("scene_v2", 3)
    assert [record.len_body for record in type2.records] == [38, 35, 26]
    assert [record.body.num_palette for record in type2.records] == [5, 4, 1]


def test_music_and_wifi_result_fields_preserve_semantics() -> None:
    body = _parse(MusicBody, MUSIC_BODY)
    assert (body.command, body.mode.name, body.num_palette) == (b"A", "bloom", 7)
    assert (body.tail.no_rhythm_speed, body.tail.rhythm_speed, body.tail_len, len(body.padding)) == (10, 20, 2, 6)

    stream = _parse(MusicStream, MUSIC_STREAM)
    assert (stream.colour.red, stream.colour.green, stream.colour.blue) == (86, 0, 0)
    assert stream.checksum == stream.checksum_expected == 128

    wifi_body = _parse(H6199WifiBody, WIFI_BODY)
    assert (wifi_body.ssid, wifi_body.password) == ("FAKENET", "12345678")
    assert (wifi_body.tz_hour, wifi_body.api) == (10, "https://device.govee.com")

    provision = _parse(H6199WifiProvision, WIFI_PROVISION)
    assert (provision.index, provision.is_header, provision.is_terminator) == (1, False, False)

    success = _parse(H6199WifiResult, WIFI_RESULT_SUCCESS)
    failure = _parse(H6199WifiResult, WIFI_RESULT_FAILURE)
    assert success.status.name == "associated"
    assert failure.status.name == "not_connected"


@pytest.mark.parametrize(
    "data",
    [
        pytest.param(COMMAND_STATIC, id="command XOR"),
        pytest.param(STATUS_SEGMENTS, id="status XOR"),
        pytest.param(WIFI_RESULT_SUCCESS, id="Wi-Fi result XOR"),
    ],
)
def test_xor_checksum_families(data: bytes) -> None:
    checksum = 0
    for value in data[:-1]:
        checksum ^= value
    assert checksum == data[-1]


def test_sum8_checksum_family() -> None:
    assert sum(MUSIC_STREAM[:-1]) & 0xFF == MUSIC_STREAM[-1]


REJECTED_ROOTS = (
    pytest.param(
        DiyType04,
        "010204010064048b00ff000000000000000000000000000000000000000000000000",
        id="odd Type04 palette length",
    ),
    pytest.param(
        DiyType04,
        "010204ff003315ff0000ff7f00ffff0000ff000000ff00ffff8b00ff030000000000",
        id="odd Type04 combo sequence length",
    ),
    pytest.param(
        H6199EffectUpload,
        "01020404073213ff0000ff7d00ffff0000ff000000ff00ffff000000000000000000",
        id="odd H6199 DIY palette length",
    ),
    pytest.param(
        StatusReply,
        "aaa506731f646408646464fe6464640000000093",
        id="invalid H617A segment group",
    ),
    pytest.param(
        H6199WifiProvision,
        "a1120004000000000000000000000000000000b7",
        id="invalid Wi-Fi provision sub-opcode",
    ),
    pytest.param(
        H6199WifiResult,
        "ee120000000000000000000000000000000000fc",
        id="invalid Wi-Fi result sub-opcode",
    ),
    pytest.param(
        H6199StatusReply,
        "aaa505000000000000000000000000000000000a",
        id="invalid H6199 segment group",
    ),
)


@pytest.mark.parametrize(("root_type", "raw_hex"), REJECTED_ROOTS)
def test_critical_invalid_shapes_are_rejected(root_type: type[Any], raw_hex: str) -> None:
    with pytest.raises(KaitaiStructError):
        _parse(root_type, bytes.fromhex(raw_hex))


# H6046 examples below are source-reconstructed plaintext, not hardware-verified.
def test_h6046_direct_bytes_static_masks_and_selector_endianness() -> None:
    root = _generated("h6046_command_write", "H6046CommandWrite")
    all_red = _parse(root, bytes.fromhex("33051501ff00000000000000ff03000000000021")).body.detail
    right_white = _parse(root, bytes.fromhex("330515010102030e10ffcb8de003000000000066")).body.detail
    boundary_brightness = _parse(root, bytes.fromhex("3305150264200000000000000000000000000065")).body.detail
    assert (all_red.red, all_red.kelvin, all_red.segment_mask) == (255, 0, 0x03FF)
    assert (right_white.kelvin, right_white.segment_mask) == (3600, 0x03E0)
    assert (right_white.preview.red, right_white.preview.green, right_white.preview.blue) == (255, 203, 141)
    assert (boundary_brightness.brightness_percent, boundary_brightness.brightness_segment_mask) == (100, 0x20)
    scene = _parse(root, bytes.fromhex("330504b084000000000000000000000000000006")).body.detail
    diy = _parse(root, bytes.fromhex("33050a341200000000000000000000000000001a")).body.detail
    assert scene.scene_id == 33968
    assert diy.code == 0x1234


def test_h6046_direct_bytes_percent_brightness_and_complete_vector() -> None:
    root = _generated("h6046_command_write", "H6046CommandWrite")
    power = _parse(root, bytes.fromhex("3301010000000000000000000000000000000033"))
    brightness = _parse(root, bytes.fromhex("3304320000000000000000000000000000000005"))
    assert power.body.is_on == 1 and brightness.body.percent == 50
    payload = bytes.fromhex("3305150300010203043233346364").ljust(19, b"\x00")
    vector = _parse(root, payload + bytes((xor_checksum(payload),))).body.detail
    assert vector.operation.name == "brightness_vector"
    assert vector.brightness_values == [0, 1, 2, 3, 4, 50, 51, 52, 99, 100]


@pytest.mark.parametrize(
    ("raw_hex", "left", "right"),
    [
        ("aa0515a50e101770deadbeef0000000000000044", 3600, 6000),
        ("aa0515a500001770deadbeef000000000000005a", 0, 6000),
    ],
)
def test_h6046_direct_bytes_static_is_two_kelvin_not_h6199_gradient(raw_hex: str, left: int, right: int) -> None:
    root = _generated("h6046_status_reply", "H6046StatusReply")
    raw = bytes.fromhex(raw_hex)
    detail = _parse(root, raw).body.detail
    assert (detail.unknown_flag, detail.left_kelvin, detail.right_kelvin) == (0xA5, left, right)
    assert detail.unknown_tail == bytes.fromhex("deadbeef00000000000000")
    assert not hasattr(detail, "gradient")


@pytest.mark.parametrize(
    ("write_hex", "reply_hex", "mode", "mask", "left", "right"),
    [
        (
            "3305130332000101ff00000000000000000000eb",
            "aa051303320001ff000000ff000000000000008c",
            "rhythm",
            1,
            (255, 0, 0),
            (0, 255, 0),
        ),
        (
            "3305130532011000ff00000000000000000000fc",
            "aa0513053201ff000000ff00000000000000008a",
            "energetic",
            16,
            (255, 0, 0),
            (0, 255, 0),
        ),
    ],
)
def test_h6046_direct_bytes_music_tx_target_differs_from_two_colour_rx(
    write_hex: str, reply_hex: str, mode: str, mask: int, left: tuple[int, int, int], right: tuple[int, int, int]
) -> None:
    write = _parse(_generated("h6046_command_write", "H6046CommandWrite"), bytes.fromhex(write_hex)).body.detail
    reply = _parse(_generated("h6046_status_reply", "H6046StatusReply"), bytes.fromhex(reply_hex)).body.detail
    assert write.mode.name == reply.mode.name == mode
    assert write.sensitivity == reply.sensitivity == 50
    assert write.bar_mask == mask and write.has_fixed_colour == reply.has_fixed_colour == 1
    assert (reply.left_colour.red, reply.left_colour.green, reply.left_colour.blue) == left
    assert (reply.right_colour.red, reply.right_colour.green, reply.right_colour.blue) == right
    assert hasattr(write, "is_calm") == (mode == "rhythm")
    assert not hasattr(reply, "bar_mask")
    dynamic = _parse(
        _generated("h6046_command_write", "H6046CommandWrite"),
        bytes.fromhex("330513083200000000000000000000000000001f"),
    ).body.detail
    assert dynamic.mode.name == "impact" and dynamic.has_fixed_colour == 0
    assert not hasattr(dynamic, "bar_mask") and not hasattr(dynamic, "fixed_colour")


def test_h6046_direct_bytes_bar_flags_queries_and_swap_action() -> None:
    command = _generated("h6046_command_write", "H6046CommandWrite")
    status = _generated("h6046_status_reply", "H6046StatusReply")
    query = _generated("h6046_status_query", "H6046StatusQuery")
    left = _parse(status, bytes.fromhex("aa33010000000000000000000000000000000098")).body
    right_unknown = _parse(status, bytes.fromhex("aa33900000000000000000000000000000000009")).body
    assert left.left_enabled and not left.right_enabled
    assert not right_unknown.left_enabled and right_unknown.right_enabled
    assert right_unknown.mask == 0x90
    swap = _parse(command, bytes.fromhex("3334000000000000000000000000000000000007"))
    assert swap.opcode.name == "swap_bars" and not hasattr(swap.body, "value")
    final_group = _parse(query, bytes.fromhex("aaa503000000000000000000000000000000000c"))
    hardware = _parse(query, bytes.fromhex("aa070300000000000000000000000000000000ae"))
    assert final_group.body.group == 3 and final_group.body.zeros == [0] * 16
    assert hardware.body.selector == b"\x03"
    decode_only = _parse(status, bytes.fromhex("aa410201000000000000000000000000000000e8"))
    assert decode_only.domain.name == "power_off_memory"
    assert decode_only.body.unknown_leading == 2 and decode_only.body.value == 1
    assert "power_off_memory" not in query.QueryDomain.__members__


@pytest.mark.parametrize(
    ("raw_hex", "opcode", "mode", "success"),
    [
        ("3334110000000000000000000000000000000016", 0x34, None, False),
        ("a3415000000000000000000000000000000000b2", 0x41, 0x50, True),
        ("a3415007000000000000000000000000000000b5", 0x41, 0x50, False),
        ("a3020000000000000000000000000000000000a1", 2, None, True),
        ("a3040900000000000000000000000000000000ae", 4, None, False),
    ],
)
def test_h6046_direct_bytes_ack_result_offset(raw_hex: str, opcode: int, mode: int | None, success: bool) -> None:
    raw = bytes.fromhex(raw_hex)
    ack = _parse(_generated("h6046_command_ack", "H6046CommandAck"), raw)
    assert xor_checksum(raw) == 0
    assert ack.opcode == opcode and ack.is_success is success
    assert ack.is_upload is (raw[0] == 0xA3)
    assert (int(ack.mode) if hasattr(ack, "mode") else None) == mode


def test_h6046_direct_bytes_final_page_retains_unused_slots_and_tails() -> None:
    root = _generated("h6046_status_reply", "H6046StatusReply")
    raw = bytes.fromhex("aaa50364ff00003200ff001122334455667788d2")
    parsed = _parse(root, raw)
    assert parsed.body.num_segments == 2
    assert [record.brightness for record in parsed.body.segments] == [100, 50]
    assert bytes(parsed.body.unused) == bytes.fromhex("1122334455667788")
    parsed._check()
    output = io.BytesIO(bytes(20))
    parsed._write(KaitaiStream(output))
    assert output.getvalue() == raw


@pytest.mark.parametrize(("mode", "count"), [(0x49, 2), (0x50, 1), (0x51, 6), (0x52, 1)])
def test_h6046_reconstructed_music_companion_keeps_subeffect_after_palette(mode: int, count: int) -> None:
    root = _generated("h6046_music_body", "H6046MusicBody")
    raw = bytes((1, 3, 0x41, mode, count)) + bytes.fromhex("123456") * count + bytes.fromhex("00deadbeef")
    body = _parse(root, raw)
    assert body.palette_count == count and len(body.palette) == count
    assert body.subeffect == 0 and body.unknown_tail == bytes.fromhex("deadbeef")
    assert body.palette[0].red == 0x12


@pytest.mark.parametrize(("mode", "count"), [(0x49, 1), (0x50, 0), (0x51, 5), (0x52, 9)])
def test_h6046_music_companion_rejects_outside_evidenced_palette_bounds(mode: int, count: int) -> None:
    root = _generated("h6046_music_body", "H6046MusicBody")
    with pytest.raises(KaitaiStructError):
        _parse(root, bytes((1, 3, 0x41, mode, count)) + bytes(3 * count + 1))


def test_h6046_reconstructed_flat_and_mixed_diy_keep_opaque_tail() -> None:
    root = _generated("h6046_effect_upload", "H6046EffectUpload")
    flat = _parse(root, bytes.fromhex("0102040d003203ff0000deadbeef")).content
    mixed = _parse(root, bytes.fromhex("010204ff003203ff000008000001000b000d00deadbeef")).content
    assert flat.family.name == "aurora" and flat.speed == 50
    assert flat.palette_len == 3 and flat.palette[0].red == 255
    assert flat.unknown_tail == mixed.unknown_tail == bytes.fromhex("deadbeef")
    assert len(mixed.pairs) == 4
    assert [pair.family.name for pair in mixed.pairs] == ["fade", "jumping", "snow", "aurora"]
    with pytest.raises(KaitaiStructError):
        _parse(root, bytes.fromhex("01020403003203ff0000"))
    with pytest.raises(KaitaiStructError):
        _parse(root, bytes.fromhex("010204ff003203ff00000a") + bytes(10))


def test_h6046_reconstructed_scene_envelope_uses_shared_content() -> None:
    root = _generated("h6046_effect_upload", "H6046EffectUpload")
    type1 = _parse(root, bytes.fromhex("010201030001ff000000"))
    type2 = _parse(root, bytes.fromhex("010202011400000001000000320001ff000000000000000000deadbeef"))
    assert type1.kind.name == "builtin_parameters" and type1.content.palette[0].red == 255
    assert type2.kind.name == "scene" and type2.content.blocks[0].body.palette[0].red == 255
    assert type2.content.unknown_tail == bytes.fromhex("deadbeef")
