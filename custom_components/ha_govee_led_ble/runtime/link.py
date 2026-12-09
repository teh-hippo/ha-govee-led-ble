"""One BLE link: a fresh client per connection, notifications, writes, and hold or release."""

import asyncio
import logging
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager, suppress
from functools import partial
from typing import Any

from bleak import BleakClient
from bleak.exc import BleakError
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.event import async_call_later

from ..protocol.transport import ENCRYPTION_UUID, READ_UUID, WRITE_UUID
from .ble_connection import (
    DISCONNECT_TIMEOUT,
    async_clear_gatt_cache,
    async_ensure_mtu,
    async_establish_ble_connection,
    is_stale_gatt_error,
    light_characteristic,
)
from .encryption import EncryptionLatch, EncryptionSession, SessionError, SessionReason

_LOGGER = logging.getLogger(__name__)


class Link:
    """In release mode (the default) an idle link disconnects; in hold mode we leave it up (the coordinator's poll keeps
    it busy, because lamps end a quiet link)."""

    def __init__(
        self,
        hass: HomeAssistant,
        address: str,
        on_frame: Callable[[bytes], None],
        on_lost: Callable[[], None],  # the link ended without us asking
        idle_release: float,
        on_subscribe: Callable[[], None],
        *,
        handshake_timeout: float,
        latch: EncryptionLatch,
    ) -> None:
        self.hass = hass
        self.address = address
        self.hold = False
        self.idle_release = idle_release
        self._handshake_timeout = handshake_timeout
        self._on_subscribe = on_subscribe
        self._on_frame = on_frame
        self._on_lost = on_lost
        self.encryption = EncryptionSession(address, latch)
        self._client: BleakClient | None = None
        self._closing: asyncio.Task[None] | None = None
        self._users = 0
        self._cancel_release: CALLBACK_TYPE | None = None

    @property
    def connected(self) -> bool:
        return self._client is not None

    def observe_advertisement(self, *, encrypted: bool) -> None:
        if self.encryption.observe_advertisement(encrypted=encrypted) and (client := self._client) is not None:
            self._lost(client)

    def _ensure_current(self, client: BleakClient) -> None:
        if self._client is not client:
            raise SessionError(SessionReason.SESSION_RESET)

    @asynccontextmanager
    async def session(self) -> AsyncIterator[bool]:
        """Use the link, connecting first if needed; yields whether this is a new subscription."""
        self._users += 1
        if self._cancel_release:
            self._cancel_release()
            self._cancel_release = None
        try:
            yield await self._connect()
        finally:
            self._users -= 1
            if not self.hold and not self._users and self._client is not None:
                self._cancel_release = async_call_later(self.hass, self.idle_release, self._idle)

    @callback
    def _idle(self, _now: object) -> None:
        self._cancel_release = None
        if not self._users:
            self.hass.async_create_task(self.release())

    async def _await_closing(self) -> None:
        while (closing := self._closing) is not None and not closing.done():
            await asyncio.shield(closing)
        self._closing = None

    def _start_retire(self, client: BleakClient, *, clear_cache: bool = False) -> asyncio.Task[None]:
        previous = self._closing

        async def _run() -> None:
            if previous is not None and not previous.done():
                with suppress(asyncio.CancelledError):
                    await previous
            if clear_cache:
                await async_clear_gatt_cache(client)
            await _disconnect(client)

        task = self.hass.async_create_background_task(_run(), "govee retire client")
        self._closing = None if task.done() else task
        return task

    async def _connect(self) -> bool:
        if self._client is not None:
            return False
        await self._await_closing()
        started = time.monotonic()
        client = await async_establish_ble_connection(self.hass, self.address, disconnected_callback=self._lost)
        connected = time.monotonic()
        self._client = client
        try:
            marker_char = light_characteristic(client, ENCRYPTION_UUID)
            if marker_char is None:
                self.encryption.select_absent()
            else:
                self.encryption.mark_reading()
                async with asyncio.timeout(self._handshake_timeout):
                    raw_marker = bytes(await client.read_gatt_char(marker_char))
                self._ensure_current(client)
                self.encryption.select_marker(raw_marker)
            self._on_subscribe()
            await client.start_notify(READ_UUID, partial(self._receive, client))
            self._ensure_current(client)
            if not self.encryption.ready:
                async with asyncio.timeout(self._handshake_timeout):
                    mtu = await async_ensure_mtu(client, self.encryption.min_mtu)
                    self._ensure_current(client)
                    self.encryption.begin_handshake(mtu)
                    while (step := self.encryption.next_handshake_step()) is not None:
                        request, waiter = step
                        await client.write_gatt_char(WRITE_UUID, request, response=False)
                        self._ensure_current(client)
                        reply = await waiter
                        self._ensure_current(client)
                        self.encryption.receive_handshake_reply(waiter, reply)
        except BaseException as err:
            await self._fail(client, err)
            raise
        _LOGGER.debug(
            "%s: connected in %.2fs, subscribed in %.2fs",
            self.address,
            connected - started,
            time.monotonic() - connected,
        )
        return True

    def _receive(self, client: BleakClient, _sender: Any, data: bytearray) -> None:
        if client is self._client and (frame := self.encryption.decode(bytes(data))) is not None:
            self._on_frame(frame)

    async def write(self, frame: bytes) -> None:
        client = self._client
        if client is None:
            raise BleakError("Not connected")
        try:
            await client.write_gatt_char(WRITE_UUID, self.encryption.encode(frame), response=False)
        except BaseException as err:
            await self._fail(client, err)
            raise

    async def release(self) -> None:
        """Disconnect because we are done with the link."""
        if self._cancel_release:
            self._cancel_release()
            self._cancel_release = None
        if (client := self._client) is not None:
            self._client = None
            self.encryption.reset()
            self._start_retire(client)
        await self._await_closing()

    def _lost(self, client: BleakClient) -> None:
        if client is self._client:
            self._client = None
            self.encryption.reset()
            self._start_retire(client)
            self._on_lost()

    async def _fail(self, client: BleakClient, err: BaseException) -> None:
        """Every failure retires the client: clear a stale GATT cache, then disconnect."""
        if client is self._client:
            self._client = None
            self.encryption.reset()
            self._on_lost()
        await asyncio.shield(self._start_retire(client, clear_cache=is_stale_gatt_error(err)))


async def _disconnect(client: BleakClient) -> None:
    try:
        async with asyncio.timeout(DISCONNECT_TIMEOUT):
            await client.disconnect()
    except Exception as err:  # noqa: BLE001 - a client that cannot disconnect is already gone
        _LOGGER.debug("Disconnect failed: %s", type(err).__name__)
