"""Connect through HA's Bluetooth stack with the cache-clearing client, and recognise stale service caches."""

import asyncio
import logging
from collections.abc import Callable
from contextlib import suppress
from typing import cast

from bleak import BleakClient
from bleak.exc import BleakCharacteristicNotFoundError, BleakDBusError, BleakError, BleakGATTProtocolError
from bleak_retry_connector import BleakClientWithServiceCache, BleakNotFoundError, establish_connection
from homeassistant.components import bluetooth
from homeassistant.core import HomeAssistant

from ..models.product import Product
from ..protocol.advertisement import protocol_ids

_LOGGER = logging.getLogger(__name__)

DISCONNECT_TIMEOUT = 10
VALIDATION_CONNECT_TIMEOUT = 30
PROTOCOL_ID_WAIT = 10  # one of HA's on-demand active scans

# ATT error codes saying the cached service table no longer matches the lamp (#662, #765): invalid handle,
# attribute not found, database out of sync.
_STALE_CODES = frozenset({0x01, 0x0A, 0x12})
# BlueZ errors for a GATT object that has gone from its cached tree.
_STALE_DBUS_ERRORS = frozenset({"org.bluez.Error.DoesNotExist", "org.freedesktop.DBus.Error.UnknownObject"})
DBUS_NO_REPLY = "org.freedesktop.DBus.Error.NoReply"  # the call timed out, so it may have run
_STALE_BLUEZ_KEY = ("org.bluez.GattService1",)  # bleak's KeyError for a vanished service


def is_stale_gatt_error(err: BaseException) -> bool:
    """Whether a failure, or one it was raised from, says the cached service table is out of date. Typed errors only:
    bleak's own, BlueZ's, and the ATT code an ESPHome proxy passes on. HA's library covers only the connect itself."""
    pending, seen = [err], set()
    while pending:
        current = pending.pop()
        if id(current) in seen:
            continue
        seen.add(id(current))
        proxy_code = getattr(getattr(current, "error", None), "error", None)
        if (
            isinstance(current, BleakCharacteristicNotFoundError)
            or (isinstance(current, BleakGATTProtocolError) and current.code in _STALE_CODES)
            or (isinstance(current, BleakDBusError) and current.dbus_error in _STALE_DBUS_ERRORS)
            or (isinstance(current, KeyError) and current.args == _STALE_BLUEZ_KEY)
            or (isinstance(proxy_code, int) and not isinstance(proxy_code, bool) and proxy_code in _STALE_CODES)
        ):
            return True
        pending += [link for link in (current.__cause__, current.__context__) if link is not None]
    return False


async def async_clear_gatt_cache(client: BleakClient) -> None:
    """Ask the connected client's backend to invalidate stale services."""
    try:
        async with asyncio.timeout(DISCONNECT_TIMEOUT):
            await cast(BleakClientWithServiceCache, client).clear_cache()
    except Exception as err:  # noqa: BLE001 - a failed clear only costs the next connect a retry
        _LOGGER.debug("GATT cache clear failed: %s", type(err).__name__)


def _with_reachability(hass: HomeAssistant, address: str, err: BleakError | TimeoutError) -> None:
    """Attach HA's explanation of why the address is or isn't reachable (#765)."""
    with suppress(RuntimeError):
        if diagnostic := bluetooth.async_address_reachability_diagnostics(
            hass, address, bluetooth.BluetoothReachabilityIntent.CONNECTION
        ):
            err.add_note(f"Bluetooth reachability: {diagnostic}")


def _last_advertisement(hass: HomeAssistant, address: str) -> bluetooth.BluetoothServiceInfo | None:
    """HA joins a lamp's packets per scanner and keeps the preferred scanner's; another may hold the protocol ID."""
    info = bluetooth.async_last_service_info(hass, address, connectable=True)
    if info is None or protocol_ids(info.manufacturer_data):
        return info
    for scanner in bluetooth.async_scanner_devices_by_address(hass, address, connectable=True):
        if protocol_ids(found := scanner.advertisement.manufacturer_data):
            return bluetooth.BluetoothServiceInfo(
                info.name, address, info.rssi, found, info.service_data, info.service_uuids, scanner.scanner.source
            )
    return info


async def async_scan_for_protocol_id(hass: HomeAssistant, address: str) -> bluetooth.BluetoothServiceInfo | None:
    """The lamp's last advertisement, after an active scan if no protocol ID has arrived. A lamp may send its ID only
    in a scan response, which passive scanners never request."""
    info = _last_advertisement(hass, address)
    if info is None or protocol_ids(info.manufacturer_data):
        return info
    with suppress(TimeoutError):
        await bluetooth.async_process_advertisements(
            hass,
            lambda seen: bool(protocol_ids(seen.manufacturer_data)),
            bluetooth.BluetoothCallbackMatcher(address=address, connectable=True),
            bluetooth.BluetoothScanningMode.ACTIVE,
            PROTOCOL_ID_WAIT,
        )
    return _last_advertisement(hass, address)


async def async_identifying_advertisement(
    hass: HomeAssistant, address: str, model: Product
) -> bluetooth.BluetoothServiceInfo | None:
    """The lamp's last advertisement, with its protocol ID when the model depends on one and the lamp sends it."""
    info = bluetooth.async_last_service_info(hass, address, connectable=True)
    if info is None or not model.awaits_protocol_id(info.name):
        return info
    return await async_scan_for_protocol_id(hass, address)


async def async_establish_ble_connection(
    hass: HomeAssistant, address: str, *, disconnected_callback: Callable[[BleakClient], None] | None = None
) -> BleakClient:
    """A fresh client from HA's connectable scanners; HA picks the adapter or proxy."""
    try:
        device = bluetooth.async_ble_device_from_address(hass, address, connectable=True)
        if device is None:
            raise BleakNotFoundError("Device not found")
        return await establish_connection(
            BleakClientWithServiceCache, device, address, disconnected_callback=disconnected_callback
        )
    except (BleakError, TimeoutError) as err:
        _with_reachability(hass, address, err)
        raise


async def async_validate_ble_connection(hass: HomeAssistant, address: str) -> None:
    """Prove a connection can be opened and close only the client owned by this validation."""
    async with asyncio.timeout(VALIDATION_CONNECT_TIMEOUT):
        client = await async_establish_ble_connection(hass, address)
    async with asyncio.timeout(DISCONNECT_TIMEOUT):
        await client.disconnect()
