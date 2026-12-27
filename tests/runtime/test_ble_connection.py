"""Connection recovery and validation ownership."""

import asyncio
from unittest.mock import AsyncMock, patch

import pytest
from bleak.exc import BleakDBusError, BleakError
from bleak_retry_connector import BleakClientWithServiceCache

from custom_components.ha_govee_led_ble.runtime import ble_connection as ble
from custom_components.ha_govee_led_ble.runtime import link
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents import Power
from tests.fake_lamp import ADDRESS, Domain, heard
from tests.lamps import HRGBIC

LAMP_SKU = HRGBIC.sku


@pytest.mark.parametrize("hold", [False, True])
async def test_shutdown_retires_a_late_connection_without_subscribing(hass, lamp, hold) -> None:
    device = heard(Device(hass, ADDRESS, HRGBIC))
    establish = link.async_establish_ble_connection

    async def connect(*args, **kwargs):
        client = await establish(*args, **kwargs)
        await device.shutdown()
        return client

    device.link.hold = hold
    with patch.object(link, "async_establish_ble_connection", side_effect=connect), pytest.raises(BleakError):
        await device.refresh()
    client = lamp.clients[-1]
    assert client.callback is None and client.disconnect_count == 1
    assert not device.link.connected and not client.connected
    with pytest.raises(BleakError):
        await device.refresh()
    assert len(lamp.clients) == 1


async def test_shutdown_ends_a_pending_reply_and_blocks_queued_commands(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, HRGBIC))
    requested = asyncio.Event()

    def observe(data: bytes) -> None:
        if data[:2] == bytes([0xAA, Domain.brightness]):
            requested.set()

    lamp.on_write = observe
    lamp.drop[Domain.brightness] = 1
    reading = asyncio.create_task(device.refresh(give_way=False))
    await asyncio.wait_for(requested.wait(), 1)
    queued = asyncio.create_task(device.submit(Power(False)))
    await device.shutdown()
    for task in (reading, queued):
        with pytest.raises(BleakError):
            await asyncio.wait_for(task, 1)
    assert len(lamp.clients) == 1 and not lamp.clients[0].connected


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
