"""Touch keys use a selected write and a packed device status read."""

import pytest
from homeassistant.const import STATE_OFF, STATE_ON

from custom_components.ha_govee_led_ble.models.h6020 import MODEL
from custom_components.ha_govee_led_ble.models.vocab import Control, Read, Register, resolve
from custom_components.ha_govee_led_ble.protocol.transport import BulkAssembly, xor_checksum
from custom_components.ha_govee_led_ble.runtime import intents
from custom_components.ha_govee_led_ble.runtime.state import DeviceState
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from tests.conftest import call
from tests.fake_lamp import bulk_frames

_GROUP = "ac 03 07 42 36 7a 71 79 a5 41"


def _frame(text: str) -> bytes:
    payload = bytes.fromhex(text).ljust(19, b"\0")
    return payload + bytes([xor_checksum(payload)])


@pytest.mark.parametrize("identity", [None, (1, 1), (1, 2)])
def test_no_touch_key_without_protocol_three(identity: tuple[int, int] | None) -> None:
    model = resolve(MODEL, None, None, identity)
    assert model.controls == {Control.GRADUAL}
    assert Read.TOUCH_KEY not in model.setting_reads
    with pytest.raises(ValueError, match="no touch key"):
        intents.frames(model, intents.SetRegister(Register.TOUCH_KEY, 1))


@pytest.mark.parametrize(("value", "flags"), [(0, "7f"), (1, "80")])
def test_touch_key_confirmation(value: int, flags: str) -> None:
    model = resolve(MODEL, None, None, (1, 3))
    assert Read.TOUCH_KEY in model.setting_reads
    assert intents.frames(model, intents.Query(Read.COLOUR_MODE)) == [_frame("aa 05 01")]
    write = intents.SetRegister(Register.TOUCH_KEY, value)
    assert intents.frames(model, write) == [_frame(f"33 30 0a {value:02x}")]
    assert intents.evidence(model, write) is Read.TOUCH_KEY
    assert intents.frames(model, intents.Query(Read.TOUCH_KEY)) == [_frame(_GROUP)]
    reply = decode(model, _frame(f"ac 00 0100 06 0300 4204 ffff00 {flags}"))
    assert isinstance(reply, Reply)
    assert reply.fields == {"touch_key": value}
    assert decode(model, _frame("ac 00 0100 05 0300 4203 ffffff")) is None


@pytest.mark.parametrize("lamp", ["H6020"], indirect=True)
async def test_touch_key_reads_device_flags_after_switching(hass, setup_entry, lamp) -> None:
    lamp.bulk_settings[0x42] = bytes.fromhex("ffffff40")
    entry = await setup_entry(MODEL.sku)
    switch = "switch.govee_h6020_touch_key"
    query = _frame(_GROUP)
    assert query in lamp.written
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
        ("15 01 ff ff", ("static", -1)),
        ("16 41 32", ("music", None)),
        ("13 41 32", ("music", 65)),
    ],
)
def test_mode_indicator_does_not_invent_a_colour_or_music_code(body, mode) -> None:
    for pair in MODEL.identity.protocol_ids:
        model = resolve(MODEL, "1.00.25", "3.01.00", pair)
        reply = decode(model, _frame(f"aa 05 {body}"))
        assert isinstance(reply, Reply) and reply.fields == {"mode": mode}


def test_unrelated_device_records_are_not_touch_key_evidence() -> None:
    model = resolve(MODEL, None, None, (1, 3))
    reply = decode(model, _frame("ac 00 0100 09 0300 3604 ffffff80 4101 01"))
    assert isinstance(reply, Reply)
    assert reply.fields == {}
    scene = decode(model, _frame("ac 00 0100 0b 0300 4204 00000080 0503 040301"))
    assert isinstance(scene, Reply)
    assert scene.fields == {"touch_key": 1, "mode": ("scene", 259)}


def test_combined_read_replaces_only_a_complete_section_palette() -> None:
    model = resolve(MODEL, None, None, (1, 3))
    state = DeviceState(lambda: model, retained_palette=False)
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
