"""One BLE link: a fresh client per connection, notifications, writes, and hold or release."""

import asyncio
import logging
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from functools import partial
from typing import Any

from bleak import BleakClient
from bleak.exc import BleakError
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.event import async_call_later

from ..protocol.transport import READ_UUID, WRITE_UUID
from .ble_connection import (
    DISCONNECT_TIMEOUT,
    async_clear_gatt_cache,
    async_establish_ble_connection,
    is_stale_gatt_error,
)

_LOGGER = logging.getLogger(__name__)


class Link:
    """In release mode (the default) an idle link disconnects; in hold mode it stays up, kept alive with a frame
    whenever it has been quiet for `keep_alive` seconds, because lamps end a quiet link."""

    def __init__(
        self,
        hass: HomeAssistant,
        address: str,
        on_frame: Callable[[bytes], None],
        on_lost: Callable[[], None],  # the link ended without us asking
        idle_release: float,
        keep_alive: tuple[float, bytes] | None,  # seconds of quiet allowed, and the frame that breaks it
    ) -> None:
        self.hass = hass
        self.address = address
        self.hold = False
        self.idle_release = idle_release
        self.keep_alive = keep_alive
        self._on_frame = on_frame
        self._on_lost = on_lost
        self._client: BleakClient | None = None
        self._users = 0
        self._cancel_release: CALLBACK_TYPE | None = None
        self._written = 0.0
        self._keeper: asyncio.Task[None] | None = None

    @property
    def connected(self) -> bool:
        return self._client is not None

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

    async def _connect(self) -> bool:
        if self._client is not None:
            return False
        started = time.monotonic()
        client = await async_establish_ble_connection(self.hass, self.address, disconnected_callback=self._lost)
        connected = time.monotonic()
        self._client = client
        try:
            await client.start_notify(READ_UUID, partial(self._receive, client))
        except BaseException as err:
            await self._fail(client, err)
            raise
        _LOGGER.debug(
            "%s: connected in %.2fs, subscribed in %.2fs",
            self.address,
            connected - started,
            time.monotonic() - connected,
        )
        if self.hold and self.keep_alive is not None:
            self._keeper = self.hass.async_create_background_task(self._keep(client), "govee keep-alive")
        return True

    async def _keep(self, client: BleakClient) -> None:
        assert self.keep_alive is not None
        quiet, frame = self.keep_alive
        while client is self._client:
            await asyncio.sleep(max(0.0, self._written + quiet - time.monotonic()))
            if client is self._client and time.monotonic() - self._written >= quiet:
                try:
                    await self.write(frame)
                except (BleakError, TimeoutError) as err:  # the write already retired the client
                    _LOGGER.debug("%s: keep-alive failed: %s", self.address, err)

    def _receive(self, client: BleakClient, _sender: Any, data: bytearray) -> None:
        if client is self._client:
            self._on_frame(bytes(data))

    async def write(self, frame: bytes) -> None:
        client = self._client
        if client is None:
            raise BleakError("Not connected")
        try:
            self._written = time.monotonic()
            await client.write_gatt_char(WRITE_UUID, frame, response=False)
        except BaseException as err:
            await self._fail(client, err)
            raise

    async def release(self) -> None:
        """Disconnect because we are done with the link."""
        if self._cancel_release:
            self._cancel_release()
            self._cancel_release = None
        if (client := self._client) is not None:
            self._retire()
            await _disconnect(client)

    def _lost(self, client: BleakClient) -> None:
        if client is self._client:
            self._retire()
            self._on_lost()
            self.hass.async_create_background_task(_disconnect(client), "govee release lost client")

    async def _fail(self, client: BleakClient, err: BaseException) -> None:
        """Every failure retires the client: clear a stale GATT cache, then disconnect."""
        if client is self._client:
            self._retire()
            self._on_lost()
        if is_stale_gatt_error(err):
            await async_clear_gatt_cache(client)
        await _disconnect(client)

    def _retire(self) -> None:
        self._client = None
        if self._keeper is not None and self._keeper is not asyncio.current_task():
            self._keeper.cancel()
        self._keeper = None


async def _disconnect(client: BleakClient) -> None:
    try:
        async with asyncio.timeout(DISCONNECT_TIMEOUT):
            await client.disconnect()
    except Exception as err:  # noqa: BLE001 - a client that cannot disconnect is already gone
        _LOGGER.debug("Disconnect failed: %s", type(err).__name__)
