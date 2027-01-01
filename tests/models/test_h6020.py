"""Packed connection state, standalone page reads and protocol-specific touch keys."""

from dataclasses import replace

import pytest
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.helpers import entity_registry as er

from custom_components.ha_govee_led_ble.models.catalogue import scenes
from custom_components.ha_govee_led_ble.models.h6020.scenes import scene_sound
from custom_components.ha_govee_led_ble.models.h6020.status import OWN_PROTOCOL, SWITCHES
from custom_components.ha_govee_led_ble.models.put_back import BRIGHTNESS_NUMBER
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import Control, Read, Register, SelectSpec
from custom_components.ha_govee_led_ble.protocol.transport import BulkAssembly, word_indexed_uploads, xor_checksum
from custom_components.ha_govee_led_ble.runtime import intents
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents.effects import scene_upload
from custom_components.ha_govee_led_ble.runtime.state import DeviceState
from custom_components.ha_govee_led_ble.runtime.status import FieldKey, Reply, decode
from tests.conftest import call
from tests.fake_lamp import ADDRESS, MUSIC_GROUP_READS, bulk_frames, heard
from tests.frames import frame
from tests.identified import resolve_for

MODEL = MODELS["H6020"]
_GROUP = "ac 03 07 42 36 7a 71 79 a5 41"
_SPEAKER_AND_ENERGY = {
    "bluetooth_speaker",
    "speaker_pairing",
    "pairing_sound",
    "pairing_effect",
    "silent_power_up",
    "energy_saving",
}
_SPEAKER_CONTROLS = {"white_noise", "white_noise_enabled", "speaker_volume"}
_SPEAKER_OFF: dict[FieldKey, object] = {str(control): 0 for control in _SPEAKER_AND_ENERGY}
_BATTERY_ZERO: dict[FieldKey, object] = {"battery": "level_5", "plain_standby": 0, "temperature": "normal"}


_SHIELDED = {"firmware": "1.00.39", "hardware": "3.06.02", "wifi_firmware": "1.02.21", "wifi_hardware": "1.05.04"}


def _frame(text: str) -> bytes:
    payload = bytes.fromhex(text).ljust(19, b"\0")
    return payload + bytes([xor_checksum(payload)])


@pytest.mark.parametrize("lamp", ["H6020"], indirect=True)
@pytest.mark.parametrize("code", [1, 2, 3])
async def test_light_and_base_switch_independently(hass, lamp, code: int) -> None:
    device = heard(Device(hass, ADDRESS, MODEL))
    device.advertisement({0x8803: bytes((0xEC, 0, 1, code))}, lamp.speaks.name)
    lamp.power = False
    try:
        await device.refresh()
        lamp.written.clear()
        for key, on, command, expected in (
            ("base", True, "33 30 01 01", (False, True)),
            ("top", True, "33 30 00 01", (True, True)),
            ("base", False, "33 30 01 00", (True, False)),
            ("top", False, "33 30 00 00", (False, False)),
        ):
            assert await device.submit(intents.PartPower(key, on))
            assert lamp.written == [_frame(command)]
            lamp.written.clear()
            assert tuple(device.state.value(("part", index)) for index in range(2)) == expected
            assert device.state.value("power") is any(expected)
        reply = decode(device.identity.current, _frame("ee 30 01 00 01"))
        assert isinstance(reply, Reply)
        assert reply.fields == {"power": True, ("part", 0): False, ("part", 1): True}
    finally:
        await device.link.release()


@pytest.mark.parametrize("lamp", ["H6020"], indirect=True)
@pytest.mark.parametrize("code", [1, 2, 3])
async def test_combined_connection_then_standalone_poll_and_section_confirmation(hass, lamp, code: int) -> None:
    lamp.power, lamp.brightness = True, 37
    lamp.segments[5] = (54, (1, 2, 3))
    pacing = replace(MODEL.pacing, state_poll=0, segment_poll=0)
    device = heard(Device(hass, ADDRESS, replace(MODEL, connection=replace(MODEL.connection, pacing=pacing))))
    device.advertisement({0x8803: bytes((0xEC, 0, 1, code))}, lamp.speaks.name)
    await device.refresh()
    assert [frame for frame in lamp.written if frame[0] in (0xAA, 0xAC)] == [
        _frame(_GROUP),
        _frame("aa a3"),
        _frame("ac 06 01"),
        *MUSIC_GROUP_READS,
    ]
    assert device.identity.firmware == lamp.speaks.firmware.decode()
    assert device.identity.hardware == lamp.speaks.hardware.decode()
    assert device.state.value("power") is True
    assert device.state.value("brightness") == 37
    assert device.state.value(("colour", 6)) == (1, 2, 3)
    assert device.state.value("touch_key") == (0 if code == 3 else None)
    lamp.written.clear()
    await device.refresh()
    assert lamp.written == [_frame(query) for query in ("aa 01", "aa 04", "aa 05 01", "aa a5 01", "aa a5 02")]
    lamp.written.clear()
    assert await device.submit(intents.SegmentBrightness((6,), 60))
    await device.link.release()
    assert [frame for frame in lamp.written if frame[0] in (0xAA, 0xAC)] == [_frame("aa a5 02"), _frame("aa 01")]


@pytest.mark.parametrize(("records", "power"), [("01 01 00 42 03 20 00 00", True), ("42 03 80 00 00 01 01 01", False)])
def test_packed_light_or_base_overrides_master_without_inventing_touch(records: str, power: bool) -> None:
    model = resolve_for(MODEL, protocol="1/3")
    payload = bytes.fromhex(
        "07 11 10 00 01 02 03 04 05 06 07 01 00 0c 03 05 01 00 00"
        " 07 0d 11 01 02 03 04 05 06 01 02 03 04 05 06"
        " 04 01 25 05 03 04 03 01 " + records
    )
    assembly = BulkAssembly()
    for packet in bulk_frames(payload):
        reply = decode(model, packet, assembly)
    assert isinstance(reply, Reply)
    assert reply.identity == {
        "firmware": "1.00.12",
        "hardware": "3.05.01",
        "wifi_firmware": "1.02.03",
        "wifi_hardware": "4.05.06",
    }
    expected: dict[FieldKey, object] = {
        "power": power,
        ("part", 0): False,
        ("part", 1): power,
        "brightness": 37,
        BRIGHTNESS_NUMBER: 37,
        "mode": ("scene", 259),
        **_SPEAKER_OFF,
        **_BATTERY_ZERO,
    }
    assert reply.fields == expected


@pytest.mark.parametrize("identity", ["1/1", "1/2"])
def test_no_touch_key_without_protocol_three(identity: str) -> None:
    model = resolve_for(MODEL, protocol=identity)
    reported = {Control.GRADUAL, "battery", "temperature", "speaker_name"}
    assert model.controls == reported | _SPEAKER_AND_ENERGY | _SPEAKER_CONTROLS
    reply = decode(model, _frame("ac 00 0100 06 0300 4204 40000080"))
    assert isinstance(reply, Reply)
    assert "touch_key" not in reply.fields
    assert reply.fields["power"] is True
    with pytest.raises(ValueError, match="no touch key"):
        intents.frames(model, intents.SetRegister("touch_key", 1))


@pytest.mark.parametrize(("value", "flags"), [(0, "7f"), (1, "80")])
def test_touch_key_confirmation(value: int, flags: str) -> None:
    model = resolve_for(MODEL, protocol="1/3")
    assert "device_settings" in model.setting_reads
    assert intents.frames(model, intents.Query(Read.COLOUR_MODE)) == [_frame("aa 05 01")]
    write = intents.SetRegister("touch_key", value)
    assert intents.frames(model, write) == [_frame(f"33 30 0a {value:02x}")]
    assert intents.evidence(model, write) == "device_settings"
    assert intents.frames(model, intents.Query("device_settings")) == [_frame(_GROUP)]
    reply = decode(model, _frame(f"ac 00 0100 06 0300 4204 ffff00 {flags}"))
    assert isinstance(reply, Reply)
    speaker = dict.fromkeys(_SPEAKER_OFF, 1)
    expected_on: dict[FieldKey, object] = {
        "power": True,
        ("part", 0): True,
        ("part", 1): True,
        "touch_key": value,
        **speaker,
        **_BATTERY_ZERO,
    }
    assert reply.fields == expected_on
    assert decode(model, _frame("ac 00 0100 04 0300 4202 ffff")) is None


@pytest.mark.parametrize("lamp", ["H6020"], indirect=True)
async def test_base_alone_wakes_the_lamp_without_switching_on_the_top(hass, setup_entry, lamp) -> None:
    lamp.power = False
    await setup_entry(MODEL.sku)
    lamp.written.clear()
    assert (await call(hass, "light.govee_h6020_base")).state == STATE_ON
    assert hass.states.get("light.govee_h6020_light_body").state == STATE_OFF
    assert hass.states.get("light.govee_h6020").state == STATE_ON
    assert [packet for packet in lamp.written if packet[0] == 0x33] == [_frame("33 30 01 01")]


@pytest.mark.parametrize("lamp", ["H6020"], indirect=True)
async def test_touch_key_reads_device_flags_after_switching(hass, setup_entry, lamp) -> None:
    lamp.bulk_settings[0x42] = bytes.fromhex("ffffff40")
    lamp.bulk_omissions[7] = 1  # A settings reply alone cannot finish setup.
    entry = await setup_entry(MODEL.sku)
    switch = "switch.govee_h6020_touch_button"
    query = _frame(_GROUP)
    assert lamp.written[:2] == [query, query]
    assert hass.states.get(switch).state == STATE_OFF
    lamp.written.clear()
    lamp.bulk_omissions[0x42] = 1
    assert (await call(hass, switch, domain="switch")).state == STATE_ON
    assert lamp.written == [_frame("33 30 0a 01"), query, query]
    field = entry.runtime_data.device.state.field("touch_key")
    assert field.confirmed
    lamp.written.clear()
    lamp.ignore_writes = True
    await call(hass, switch, "turn_off", domain="switch")
    assert lamp.written == [_frame("33 30 0a 00"), query, query]
    assert field.observed == 1 and not field.confirmed


@pytest.mark.parametrize(
    ("body", "mode"),
    [
        ("0d 01 0f a0", ("static", None)),
        ("16 41 32", ("music", None)),
        ("13 41 32", ("music", 65)),
    ],
)
def test_mode_indicator_does_not_invent_a_colour_or_music_code(body, mode) -> None:
    for protocol in ("1/1", "1/2", "1/3"):
        model = resolve_for(MODEL, firmware="1.00.25", hardware="3.01.00", protocol=protocol)
        reply = decode(model, _frame(f"aa 05 {body}"))
        assert isinstance(reply, Reply) and reply.fields == {"mode": mode}


@pytest.mark.parametrize("protocol", ["1/1", "1/2", "1/3"])
def test_static_reply_reports_gradual_and_signed_kelvin(protocol: str) -> None:
    model = resolve_for(MODEL, firmware="1.00.25", hardware="3.01.00", protocol=protocol)
    for flag, gradual in (("01", 1), ("00", 0), ("ff", 0)):
        reply = decode(model, _frame(f"aa 05 15 {flag} ff ff"))
        assert isinstance(reply, Reply)
        assert reply.fields == {"mode": ("static", -1), "gradual": gradual}


def test_unrelated_device_records_are_not_device_settings() -> None:
    model = resolve_for(MODEL, protocol="1/3")
    reply = decode(model, _frame("ac 00 0100 09 0300 3604 ffffff80 4101 01"))
    assert isinstance(reply, Reply)
    assert reply.fields == {}
    scene = decode(model, _frame("ac 00 0100 0b 0300 4204 00000080 0503 040301"))
    assert isinstance(scene, Reply)
    expected_scene: dict[FieldKey, object] = {
        "power": False,
        ("part", 0): False,
        ("part", 1): False,
        "touch_key": 1,
        "mode": ("scene", 259),
        **_SPEAKER_OFF,
        **_BATTERY_ZERO,
    }
    assert scene.fields == expected_scene


def test_combined_read_replaces_only_a_complete_section_palette() -> None:
    model = resolve_for(MODEL, protocol="1/3")
    state = DeviceState(lambda: model, section_pages_report_static_appearance_in_any_mode=False)
    first = bytes.fromhex("a5 0d 01") + bytes((20, 1, 2, 3)) * 3
    second = bytes.fromhex("a5 0d 02") + bytes((30, 4, 5, 6)) * 3
    for chunks in (first + second, second, first + second + bytes.fromhex("a5 02 03 1f")):
        assembly = BulkAssembly()
        for packet in bulk_frames(bytes.fromhex("42 04 00 00 00 80 05 04 15 01 0f a0") + chunks):
            reply = decode(model, packet, assembly)
        assert isinstance(reply, Reply)
        assert reply.fields["touch_key"] == 1
        assert reply.fields["mode"] == ("static", 4000)
        assert (("colour", 1) in reply.fields) == (chunks == first + second)
        state.observe(reply.fields, source=reply.key[0])
        assert state.value(("colour", 1)) == (1, 2, 3)
        assert state.value(("colour", 6)) == (4, 5, 6)
    state.observe({("level", 1): 56, ("colour", 1): (7, 8, 9)}, source=Read.SEGMENTS)
    assert state.value(("level", 1)) == 56
    assert state.value(("colour", 1)) == (1, 2, 3)
    state.observe({"mode": ("static", 3000)}, source=Read.COLOUR_MODE)
    state.observe({("colour", 1): (7, 8, 9)}, source=Read.SEGMENTS)
    assert state.value(("colour", 1)) == 3000


@pytest.mark.parametrize(
    ("register", "number", "flags"),
    [
        ("speaker_pairing", 2, "00400000"),
        ("pairing_sound", 3, "00100000"),
        ("pairing_effect", 4, "00200000"),
        ("silent_power_up", 5, "00080000"),
        ("bluetooth_speaker", 6, "00800000"),
        ("energy_saving", 7, "00040000"),
        ("indicator_light", 8, "00020000"),
        ("shield_mode", 9, "00010000"),
        ("touch_wake", 11, "00000040"),
    ],
)
def test_speaker_and_energy_switches(register: Register, number: int, flags: str) -> None:
    model = resolve_for(MODEL, protocol="1/1", **_SHIELDED)
    assert intents.frames(model, intents.SetRegister(register, 0)) == [_frame(f"33 30 {number:02x} 00")]
    assert intents.evidence(model, intents.SetRegister(register, 0)) == "device_settings"
    reply = decode(model, _frame(f"ac 00 0100 06 0300 4204 {flags}"))
    assert isinstance(reply, Reply)
    switches = {name: value for name, value in reply.fields.items() if name in SWITCHES}
    others = model.registers - _SPEAKER_CONTROLS - {Register.GRADUAL}
    assert switches == {str(item): int(item == register) for item in others}


def test_switching_the_speaker_on_also_starts_pairing() -> None:
    model = resolve_for(MODEL, protocol="1/1")
    assert intents.frames(model, intents.SetRegister("bluetooth_speaker", 1)) == [
        _frame("33 30 06 01"),
        _frame("33 30 02 01"),
    ]


@pytest.mark.parametrize(
    ("firmware", "offered"),
    [
        (None, set()),
        ("1.00.24", set()),
        ("1.00.25", {"indicator_light"}),
        ("1.00.38", {"indicator_light"}),
        ("1.00.39", {"indicator_light", "touch_wake"}),
    ],
)
def test_later_switches_need_their_firmware(firmware: str | None, offered: set[Control]) -> None:
    controls = resolve_for(MODEL, firmware=firmware, protocol="1/1").controls
    assert controls & {"indicator_light", "touch_wake"} == offered


@pytest.mark.parametrize(
    ("version", "earlier"),
    [("firmware", "1.00.35"), ("hardware", "3.06.01"), ("wifi_firmware", "1.02.20"), ("wifi_hardware", "1.05.03")],
)
def test_shield_mode_needs_every_version(version: str, earlier: str) -> None:
    assert "shield_mode" in resolve_for(MODEL, protocol="1/1", **_SHIELDED).controls
    assert "shield_mode" not in resolve_for(MODEL, protocol="1/1", **{**_SHIELDED, version: earlier}).controls


def test_speaker_report_updates_both_switches() -> None:
    model = resolve_for(MODEL, protocol="1/1")
    reply = decode(model, _frame("ee 30 02 01 01 00"))
    assert isinstance(reply, Reply)
    assert reply.fields == {"bluetooth_speaker": 1, "speaker_pairing": 0, "phone_connected": 1}


@pytest.mark.parametrize(
    ("status", "charge", "heat"),
    [
        ("80", "charging", "normal"),
        ("81", "charging", "normal"),
        ("88", "charged", "normal"),
        ("0d", "standby", "normal"),
        ("08", "charged", "normal"),
        ("10", "level_1", "normal"),
        ("32", "level_3", "too_hot"),
        ("40", "level_4", "normal"),
        ("50", "level_5", "normal"),
    ],
)
def test_battery_report_and_combined_reply_show_the_app_state(status: str, charge: str, heat: str) -> None:
    model = resolve_for(MODEL, protocol="1/1")
    expected = {"battery": charge, "temperature": heat}
    report = decode(model, _frame(f"ee 30 03 {status}"))
    assert isinstance(report, Reply)
    assert {key: report.fields[key] for key in expected} == expected
    combined = decode(model, _frame(f"ac 00 0100 05 0300 4203 0000 {status}"))
    assert isinstance(combined, Reply)
    assert {key: combined.fields[key] for key in expected} == expected


@pytest.mark.parametrize("lamp", ["H6020"], indirect=True)
async def test_standby_report_uses_the_held_energy_saving_state(hass, setup_entry, lamp) -> None:
    lamp.bulk_settings[0x42] = bytes.fromhex("00040d00")
    await setup_entry(MODEL.sku)
    battery = "sensor.govee_h6020_battery"
    assert hass.states.get(battery).state == "standby"
    lamp.clients[-1].notify(_frame("ee 30 03 09"))
    await hass.async_block_till_done()
    assert hass.states.get(battery).state == "energy_saving_standby"
    await call(hass, "switch.govee_h6020_battery_saver", "turn_off", domain="switch")
    assert hass.states.get(battery).state == "standby"


def test_standby_without_the_plain_bit_is_plain_until_energy_saving_is_read() -> None:
    spec = OWN_PROTOCOL.sensors["battery"]
    assert spec.state is not None
    assert spec.state("standby", 0, None) == "standby"


@pytest.mark.parametrize("lamp", ["H6020"], indirect=True)
async def test_only_speaker_and_battery_saver_are_shown(hass, setup_entry, lamp) -> None:
    await setup_entry(MODEL.sku)
    registry = er.async_get(hass)
    names = ("bluetooth_speaker", "battery_saver", "pairing_status", "pairing_sound", "pairing_lighting_effect")
    entries = {name: registry.async_get(f"switch.govee_h6020_{name}") for name in names}
    hidden = {name: entry.hidden for name, entry in entries.items() if entry}
    assert hidden == {name: name not in ("bluetooth_speaker", "battery_saver") for name in names}
    assert (await call(hass, "switch.govee_h6020_battery_saver", domain="switch")).state == STATE_ON
    assert (await call(hass, "switch.govee_h6020_bluetooth_speaker", domain="switch")).state == STATE_ON
    assert hass.states.get("switch.govee_h6020_pairing_status").state == STATE_ON


@pytest.mark.parametrize(("firmware", "offered"), [(None, False), ("1.00.24", False), ("1.00.25", True)])
def test_disconnect_speaker_needs_its_firmware(firmware: str | None, offered: bool) -> None:
    model = resolve_for(MODEL, firmware=firmware, protocol="1/1")
    assert (model.action("disconnect_speaker") is not None) is offered


@pytest.mark.parametrize("lamp", ["H6020"], indirect=True)
async def test_disconnect_speaker_works_while_a_phone_plays(hass, setup_entry, lamp) -> None:
    lamp.bulk_settings[0x71] = bytes.fromhex("02000000")
    await setup_entry(MODEL.sku)
    button = "button.govee_h6020_disconnect_speaker"
    entry = er.async_get(hass).async_get(button)
    assert entry and not entry.hidden
    lamp.written.clear()
    await call(hass, button, "press", domain="button")
    assert _frame("33 37") in lamp.written
    lamp.clients[-1].notify(_frame("ee 30 02 01 00 00"))
    await hass.async_block_till_done()
    assert hass.states.get(button).state == STATE_UNAVAILABLE


@pytest.mark.parametrize("lamp", ["H6020"], indirect=True)
async def test_forget_phone_works_while_a_phone_plays(hass, setup_entry, lamp) -> None:
    lamp.bulk_settings[0x71] = bytes.fromhex("02000000")
    await setup_entry(MODEL.sku)
    button = "button.govee_h6020_forget_this_device"
    lamp.written.clear()
    await call(hass, button, "press", domain="button")
    assert _frame("33 34") in lamp.written


@pytest.mark.parametrize(
    ("register", "value", "command"),
    [
        ("white_noise", 691, "33 75 01 b3 02"),
        ("white_noise", 0, "33 75 00"),
        ("white_noise_enabled", 1, "33 7a 00"),
        ("white_noise_enabled", 0, "33 7a 01"),
        ("speaker_volume", 100, "33 79 64"),
    ],
)
def test_speaker_commands(register: str, value: int, command: str) -> None:
    model = resolve_for(MODEL, protocol="1/3")
    assert intents.frames(model, intents.SetRegister(register, value)) == [_frame(command)]


def test_white_noise_offers_every_sound_its_scenes_start_with() -> None:
    model = resolve_for(MODEL, protocol="1/3")
    [spec] = [each.spec for each in model.setting_operations if each.name == "white_noise"]
    assert isinstance(spec, SelectSpec)
    started = {scene_sound(scene.code) for scene in scenes("h6020").values()}
    assert {number for _, number in spec.options} == started | {0}


@pytest.mark.parametrize("lamp", ["H6020"], indirect=True)
async def test_a_sound_not_listed_shows_its_number(hass, setup_entry, lamp) -> None:
    lamp.bulk_settings[0x71] = bytes.fromhex("0102fb01")
    await setup_entry(MODEL.sku)
    entity = "select.govee_h6020_white_noise"
    state = hass.states.get(entity)
    assert state.state == "Sound 507" and state.attributes["options"][-1] == "Sound 507"
    lamp.written.clear()
    await call(hass, entity, "select_option", domain="select", option="Sound 507")
    assert not [packet for packet in lamp.written if packet[:2] == b"\x33\x75"]
    await call(hass, entity, "select_option", domain="select", option="thunderstorm")
    assert _frame("33 75 01 b3 02") in lamp.written


def test_speaker_records_report_the_white_noise_its_switch_and_the_volume() -> None:
    model = resolve_for(MODEL, protocol="1/3")
    payload = bytes.fromhex("01 01 01 71 04 01 02 fb 01 7a 01 00 79 01 28")
    assembly = BulkAssembly()
    for packet in bulk_frames(payload):
        reply = decode(model, packet, assembly)
    assert isinstance(reply, Reply)
    assert reply.fields == {
        "power": True,
        "phone_connected": 0,
        "white_noise": 507,
        "white_noise_enabled": 1,
        "speaker_volume": 40,
    }


@pytest.mark.parametrize(
    ("player", "switched_off", "choose", "volume"),
    [("00 00", 0, True, True), ("00 00", 1, True, False), ("02 00", 1, False, True)],
)
def test_speaker_writes_wait_on_what_is_playing(player: str, switched_off: int, choose: bool, volume: bool) -> None:
    fresh = {"phone_connected": int(player.startswith("02")), "white_noise_enabled": int(not switched_off)}
    settings = {each.name: each for each in resolve_for(MODEL, protocol="1/3").setting_operations}
    for name, value, allowed in (("white_noise", 1, choose), ("speaker_volume", 40, volume)):
        prepare = settings[name].prepare
        assert prepare is not None
        if allowed:
            assert prepare(value, fresh)
        else:
            with pytest.raises(ValueError, match=r"playback|playing"):
                prepare(value, fresh)
        assert prepare(value, {}) is None  # nothing is sent until the lamp says what is playing


@pytest.mark.parametrize(
    ("scene", "renumbered"),
    [("karst cave", {212: 2}), ("christmas bell", {436: 2, 588: 3, 758: 4}), ("sunrise", {})],
)
def test_a_painted_scene_numbers_its_layers_in_order(scene: str, renumbered: dict[int, int]) -> None:
    sent = intents.frames(resolve_for(MODELS["H6020"]), intents.Scene(scene))

    [(_end, envelope)] = word_indexed_uploads(sent[:-1])
    body = envelope[4:]  # after the envelope marker, frame count and upload type

    expected = bytearray(scenes("h6020")[scene].param)
    for offset, number in renumbered.items():
        expected[offset] = number
    assert body.startswith(bytes(expected)) and not any(body[len(expected) :])


@pytest.mark.parametrize(
    ("scene", "chosen", "written"),
    [
        # Flower Field's three following layers, in proportion to the default of 20.
        ("flower field", None, (20, 10, 87)),
        ("flower field", 5, (5, 3, 22)),
        ("flower field", 95, (95, 48, 157)),  # 413 is written as its low byte
        ("fireworks", None, (70,)),
        ("fireworks", 30, (30,)),
    ],
)
def test_a_scene_speed_is_written_into_the_upload(scene: str, chosen: int | None, written: tuple[int, ...]) -> None:
    _, upload = scene_upload(resolve_for(MODELS["H6020"]), scene, chosen)

    assert upload is not None
    before, after = scenes("h6020")[scene].param, upload.body
    offsets = {"flower field": (151, 266, 378), "fireworks": (3,)}[scene]
    assert tuple(after[offset] for offset in offsets) == written
    assert len(after) == len(before)


@pytest.mark.parametrize(
    ("report", "fields"),
    [
        ("01 01 02 fb01", {"white_noise": 507, "phone_connected": 0}),
        ("01 01 01 fb01", {"white_noise": 0, "phone_connected": 0}),
        ("01 02 00 0000", {"white_noise": 0, "phone_connected": 1}),
        ("02 2a", {"speaker_volume": 42}),
        ("03", {}),
    ],
)
def test_the_speaker_reports_what_it_plays_and_its_volume(report: str, fields: dict[str, int]) -> None:
    decoded = decode(resolve_for(MODELS["H6020"]), _frame(f"ee 70 {report}"))
    assert isinstance(decoded, Reply)
    assert decoded.fields == fields


def test_the_bluetooth_names_are_asked_for_and_read_over_several_frames() -> None:
    model = resolve_for(MODELS["H6020"])
    frames = intents.frames(model, intents.Query("speaker_names"))
    assert frames == [_frame("ac 06 01")]
    names = bytes((1, 8)) + b"my phone" + bytes((10,)) + b"ihoment_20"
    bulk = BulkAssembly()
    bulk.ask(True, 6)
    first = frame(0xAC, 0, 2, 0, len(names) - 12, 6, 1, names[:12])
    assert decode(model, first, bulk) is None
    reply = decode(model, frame(0xAC, 0xFF, names[12:]), bulk)
    assert isinstance(reply, Reply)
    assert reply.fields == {"speaker_names": ("ihoment_20", "my phone")}


def test_a_scene_starts_with_its_sound_and_keeps_it_on_the_button() -> None:
    model = resolve_for(MODEL)
    assert model.scenes is not None and model.device_presets is not None
    starts = {scene.code: intents.frames(model, intents.Scene(key))[-1] for key, scene in model.scenes.by_name.items()}
    assert starts[44] == frame(0x33, 5, 4, 44, 0, 1)
    assert starts[18768] == frame(0x33, 5, 4, 0x50, 0x49, 0x99, 0x02)
    assert starts[99] == frame(0x33, 5, 4, 99)
    assert sum(any(sent[5:7]) for sent in starts.values()) == 36

    christmas = next(key for key, scene in model.scenes.by_name.items() if scene.code == 18768)
    (record,), _sent = model.device_presets.add((), intents.preset_scene(model, christmas))
    assert record.description == {"type": "scene", "scene_code": 18768, "music_code": 665}


@pytest.mark.parametrize("lamp", ["H6020"], indirect=True)
async def test_an_encrypted_small_link_takes_the_short_last_frame_of_an_upload(hass, lamp) -> None:
    lamp.marker = b"\x01\x02\x00\x00"
    lamp.max_write_without_response_size = lamp.max_notification_size = 20
    device = heard(Device(hass, ADDRESS, MODEL))
    device.advertisement({0x8803: bytes((0xEC, 0, 1, 1))}, lamp.speaks.name)
    try:
        await device.refresh()
        lamp.written.clear()
        sent = intents.frames(device.identity.current, intents.Scene("sunrise"))
        assert len(sent[-2]) < 20
        assert await device.submit(intents.Scene("sunrise"))
        assert [packet for packet in lamp.written if packet[:1] == b"\xa4"] == sent[:-1]
    finally:
        await device.link.release()
