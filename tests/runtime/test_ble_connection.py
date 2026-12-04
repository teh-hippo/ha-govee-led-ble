"""Stale service-cache errors as bleak, BlueZ and ESPHome proxies type them."""

from types import SimpleNamespace
from unittest.mock import call, patch

import pytest
from bleak.exc import BleakCharacteristicNotFoundError, BleakDBusError, BleakError, BleakGATTProtocolError

from custom_components.ha_govee_led_ble.runtime.ble_connection import (
    async_establish_ble_connection,
    is_stale_gatt_error,
)


class GATTAPIError(Exception):
    """Shaped like the proxy library's GATT error: the ATT code sits at `.error.error`."""

    def __init__(self, code: int) -> None:
        super().__init__(f"GATT error {code}")
        self.error = SimpleNamespace(error=code)


def _raised_from(outer: BaseException, inner: BaseException) -> BaseException:
    outer.__cause__ = inner
    return outer


@pytest.mark.parametrize(
    ("error", "stale"),
    [
        (BleakCharacteristicNotFoundError("00010203-0405-0607-0809-0a0b0c0d2b11"), True),
        (BleakDBusError("org.bluez.Error.DoesNotExist", []), True),
        (BleakDBusError("org.freedesktop.DBus.Error.UnknownObject", []), True),
        (KeyError("org.bluez.GattService1"), True),
        (_raised_from(BleakError("write failed"), _raised_from(TimeoutError(), BleakGATTProtocolError(0x01))), True),
        (BleakGATTProtocolError(0x12), True),  # database out of sync (#662)
        (_raised_from(BleakError("proxy write failed"), GATTAPIError(0x01)), True),  # invalid handle via a proxy
        (_raised_from(TimeoutError(), BleakGATTProtocolError(0x0A)), True),
        (BleakGATTProtocolError(0x0E), False),
        (_raised_from(BleakError("proxy write failed"), GATTAPIError(-1)), False),  # dropped mid-operation
        (BleakDBusError("org.bluez.Error.Failed", []), False),
        (BleakError("characteristic not found"), False),  # text alone is not evidence
    ],
)
def test_stale_gatt_errors(error: BaseException, stale: bool) -> None:
    assert is_stale_gatt_error(error) is stale


@pytest.mark.parametrize(
    ("error", "cleared"),
    [(BleakDBusError("org.bluez.Error.DoesNotExist", []), True), (BleakError("le-connection-abort"), False)],
)
async def test_a_stale_connect_clears_the_cache_by_address(hass, error: BaseException, cleared: bool) -> None:
    """BlueZ can fail before handing back a client: the cache is cleared by address; HA's library does the rest."""
    base = "custom_components.ha_govee_led_ble.runtime.ble_connection"
    with (
        patch(f"{base}.bluetooth.async_ble_device_from_address", return_value=object()),
        patch(f"{base}.establish_connection", side_effect=error),
        patch(f"{base}.clear_cache") as clear_cache,
        pytest.raises(BleakError),
    ):
        await async_establish_ble_connection(hass, "AA:BB:CC:DD:EE:FF")
    assert clear_cache.await_args_list == ([call("AA:BB:CC:DD:EE:FF")] if cleared else [])
