"""Stale service-cache errors as BlueZ, ESPHome and bleak report them."""

import pytest
from bleak.exc import BleakError

from custom_components.ha_govee_led_ble.runtime.ble_connection import is_stale_gatt_error


class BleakGATTProtocolError(BleakError):
    def __init__(self, code: int) -> None:
        super().__init__(f"protocol error {code}")
        self.code = code


def _raised_from(outer: BaseException, inner: BaseException) -> BaseException:
    outer.__cause__ = inner
    return outer


@pytest.mark.parametrize(
    ("error", "stale"),
    [
        (BleakError("Characteristic 00010203-0405-0607-0809-0a0b0c0d2b11 was not found!"), True),
        (BleakError("org.bluez.Error.DoesNotExist: characteristic not found"), True),
        (KeyError("org.bluez.GattService1"), True),
        (BleakGATTProtocolError(0x12), True),  # database out of sync (#662)
        (_raised_from(TimeoutError(), BleakError("service handle 0x0010 invalid handle")), True),
        (BleakGATTProtocolError(0x0E), False),
        (BleakError("Device not found"), False),
        (BleakError("le-connection-abort-by-local"), False),
    ],
)
def test_stale_gatt_errors(error: BaseException, stale: bool) -> None:
    assert is_stale_gatt_error(error) is stale
