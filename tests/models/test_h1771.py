"""The two sources share a palette but have independent power evidence."""

import pytest

from custom_components.ha_govee_led_ble.models.h1771 import MODEL
from custom_components.ha_govee_led_ble.models.vocab import Read, Register
from custom_components.ha_govee_led_ble.protocol.transport import xor_checksum
from custom_components.ha_govee_led_ble.runtime import intents
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.state import DeviceState
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from tests.fake_lamp import ADDRESS, Domain


def _frame(text: str) -> bytes:
    payload = bytes.fromhex(text).ljust(19, b"\0")
    return payload + bytes([xor_checksum(payload)])


@pytest.mark.parametrize("selector", ["0d", "15"])
def test_recover_mixed_palette_and_both_switches(selector: str) -> None:
    state = DeviceState(lambda: MODEL, False)
    for text in (f"aa 05 {selector} 00 0898", "aa a5 01 01 ffffff 1e ffffff 28 010203 01 ff932c"):
        reply = decode(MODEL, _frame(text))
        assert isinstance(reply, Reply)
        state.observe(reply.fields)
    assert state.value("mode") == ("static", 2200)
    incomplete = state.baseline
    assert incomplete is None
    reply = decode(MODEL, _frame("ac 00 0100 03 0300 360105"))
    assert isinstance(reply, Reply)
    state.observe(reply.fields)
    state.restore_colours([[255, 255, 255], None, None, 2200])
    baseline = state.baseline
    assert baseline is not None
    writes = [frame for intent in intents.restore(MODEL, baseline) for frame in intents.frames(MODEL, intent)]
    assert _frame("33 05 15 01 ffffff 0000 000000 0300") in writes
    assert _frame("33 05 15 01 ffffff 0898 ff932c 0800") in writes
    assert _frame("33 05 15 02 01 0900") in writes
    assert writes[-2:] == [_frame("33 36 00 00"), _frame("33 36 01 01")]


def test_separate_and_combined_source_evidence() -> None:
    assert intents.frames(MODEL, intents.Query(Read.BULK_STATUS)) == [_frame("ac 03 04 41 36 a3 a5")]
    assert intents.frames(MODEL, intents.Query(Read.COLOUR_MODE)) == [_frame("aa 05 01")]
    assert intents.frames(MODEL, intents.Query(Read.PARTS)) == [_frame("ac 03 01 36")]
    assert intents.evidence(MODEL, intents.PartPower("source_0", True)) is Read.PARTS
    reply = decode(MODEL, _frame("aa 36 01 00"))
    assert isinstance(reply, Reply)
    assert reply.fields == {("part", 0): True, ("part", 1): False}
    reply = decode(MODEL, _frame("ac 00 0100 06 0300 05040d000898"))
    assert isinstance(reply, Reply)
    assert reply.fields == {"mode": ("static", 2200)}
    assert decode(MODEL, _frame("ac 00 0100 06 0300 010100 360105")) is None


def test_reverse_lookup_preserves_explicit_rgb_and_aliases() -> None:
    state = DeviceState(lambda: MODEL, False)
    for text in ("aa 05 15 01 0000", "aa 36 01 01", "aa a5 01 01 ff932c 1e ff932c 28 ccdbff 01 010203"):
        reply = decode(MODEL, _frame(text))
        assert isinstance(reply, Reply)
        state.observe(reply.fields)
    state.restore_colours([[255, 147, 44], None, None, None])
    baseline = state.baseline
    assert baseline is not None
    writes = [frame for intent in intents.restore(MODEL, baseline) for frame in intents.frames(MODEL, intent)]
    assert _frame("33 05 15 01 ff932c 0000 000000 0100") in writes
    assert _frame("33 05 15 01 ffffff 0898 ff932c 0200") in writes
    assert _frame("33 05 15 01 ffffff 2710 ccdbff 0400") in writes


@pytest.mark.parametrize("lamp", ["H1771"], indirect=True)
async def test_gradual_is_only_a_fresh_live_setting(hass, lamp) -> None:
    device = Device(hass, ADDRESS, MODEL)
    lamp.camera[Domain.gradual] = 1
    await device.refresh()
    assert [p for p in lamp.written if p[0] == 0xAC] == [_frame("ac 03 04 41 36 a3 a5")]
    live = device.snapshot()
    static = device.snapshot(static=True)
    assert live is not None and static is not None
    assert live.settings["gradual"] == 1
    device.state.observe({"gradual": 0})
    gradual = intents.SetRegister(Register.GRADUAL, 1)
    assert gradual in intents.put_back(MODEL, live, device.state.reported)
    assert gradual not in intents.put_back(MODEL, static, device.state.reported)
    await device.release()
    lamp.written.clear()
    lamp.bulk_omissions.update({0xA3: 1, 0x41: 1})
    await device.refresh()
    assert [p for p in lamp.written if p[0] == 0xAC] == [_frame("ac 03 04 41 36 a3 a5")]
    recovered = device.snapshot()
    assert recovered is not None and "gradual" not in recovered.settings
    assert gradual not in intents.put_back(MODEL, live, device.state.reported)
    await device.release()
