"""The H6072's low-blue-light switch and level."""

import asyncio
from dataclasses import replace

import pytest
from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.helpers import entity_registry as er

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.status import Pacing
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.exchange import RejectedError
from custom_components.ha_govee_led_ble.runtime.intents import SetOwn
from tests.conftest import setup_loaded
from tests.fake_lamp import ADDRESS, Domain, heard, lamp_for

_ADDR = ADDRESS.replace(":", "").lower()
_LAMP = MODELS["H6072"]
LOW_BLUE = replace(
    _LAMP, connection=replace(_LAMP.connection, pacing=Pacing(reply=0.05, read=0.05, identity_interval=0.0))
)
LOW_BLUE_LAMP = pytest.mark.parametrize("lamp", [replace(lamp_for("H6072"), firmware=b"2.04.07")], indirect=True)


def _low_blue(enabled: bool, *level: object) -> SetOwn:
    return SetOwn("low_blue_light", {"enabled": enabled, **dict(zip(("level",), level, strict=False))})


def _device(hass) -> Device:
    device = heard(Device(hass, ADDRESS, LOW_BLUE))
    device.identity.observe((2, 1))
    return device


@LOW_BLUE_LAMP
async def test_low_blue_toggle_preserves_zero_from_reply(hass, lamp) -> None:
    lamp.low_blue_light = (False, 0)
    device = _device(hass)
    await device.refresh()
    assert device.state.value("low_blue_light_enabled") is False
    assert device.state.value("low_blue_light_level") == 0
    lamp.written.clear()

    assert await device.submit(_low_blue(True))
    assert lamp.low_blue_light == (True, 0)
    assert [packet[:7] for packet in lamp.written] == [bytes((0x33, 0xBA, 1, 1, 100, 100, 0))]
    assert device.state.field("low_blue_light_enabled").confirmed
    assert device.state.field("low_blue_light_enabled").observed is False
    await device.link.release()


@LOW_BLUE_LAMP
@pytest.mark.parametrize("level", [1, 19, 100])
async def test_low_blue_slider_writes_enabled_and_level_without_readback(hass, lamp, level) -> None:
    device = _device(hass)
    await device.refresh()
    lamp.written.clear()

    assert await device.submit(_low_blue(True, level))
    assert lamp.low_blue_light == (True, level)
    assert [packet[:7] for packet in lamp.written] == [bytes((0x33, 0xBA, 1, 1, 100, 100, level))]
    assert device.state.value("low_blue_light_level") == level
    assert device.state.field("low_blue_light_level").observed == 100
    assert device.state.field("low_blue_light_level").confirmed
    await device.link.release()


@LOW_BLUE_LAMP
@pytest.mark.parametrize("level", [0, 101, True, 1.5, "1"])
async def test_low_blue_slider_rejects_invalid_values_without_writing(hass, lamp, level) -> None:
    device = _device(hass)
    await device.refresh()
    lamp.written.clear()
    with pytest.raises(ValueError, match="invalid low-blue-light setting"):
        await device.submit(_low_blue(True, level))
    assert not lamp.written
    await device.link.release()


@LOW_BLUE_LAMP
async def test_low_blue_refusal_withdraws_both_requested_values(hass, lamp) -> None:
    device = _device(hass)
    await device.refresh()
    lamp.refuse_low_blue_light = True

    with pytest.raises(RejectedError):
        await device.submit(_low_blue(True, 1))
    assert device.state.value("low_blue_light_enabled") is False
    assert device.state.value("low_blue_light_level") == 100
    assert lamp.low_blue_light == (False, 100)
    await device.link.release()


@LOW_BLUE_LAMP
async def test_low_blue_unknown_level_uses_fallback_without_observing_it(hass, lamp) -> None:
    device = _device(hass)
    lamp.drop[Domain.low_blue_light] = 100
    await device.refresh()

    assert await device.submit(_low_blue(False))
    assert lamp.low_blue_light == (False, 100)
    assert device.state.field("low_blue_light_level").observed is None
    assert device.state.value("low_blue_light_level") is None
    await device.link.release()


@LOW_BLUE_LAMP
async def test_low_blue_queued_slider_does_not_change_in_flight_toggle(hass, lamp) -> None:
    device = _device(hass)
    await device.refresh()
    lamp.written.clear()
    lamp.write_started, lamp.write_gate = asyncio.Event(), asyncio.Event()
    toggle = asyncio.create_task(device.submit(_low_blue(True)))
    await asyncio.wait_for(lamp.write_started.wait(), 1)
    slider = asyncio.create_task(device.submit(_low_blue(True, 1)))
    await asyncio.sleep(0)
    lamp.write_gate.set()

    assert all(await asyncio.gather(toggle, slider))
    assert [packet[6] for packet in lamp.written if packet[:3] == b"\x33\xba\x01"] == [100, 1]
    await device.link.release()


@LOW_BLUE_LAMP
async def test_low_blue_matching_reply_cannot_replace_missing_ack(hass, lamp) -> None:
    device = _device(hass)
    await device.refresh()
    lamp.low_blue_light_ack = "unsolicited"

    assert not await device.submit(_low_blue(True, 1))
    assert device.state.field("low_blue_light_enabled").observed is True
    assert device.state.field("low_blue_light_level").observed == 1
    assert not device.state.field("low_blue_light_enabled").confirmed
    assert not device.state.field("low_blue_light_level").confirmed
    await device.link.release()


@LOW_BLUE_LAMP
async def test_low_blue_toggle_uses_last_acknowledged_level_after_unanswered_write(hass, lamp) -> None:
    device = _device(hass)
    await device.refresh()
    assert await device.submit(_low_blue(True, 20))
    lamp.low_blue_light_ack = "unanswered"
    assert not await device.submit(_low_blue(True, 30))
    lamp.low_blue_light_ack = "accepted"

    assert await device.submit(_low_blue(False))
    assert lamp.low_blue_light == (False, 20)
    await device.link.release()


@LOW_BLUE_LAMP
async def test_low_blue_controls_preserve_reported_zero_and_slider_enables(hass, setup_entry, lamp) -> None:
    lamp.low_blue_light = (False, 0)
    await setup_loaded(setup_entry, LOW_BLUE)
    registry = er.async_get(hass)
    switch = registry.async_get_entity_id("switch", DOMAIN, f"{_ADDR}_low_blue_light")
    number = registry.async_get_entity_id("number", DOMAIN, f"{_ADDR}_low_blue_light")
    assert switch is not None and number is not None
    assert hass.states.get(switch).state == STATE_OFF
    assert float(hass.states.get(number).state) == 0

    await hass.services.async_call("switch", "turn_on", {"entity_id": switch}, blocking=True)
    assert lamp.low_blue_light == (True, 0)
    await hass.services.async_call("switch", "turn_off", {"entity_id": switch}, blocking=True)
    await hass.services.async_call("number", "set_value", {"entity_id": number, "value": 20}, blocking=True)
    assert lamp.low_blue_light == (True, 20)
    assert hass.states.get(switch).state == STATE_ON
    assert float(hass.states.get(number).state) == 20
