"""H6199 catalogue and video routes."""

import sys
from dataclasses import replace
from unittest.mock import patch

import pytest
from homeassistant.const import STATE_ON

from custom_components.ha_govee_led_ble.const import CONF_CONNECTION_MODE, CONNECTION_MODE_HOLD, DOMAIN
from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.h6199.colour import colour_or_its_reported_white
from custom_components.ha_govee_led_ble.models.h6199.palette import PALETTE
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import Read, VideoSetting
from custom_components.ha_govee_led_ble.protocol.converters import KelvinRange
from custom_components.ha_govee_led_ble.protocol.transport import QUERY_PREFIX, xor_checksum
from custom_components.ha_govee_led_ble.runtime import intents
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from tests.conftest import call, setup_loaded
from tests.fake_lamp import Domain, Speaks
from tests.frames import frame
from tests.identified import resolve_for

MODEL = MODELS["H6199"]


def _protocol_1_1(firmware: str) -> Speaks:
    wifi = (b"1.00.30", b"1.03.00")
    model = resolve_for(
        MODEL,
        protocol="1/1",
        firmware=firmware,
        hardware="1.00.05",
        wifi_firmware=wifi[0].decode(),
        wifi_hardware=wifi[1].decode(),
    )
    return Speaks(
        model,
        "ihoment_H6199_EEFF",
        firmware.encode(),
        b"1.00.05",
        "colour_segments",
        4,
        {0x8803: bytes.fromhex("ec000101")},
        kelvin_static=True,
        wifi=wifi,
    )


@pytest.mark.parametrize("lamp", [_protocol_1_1("1.06.00"), _protocol_1_1("1.06.01")], indirect=True)
async def test_protocol_1_1_takes_its_own_brightness_and_colour(hass, setup_entry, lamp) -> None:
    entity = "light.govee_h6199"
    lamp.power = True
    await setup_loaded(setup_entry, MODEL)
    assert {bytes((0xAA, 0x30)), bytes((0xAA, 0x31))} <= {data[:2] for data in lamp.written}
    assert {data[1] for data in lamp.written if data[1] in (Domain.segments, Domain.colour_segments)} == {
        Domain.colour_segments
    }

    state = await call(hass, entity, brightness=128)
    assert (lamp.brightness, state.attributes["brightness"]) == (136, 128)

    mark = len(lamp.written)
    state = await call(hass, entity, rgb_color=(255, 0, 0))
    assert [data[2] for data in lamp.written[mark:] if data[:2] == b"\x33\x05"] == [0x0B]
    assert {rgb for _level, rgb in lamp.segments} == {(255, 0, 0)}
    assert state.attributes["rgb_color"] == (255, 0, 0)
    assert "unconfirmed_state_fields" not in state.attributes


@pytest.mark.parametrize("protocol", MODEL.protocols)
def test_the_strip_direction_and_camera_position_are_read_back(protocol) -> None:
    model = resolve_for(MODEL, protocol=protocol, firmware="3.02.01", hardware="3.02.01")
    reads = {step.read for step in model.recovery_settings}
    for read, register in ((Read.STRIP_DIRECTION, 0x30), (Read.CAMERA_POSITION, 0x31)):
        assert read in reads
        assert intents.frames(model, intents.Query(read)) == [frame(0xAA, register)]
        for value in (0, 1):
            reply = decode(model, frame(0xAA, register, value))
            assert isinstance(reply, Reply) and reply.fields == {read.value: value}


@pytest.mark.parametrize("protocol", [2, 3, 4])
def test_music_defaults_to_maximum_sensitivity(protocol) -> None:
    model = resolve_for(MODEL, firmware="1.10.04", hardware="3.02.01", protocol=f"{protocol}/1")
    (selector,) = intents.frames(model, intents.MusicIntent("rhythm", power_on=False))
    assert selector[2:5] == bytes.fromhex("13 03 63")
    (quiet,) = intents.frames(model, intents.MusicIntent("rhythm", sensitivity=0, power_on=False))
    assert quiet[2:5] == bytes.fromhex("13 03 00")
    with pytest.raises(EffectError, match="sensitivity"):
        compile_content(model, {"kind": "music", "mode": "rhythm", "sensitivity": 100})


@pytest.mark.parametrize("protocol", [1, 2, 3, 4])
@pytest.mark.parametrize(
    ("firmware", "hardware", "wifi_firmware", "wifi_hardware", "eligible"),
    [
        ("1.08.11", "3.02.01", "1.00.23", "1.03.00", True),
        ("1.08.10", "3.02.01", "1.00.23", "1.03.00", False),
        ("1.08.11", "3.02.00", "1.00.23", "1.03.00", False),
        ("1.08.11", "3.02.01", "1.00.22", "1.03.00", False),
        ("1.08.11", "3.02.01", "1.00.23", "1.02.99", False),
        ("1.08.11", "3.02.01", None, None, False),
    ],
)
def test_manual_white_balance(protocol, firmware, hardware, wifi_firmware, wifi_hardware, eligible) -> None:
    model = resolve_for(
        MODEL,
        firmware=firmware,
        hardware=hardware,
        protocol=f"{protocol}/1",
        wifi_firmware=wifi_firmware,
        wifi_hardware=wifi_hardware,
    )
    assert all(step.read != Read.WHITE_BALANCE for step in model.connect_reads)
    assert any(step.read == Read.WHITE_BALANCE and step.optional for step in model.recovery_settings)
    assert intents.frames(model, intents.Query(Read.WHITE_BALANCE))[0][:3] == bytes.fromhex("aa a9 00")
    payload = bytes.fromhex("aa a9 00 06 00 00 00 01 07 0a").ljust(19, b"\0")
    reply = decode(model, payload + bytes([xor_checksum(payload)]))
    assert isinstance(reply, Reply) and reply.fields["white_balance"] == 1
    content = {"kind": "video", "mode": "movie", "white_balance_position": 1}
    if protocol == 1 or not eligible:
        assert VideoSetting.WHITE_BALANCE not in model.video_settings
        with pytest.raises(EffectError, match="manual white balance"):
            compile_content(model, content)
        with pytest.raises(ValueError, match="does not support video"):
            intents.frames(model, intents.WhiteBalance(1))
    else:
        intent = compile_content(model, content).intent
        assert isinstance(intent, intents.VideoIntent)
        assert intents.frames(model, intent.settings[0])[0][:7] == bytes.fromhex("33 a9 00 03 01 07 0a")


def test_firmware_1_06_01_catalogue_uses_scene_codes() -> None:
    model = resolve_for(MODEL, firmware="1.06.01", hardware="1.00.00", protocol="1/1")
    for name, code in (
        ("sweet", 107),
        ("dracarys", 16182),
        ("awaken c", 13894),
        ("green reign", 16183),
        ("halloween-a", 110),
    ):
        *upload, start = intents.frames(model, intents.Scene(name))
        assert upload and start[2:5] == b"\x04" + code.to_bytes(2, "little")


@pytest.mark.parametrize(
    ("protocol", "firmware", "wifi", "board", "route", "zones"),
    [
        (1, "1.07.00", "1.00.28", "1.00.01", None, False),
        (1, "1.07.01", "1.00.28", "1.00.01", "mode", False),
        (2, "1.07.01", "1.00.28", "1.00.01", None, False),
        (2, "1.09.11", "1.00.28", "1.00.99", "register", False),
        (2, "1.09.11", "1.00.28", "1.01.00", None, False),
        (3, "1.09.11", "1.00.28", "1.03.00", None, False),
        (4, "1.09.11", "1.00.29", "1.03.00", "register", False),
        (1, "1.09.11", "1.00.29", "1.03.00", "mode", False),
        (1, "1.10.02", "1.00.30", "1.03.00", "mode", True),
        (2, "1.10.02", "1.00.30", "1.03.00", None, True),
        (1, "1.10.02", "1.00.30", None, None, False),
    ],
)
def test_video_level(protocol, firmware, wifi, board, route, zones) -> None:
    model = resolve_for(
        MODEL, firmware=firmware, hardware="3.02.01", protocol=f"{protocol}/1", wifi_firmware=wifi, wifi_hardware=board
    )
    assert (VideoSetting.RELATIVE_BRIGHTNESS in model.video_settings) is zones
    assert (VideoSetting.WHOLE_RELATIVE_BRIGHTNESS in model.video_settings) is (route is not None)
    content = {"kind": "video", "mode": "movie", "whole_relative_brightness": 37}
    if route is None:
        with pytest.raises(EffectError):
            compile_content(model, content)
        return
    intent = compile_content(model, content).intent
    assert isinstance(intent, intents.VideoIntent)
    if route == "mode":
        assert not intent.settings
        sent = intents.frames(model, intent)[0]
        assert sent[8] == 37
        assert intents.setting_fields(model, intent)["video_brightness"] == 37
        payload = b"\xaa" + sent[1:19]
        reply = decode(model, payload + bytes([xor_checksum(payload)]))
        assert isinstance(reply, Reply) and reply.fields["video_brightness"] == 37
    else:
        assert Read.WHOLE_RELATIVE_BRIGHTNESS in model.reads
        assert intents.frames(model, intent.settings[0])[0][:5] == bytes.fromhex("33 a9 02 01 25")
        assert intents.frames(model, intents.Query(Read.WHOLE_RELATIVE_BRIGHTNESS))[0][:3] == bytes.fromhex("aa a9 02")
        payload = bytes.fromhex("aa a9 02 01 25").ljust(19, b"\0")
        reply = decode(model, payload + bytes([xor_checksum(payload)]))
        assert isinstance(reply, Reply) and reply.fields["whole_relative_brightness"] == 37


def _mode_reply(body: str) -> bytes:
    payload = bytes.fromhex("aa 05 00" + body).ljust(19, b"\0")
    return payload + bytes([xor_checksum(payload)])


@pytest.mark.parametrize("protocol", [1, 2, 3, 4])
@pytest.mark.parametrize(
    ("reported", "repeated"),
    [
        ("01 00 46 01 32 32", "01 01 46 01 32 32"),
        ("02 00 46 02 65 fe", "02 01 46 00 65 fe"),
        ("00 00 00 00 00 00", "00 01 01 00 00 00"),
        ("01 00 65 00 32 32", "01 01 64 00 32 32"),
        ("01 00 c8 00 32 32", "01 01 01 00 32 32"),
    ],
)
def test_changing_the_picture_repeats_the_reported_video_settings(protocol, reported, repeated) -> None:
    model = resolve_for(MODEL, firmware="1.10.04", hardware="3.02.01", protocol=f"{protocol}/1")
    reply = decode(model, _mode_reply(reported))
    assert isinstance(reply, Reply) and reply.fields["mode"] == ("video", 0)
    game = intents.complete(intents.VideoIntent("game"), reply.fields.get, model=model)
    (sent,) = intents.frames(model, game)
    assert sent[:3] == bytes.fromhex("33 05 00") and sent[3:9] == bytes.fromhex(repeated) and not any(sent[9:19])


@pytest.mark.parametrize(
    "asked",
    [
        {"whole_screen": 2},
        {"sound_effects": 2},
        {"saturation": 0},
        {"saturation": 101},
        {"softness": 0},
        {"softness": 101},
        {"brightness": 254},
    ],
)
def test_a_reported_video_value_outside_the_limits_cannot_be_asked_for(asked) -> None:
    model = resolve_for(MODEL, firmware="1.10.04", hardware="3.02.01", protocol="2/1")
    reply = decode(model, _mode_reply("02 00 46 02 65 fe"))
    assert isinstance(reply, Reply)
    with pytest.raises(ValueError, match=f"video {next(iter(asked))} must be"):
        intents.frames(model, intents.complete(intents.VideoIntent("game", **asked), reply.fields.get, model=model))


_SILENT = {"brightness": (0x04,), "mode": (0x05,), "both": (0x04, 0x05), "all but power": (0x04, 0x05, 0xA5, 0xA3)}


@pytest.mark.parametrize("lamp", ["H6199"], indirect=True)
@pytest.mark.parametrize("silent", _SILENT)
@pytest.mark.parametrize("hold", [True, False], ids=["hold", "release"])
async def test_setup_needs_only_power(hass, setup_entry, lamp, quick_reads, hold: bool, silent: str) -> None:
    lamp.drop = dict.fromkeys(_SILENT[silent], sys.maxsize)
    every_poll = replace(MODELS["H6199"].pacing, state_poll=0, segment_poll=0)
    options = {CONF_CONNECTION_MODE: CONNECTION_MODE_HOLD} if hold else {}
    with patch.dict(MODELS, {"H6199": replace(MODEL, connection=replace(MODEL.connection, pacing=every_poll))}):
        await setup_loaded(setup_entry, MODELS["H6199"], **options)
    coordinator = hass.config_entries.async_entries(DOMAIN)[0].runtime_data
    entity = "light.govee_h6199"
    balance = bytes.fromhex("aa a9 00")
    assert any(packet.startswith(balance) for packet in lamp.written)
    command_start = len(lamp.written)

    assert (await call(hass, entity, brightness=128)).state == STATE_ON
    assert lamp.brightness == 50

    clients = len(lamp.clients)
    mark = len(lamp.written)
    for _ in range(3):  # a read retried until answered would pass the miss limit and end the link
        await coordinator.async_refresh()
    assert coordinator.last_update_success
    if hold:
        assert len(lamp.clients) == clients and coordinator.device.link.connected
        assert not any(packet.startswith(balance) for packet in lamp.written[command_start:mark])
        assert any(packet.startswith(balance) for packet in lamp.written[mark:]) == (0x04 in _SILENT[silent])
        asked = [data[1] for data in lamp.written[mark:] if data[0] == QUERY_PREFIX]
        assert all(asked.count(domain) == 3 for domain in _SILENT[silent] if domain in (0x04, 0x05))


@pytest.mark.parametrize("lamp", ["H6199"], indirect=True)
@pytest.mark.parametrize("silent", [True, False], ids=["silent", "contradicting"])
async def test_only_a_reply_counts_as_a_readback_mismatch(hass, setup_entry, lamp, quick_reads, silent: bool) -> None:
    lamp.drop = {0x04: sys.maxsize} if silent else {}
    entry = await setup_entry("H6199")
    lamp.ignore_writes = True

    await call(hass, "light.govee_h6199", brightness=128)

    trace = entry.runtime_data.device.link.trace.snapshot()
    mismatched = {event.get("command") for event in trace["events"] if event.get("reason") == "readback_mismatch"}
    assert ("Brightness" in mismatched) is not silent


@pytest.mark.parametrize(("hardware", "uploads"), [("3.0.400", True), ("10.0.00", False)])
def test_scene_uploads_read_the_board_from_the_shape_of_its_hardware(hardware, uploads) -> None:
    model = resolve_for(MODEL, firmware="1.07.02", hardware=hardware, protocol="2/1")
    assert model.scenes is not None
    assert model.scenes.uploads is uploads
    assert (VideoSetting.SOUND_EFFECTS in model.video_settings) is uploads


def test_palette_music_is_sent_at_one_speed() -> None:
    music = next(family for family in PALETTE.families if family.key == "music")
    assert music.fixed_speed == 50


def test_protocol_1_1_accepts_the_temperature_it_was_sent_beside_a_picked_colour() -> None:
    whites = KelvinRange(2000, 9000)
    assert colour_or_its_reported_white((255, 0, 0), 2000, whites)
    assert not colour_or_its_reported_white((255, 0, 0), 9000, whites)
    assert not colour_or_its_reported_white(4000, 2000, whites)
