"""The two sources share a palette but have independent power evidence."""

import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import Read, Register
from custom_components.ha_govee_led_ble.protocol.transport import xor_checksum
from custom_components.ha_govee_led_ble.runtime import intents
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.state import DeviceState
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from tests.fake_lamp import ADDRESS, Domain, heard
from tests.identified import resolve_for

MODEL = resolve_for(MODELS["H1771"], protocol="1/2")


def _frame(text: str) -> bytes:
    payload = bytes.fromhex(text).ljust(19, b"\0")
    return payload + bytes([xor_checksum(payload)])


@pytest.mark.parametrize(("selector", "temperature"), [("0d", 2200), ("15", None)])
def test_recover_mixed_palette_and_both_switches(selector: str, temperature: int | None) -> None:
    state = DeviceState(lambda: MODEL, False)
    for text in (f"aa 05 {selector} 00 0898", "aa a5 01 01 ffffff 1e ffffff 28 010203 01 ff932c"):
        reply = decode(MODEL, _frame(text))
        assert isinstance(reply, Reply)
        state.observe(reply.fields)
    assert state.value("mode") == ("static", temperature)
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


@pytest.mark.parametrize("protocol", ["1/1", "1/2"])
def test_only_switch_detail_updates_power_and_sources(protocol: str) -> None:
    model = resolve_for(MODELS["H1771"], protocol=protocol)
    for subtype in ("00", "ff"):
        other = decode(model, _frame(f"ee 30 {subtype} 95"))
        assert isinstance(other, Reply)
        assert not other.fields
    reply = decode(model, _frame("ee 30 01 95"))
    assert isinstance(reply, Reply)
    assert reply.fields == {"power": True, ("part", 0): False, ("part", 1): True}


def test_separate_and_combined_source_evidence() -> None:
    assert intents.frames(MODEL, intents.Query(Read.BULK_STATUS)) == [_frame("ac 03 04 41 36 a3 a5")]
    assert intents.frames(MODEL, intents.Query(Read.COLOUR_MODE)) == [_frame("aa 05 01")]
    assert intents.frames(MODEL, intents.Query(Read.PARTS)) == [_frame("ac 03 01 36")]
    assert intents.evidence(MODEL, intents.PartPower("source_0", True)) == Read.PARTS
    reply = decode(MODEL, _frame("aa 36 01 00"))
    assert isinstance(reply, Reply)
    assert reply.fields == {("part", 0): True, ("part", 1): False}
    reply = decode(MODEL, _frame("ac 00 0100 06 0300 05040d000898"))
    assert isinstance(reply, Reply)
    assert reply.fields == {"mode": ("static", None)}
    assert decode(MODEL, _frame("ac 00 0100 06 0300 010100 360105")) is None


def test_shared_part_record_does_not_change_the_switches() -> None:
    reply = decode(MODEL, _frame("ac 00 0100 05 0300 30030101"))
    assert isinstance(reply, Reply)
    assert not any(isinstance(key, tuple) for key in reply.fields)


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
async def test_effect_off_leaves_gradual_unchanged(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, MODEL.product))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    lamp.camera[Domain.gradual] = 1
    await device.refresh()
    assert [p for p in lamp.written if p[0] == 0xAC] == [_frame("ac 03 04 41 36 a3 a5")]
    static = device.static_snapshot()
    assert static is not None
    assert device.state.reported("gradual") == 1
    device.state.observe({"gradual": 0})
    gradual = intents.SetRegister(Register.GRADUAL, 1)
    assert gradual not in intents.steps(MODEL, intents.PutBack(static))
    await device.release()
    lamp.written.clear()
    lamp.bulk_omissions.update({0xA3: 1, 0x41: 1})
    await device.refresh()
    assert [p for p in lamp.written if p[0] == 0xAC] == [_frame("ac 03 04 41 36 a3 a5")]
    await device.release()
