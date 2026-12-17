"""Connection recovery and validation ownership."""

import asyncio
from unittest.mock import AsyncMock, patch

import pytest
from bleak.exc import BleakDBusError
from bleak_retry_connector import BleakClientWithServiceCache

from custom_components.ha_govee_led_ble.runtime import ble_connection as ble
from tests.fake_lamp import ADDRESS


async def test_failed_connect_leaves_recovery_to_the_connector(hass) -> None:
    error = BleakDBusError("org.bluez.Error.DoesNotExist", [])
    with (
        patch.object(ble.bluetooth, "async_ble_device_from_address") as resolve,
        patch.object(ble.bluetooth, "async_address_reachability_diagnostics", return_value="No connectable proxy"),
        patch.object(ble, "establish_connection", side_effect=error) as connect,
        patch("bleak_retry_connector.bluez.get_device") as lookup,
        pytest.raises(BleakDBusError) as raised,
    ):
        await ble.async_establish_ble_connection(hass, ADDRESS)
    connect.assert_awaited_once_with(
        BleakClientWithServiceCache, resolve.return_value, ADDRESS, disconnected_callback=None
    )
    lookup.assert_not_called()
    assert raised.value is error
    assert error.__notes__ == ["Bluetooth reachability: No connectable proxy"]


@pytest.mark.parametrize("opened", [False, True])
@pytest.mark.parametrize("failure", [TimeoutError, asyncio.CancelledError])
async def test_validation_only_closes_its_client(hass, opened, failure) -> None:
    async def interrupt(*args):
        if failure is asyncio.CancelledError:
            raise failure
        await asyncio.Future()

    client = AsyncMock()
    client.disconnect.side_effect = interrupt
    with (
        patch.object(
            ble, "async_establish_ble_connection", return_value=client, side_effect=None if opened else interrupt
        ),
        patch.object(ble, "VALIDATION_CONNECT_TIMEOUT", 0),
        patch.object(ble, "DISCONNECT_TIMEOUT", 0),
        patch("bleak_retry_connector.get_device") as lookup,
        pytest.raises(failure),
    ):
        await ble.async_validate_ble_connection(hass, ADDRESS)
    assert client.disconnect.await_count == int(opened)
    lookup.assert_not_called()
