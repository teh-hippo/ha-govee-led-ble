"""Connect through HA's Bluetooth stack with the cache-clearing client, and recognise stale service caches."""

import asyncio
import logging
import warnings
from collections.abc import Callable
from contextlib import suppress
from typing import Any, cast

from bleak import BleakClient
from bleak.exc import BleakCharacteristicNotFoundError, BleakDBusError, BleakError, BleakGATTProtocolError
from bleak_retry_connector import (
    BleakClientWithServiceCache,
    clear_cache,
    close_stale_connections_by_address,
    establish_connection,
)
from homeassistant.components import bluetooth
from homeassistant.core import HomeAssistant

from ..protocol.transport import LIGHT_SERVICE_UUID

_LOGGER = logging.getLogger(__name__)

DISCONNECT_TIMEOUT = 10
VALIDATION_CONNECT_TIMEOUT = 30

# ATT error codes saying the cached service table no longer matches the lamp (#662, #765): invalid handle,
# attribute not found, database out of sync.
_STALE_CODES = frozenset({0x01, 0x0A, 0x12})
# BlueZ errors for a GATT object that has gone from its cached tree.
_STALE_DBUS_ERRORS = frozenset({"org.bluez.Error.DoesNotExist", "org.freedesktop.DBus.Error.UnknownObject"})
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
        if (
            isinstance(current, BleakCharacteristicNotFoundError)
            or (isinstance(current, BleakGATTProtocolError) and current.code in _STALE_CODES)
            or (isinstance(current, BleakDBusError) and current.dbus_error in _STALE_DBUS_ERRORS)
            or (isinstance(current, KeyError) and current.args == _STALE_BLUEZ_KEY)
            or getattr(getattr(current, "error", None), "error", None) in _STALE_CODES  # ESPHome proxy GATT error
        ):
            return True
        pending += [link for link in (current.__cause__, current.__context__) if link is not None]
    return False


async def async_clear_gatt_cache(client: BleakClient) -> None:
    """Clear the service cache through the client that saw it go stale; the next connect reads services afresh."""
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


async def async_establish_ble_connection(
    hass: HomeAssistant, address: str, *, disconnected_callback: Callable[[BleakClient], None] | None = None
) -> BleakClient:
    """A fresh client from HA's connectable scanners; HA picks the adapter or proxy."""
    try:
        device = bluetooth.async_ble_device_from_address(hass, address, connectable=True)
        if device is None:
            raise BleakError("Device not found")
        return await establish_connection(
            BleakClientWithServiceCache, device, address, disconnected_callback=disconnected_callback
        )
    except (BleakError, TimeoutError) as err:
        if is_stale_gatt_error(err):
            with suppress(Exception):  # BlueZ can fail before returning a client to clear through
                async with asyncio.timeout(DISCONNECT_TIMEOUT):
                    await clear_cache(address)
        _with_reachability(hass, address, err)
        raise


async def async_validate_ble_connection(hass: HomeAssistant, address: str) -> None:
    """Prove a connection can be opened (config flow); a client that will not close is closed by address."""
    try:
        async with asyncio.timeout(VALIDATION_CONNECT_TIMEOUT):
            client = await async_establish_ble_connection(hass, address)
    except TimeoutError as err:
        await _close_by_address(address)
        raise BleakError("Timed out opening the validation connection") from err
    try:
        async with asyncio.timeout(DISCONNECT_TIMEOUT):
            await client.disconnect()
    except BleakError, TimeoutError:
        await _close_by_address(address)


async def _close_by_address(address: str) -> None:
    try:
        async with asyncio.timeout(DISCONNECT_TIMEOUT):
            await close_stale_connections_by_address(address)
    except (BleakError, TimeoutError) as err:
        raise BleakError("Failed to close the validation connection") from err


def light_characteristic(client: BleakClient, uuid: str) -> Any | None:
    """Characteristic `uuid` scoped to the Govee light service, ignoring OTA or other services (#651)."""
    return next(
        (
            candidate
            for service in client.services
            if service.uuid == LIGHT_SERVICE_UUID
            for candidate in service.characteristics
            if candidate.uuid == uuid
        ),
        None,
    )


def _read_mtu(client: BleakClient) -> int:
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="Using default MTU value", category=UserWarning)
        mtu = client.mtu_size
    return mtu if isinstance(mtu, int) and not isinstance(mtu, bool) else 0


async def async_ensure_mtu(client: BleakClient, minimum: int) -> int:
    """BlueZ reports the default 23-byte MTU until `_acquire_mtu` reads the negotiated value."""
    mtu = _read_mtu(client)
    if mtu < minimum and callable(acquire := getattr(getattr(client, "_backend", None), "_acquire_mtu", None)):
        await acquire()
        mtu = _read_mtu(client)
    return mtu
