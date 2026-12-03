"""Connect through HA's Bluetooth stack with the cache-clearing client, and recognise stale service caches."""

import asyncio
import logging
from collections.abc import Callable
from contextlib import suppress
from typing import cast

from bleak import BleakClient
from bleak.exc import BleakError
from bleak_retry_connector import (
    BleakClientWithServiceCache,
    clear_cache,
    close_stale_connections_by_address,
    establish_connection,
)
from homeassistant.components import bluetooth
from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

DISCONNECT_TIMEOUT = 10
VALIDATION_CONNECT_TIMEOUT = 30

# A GATT word plus a stale marker, as real stale-cache failures read (BlueZ, ESPHome, bleak); see #765 and #662.
_GATT_WORDS = ("attribute", "characteristic", "gatt", "handle", "service")
_STALE_MARKERS = (
    "attribute not found",
    "does not exist",
    "doesnotexist",
    "invalid handle",
    "not available",
    "not found",
    "unknown object",
    "unknownobject",
)
_STALE_GATT_CODES = frozenset({0x01, 0x0A, 0x12})  # invalid handle, attribute not found, database out of sync


def is_stale_gatt_error(err: BaseException) -> bool:
    """Whether an error, or one it was raised from, says the cached service table is out of date."""
    seen: set[int] = set()
    pending: list[BaseException] = [err]
    while pending:
        current = pending.pop()
        if id(current) in seen:
            continue
        seen.add(id(current))
        if isinstance(current, KeyError) and current.args == ("org.bluez.GattService1",):
            return True
        name = type(current).__name__
        if "CharacteristicNotFound" in name or (
            name == "BleakGATTProtocolError" and getattr(current, "code", None) in _STALE_GATT_CODES
        ):
            return True
        text = f"{current} {getattr(current, 'dbus_error', '')}".lower()
        if any(word in text for word in _GATT_WORDS) and any(marker in text for marker in _STALE_MARKERS):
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
