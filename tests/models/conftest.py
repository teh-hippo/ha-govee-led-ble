"""Connected models for unsolicited report tests."""

import pytest

from custom_components.ha_govee_led_ble.runtime.device import Device
from tests import ADDRESS
from tests.fake_lamp import heard


@pytest.fixture
async def listening_device(hass, lamp):
    device = heard(Device(hass, ADDRESS, lamp.speaks.model.product))
    try:
        async with device.link.session():
            yield device, lamp.clients[-1].notify
    finally:
        await device.link.release()
