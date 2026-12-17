"""Connected models for unsolicited report tests."""

import pytest

from custom_components.ha_govee_led_ble.runtime.device import Device
from tests.fake_lamp import ADDRESS


@pytest.fixture
async def listening_device(hass, lamp):
    device = Device(hass, ADDRESS, lamp.speaks.model)
    try:
        async with device.link.session():
            yield device, lamp.clients[-1].notify
    finally:
        await device.release()
