"""Bulk transport and brightness evidence on shipped lamps."""

import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents import Brightness
from tests.fake_lamp import ADDRESS, Domain, heard


@pytest.mark.parametrize("lamp", ["H60A6"], indirect=True)
async def test_withdrawn_brightness_keeps_the_latest_ack_or_report(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, MODELS["H60A6"]))
    await device.refresh()
    assert await device.submit(Brightness(70))
    state = device.state
    state.withdraw(state.request({"brightness": 30}))
    assert state.value("brightness") == 70
    state.observe({"brightness": 45})
    state.withdraw(state.request({"brightness": 20}))
    assert state.value("brightness") == 45
    await device.link.release()


@pytest.mark.parametrize("lamp", ["H1771", "H60A6"], indirect=True)
async def test_complete_bulk_transport_does_not_retry_a_missing_final_page(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, lamp.speaks.model.product))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    lamp.bulk_omissions[Domain.segments] = 1
    await device.refresh()
    await device.link.release()
    assert len([packet for packet in lamp.written if packet[0] == 0xAC]) == 1
    assert device.state.value(("colour", device.state.segments)) is None
