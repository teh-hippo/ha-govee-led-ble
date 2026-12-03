"""Stale service-cache errors as BlueZ, ESPHome and bleak report them."""

from unittest.mock import call, patch

import pytest
from bleak.exc import BleakError

from custom_components.ha_govee_led_ble.runtime.ble_connection import (
    async_establish_ble_connection,
    is_stale_gatt_error,
)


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


@pytest.mark.parametrize(("message", "cleared"), [("characteristic not found", True), ("le-connection-abort", False)])
async def test_a_stale_connect_clears_the_cache_by_address(hass, message: str, cleared: bool) -> None:
    """BlueZ can fail before handing back a client: the cache is cleared by address; HA's library does the rest."""
    base = "custom_components.ha_govee_led_ble.runtime.ble_connection"
    with (
        patch(f"{base}.bluetooth.async_ble_device_from_address", return_value=object()),
        patch(f"{base}.establish_connection", side_effect=BleakError(message)),
        patch(f"{base}.clear_cache") as clear_cache,
        pytest.raises(BleakError),
    ):
        await async_establish_ble_connection(hass, "AA:BB:CC:DD:EE:FF")
    assert clear_cache.await_args_list == ([call("AA:BB:CC:DD:EE:FF")] if cleared else [])
