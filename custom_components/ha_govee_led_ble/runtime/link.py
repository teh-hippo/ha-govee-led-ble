"""One BLE link: a fresh client per connection, notifications, writes, and hold or release."""

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager, suppress
from functools import partial
from itertools import count

from bleak import BleakClient
from bleak.backends.characteristic import BleakGATTCharacteristic
from bleak.exc import BleakCharacteristicNotFoundError, BleakDBusError, BleakError
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.event import async_call_later

from ..models.status import Addresses
from ..protocol.transport import BYTE_INDEX_UPLOAD_PREFIX, ENCRYPTION_UUID
from .ble_connection import (
    DBUS_NO_REPLY,
    DISCONNECT_TIMEOUT,
    async_clear_gatt_cache,
    async_establish_ble_connection,
    is_stale_gatt_error,
)
from .encryption import EncryptionLatch, EncryptionSession, SessionError, SessionReason
from .identity import IdentityChangedError
from .trace import Trace, exception_outcome

_CONNECTIONS = count(1)
GATT_TIMEOUT = 10  # seconds a subscribe or write may take; the reference's 0.8 is too short for a Bluetooth proxy
_RESENDS, _RESEND_INTERVAL = 3, 0.1  # a send our own Bluetooth refuses on a live link: the lamp never saw it


def _confirmed(writer: BleakGATTCharacteristic) -> bool:
    """Ask for confirmation only from a lamp that takes no other kind of write."""
    return "write" in writer.properties and "write-without-response" not in writer.properties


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
        addresses: Addresses,
        handshake_timeout: float,
        latch: EncryptionLatch,
    ) -> None:
        self.hass = hass
        self.address = address
        self.generation = 0
        self.trace = Trace()
        self.hold = False
        self.idle_release = idle_release
        self._addresses = addresses
        self._handshake_timeout = handshake_timeout
        self._on_subscribe = on_subscribe
        self._on_frame = on_frame
        self._on_lost = on_lost
        self.encryption = EncryptionSession(address, latch)
        self._client: BleakClient | None = None
        self._shutdown = False
        self._writer: BleakGATTCharacteristic | None = None
        self._closing: asyncio.Task[None] | None = None
        self._cancel_release: CALLBACK_TYPE | None = None

    @property
    def connected(self) -> bool:
        return self._client is not None

    def write_evidence(self) -> dict[str, bool | int | None]:
        writer = self._writer
        properties = writer.properties if writer is not None else None
        return {
            "write": "write" in properties if properties is not None else None,
            "write_without_response": "write-without-response" in properties if properties is not None else None,
            "response": _confirmed(writer) if writer is not None else None,
            "max_write_without_response_size": writer.max_write_without_response_size if writer is not None else None,
        }

    def observe_advertisement(self, *, encrypted: bool | None) -> None:
        if self.encryption.observe_advertisement(encrypted=encrypted) and (client := self._client) is not None:
            self._lost(client)

    def _ensure_current(self, client: BleakClient) -> None:
        if self._client is not client:
            raise SessionError(SessionReason.SESSION_RESET)

    @asynccontextmanager
    async def session(self) -> AsyncIterator[bool]:
        """Commands serialises sessions. Yield whether this is a new subscription."""
        if self._cancel_release:
            self._cancel_release()
            self._cancel_release = None
        try:
            yield await self._connect()
        finally:
            if not self.hold and self._client is not None:
                self._cancel_release = async_call_later(self.hass, self.idle_release, self._begin_release)

    @callback
    def _begin_release(self, _now: object = None) -> None:
        self._cancel_release = None
        if (client := self._client) is not None:
            self.trace.record(self.generation, "link_release")
            self._retire(client)

    async def _await_closing(self) -> None:
        while (closing := self._closing) is not None and not closing.done():
            await asyncio.shield(closing)
        self._closing = None

    def _retire(self, client: BleakClient, *, clear_cache: bool = False) -> None:
        self._client = None
        self._writer = None
        self.encryption.reset()
        generation = self.generation

        async def _run() -> None:
            if clear_cache:
                await async_clear_gatt_cache(client)
            try:
                async with asyncio.timeout(DISCONNECT_TIMEOUT):
                    await client.disconnect()
            except Exception as err:  # noqa: BLE001 - a client that cannot disconnect is already gone
                self.trace.failure(generation, "disconnect_error", exception_outcome(err), err, stage="disconnect")

        self._closing = self.hass.async_create_background_task(_run(), "govee retire client")

    async def _prepare(self, client: BleakClient) -> BleakGATTCharacteristic:
        service = client.services.get_service(self._addresses.service)
        if service is None or (reader := service.get_characteristic(self._addresses.read)) is None:
            raise BleakCharacteristicNotFoundError(self._addresses.read)
        self._writer = service.get_characteristic(self._addresses.write)
        if self._writer is None:
            raise BleakCharacteristicNotFoundError(self._addresses.write)
        raw_marker = None
        if (marker := service.get_characteristic(ENCRYPTION_UUID)) is not None:
            async with asyncio.timeout(self._handshake_timeout):
                raw_marker = bytes(await client.read_gatt_char(marker))
            self._ensure_current(client)
        self.encryption.select(raw_marker)
        return reader

    def _ensure_open(self) -> None:
        if self._shutdown:
            raise BleakError("Link shut down")

    async def _connect(self) -> bool:
        if self._client is not None:
            return False
        await self._await_closing()
        self._ensure_open()
        stage = "connect"
        self.trace.record(self.generation, "link_start", stage=stage)
        try:
            client = await async_establish_ble_connection(self.hass, self.address, disconnected_callback=self._lost)
        except BaseException as err:
            self.trace.failure(self.generation, "link_error", exception_outcome(err), err, stage=stage)
            raise
        self._client = client
        self.generation = next(_CONNECTIONS)
        if self._shutdown:
            await self.release()
            raise BleakError("Link shut down")
        try:
            stage = "encryption_marker"
            reader = await self._prepare(client)
            stage = "subscribe"
            self._on_subscribe()
            async with asyncio.timeout(GATT_TIMEOUT):
                await client.start_notify(reader, partial(self._receive, client, generation=self.generation))
            self._ensure_current(client)
            if not self.encryption.ready:
                stage = "handshake_setup"
                assert self._writer is not None
                for requests, waiter in self.encryption.handshake(self._writer.max_write_without_response_size):
                    async with asyncio.timeout(self._handshake_timeout):
                        stage = "handshake_write"
                        for request in requests:
                            await self._handshake_write(client, request)
                            self._ensure_current(client)
                        stage = "handshake_reply"
                        await waiter
                    self._ensure_current(client)
                for frame in self.encryption.take_held():
                    self.trace.notification(self.generation, frame)
                    self._on_frame(frame)
        except BaseException as err:
            self.trace.failure(self.generation, "link_error", exception_outcome(err), err, stage=stage)
            await self._fail(client, err)
            raise
        self.trace.record(self.generation, "link_ready")
        return True

    async def _handshake_write(self, client: BleakClient, request: bytes) -> None:
        generation = self.generation
        self.trace.record(generation, "write_start", stage="handshake_write", length=len(request))
        assert self._writer is not None
        await client.write_gatt_char(self._writer, request, response=_confirmed(self._writer))
        self.trace.record(generation, "write_return", stage="handshake_write", length=len(request))

    def _receive(
        self, client: BleakClient, _sender: BleakGATTCharacteristic, data: bytearray, *, generation: int
    ) -> None:
        if client is not self._client or generation != self.generation:
            self.trace.record_event(generation, "stale_callback", length=len(data))
            return
        if (frame := self.encryption.decode(bytes(data))) is not None:
            self.trace.notification(generation, frame)
            self._on_frame(frame)
        else:
            self.trace.record_event(generation, "transport_notification", length=len(data))

    async def write(self, frame: bytes, *, guard: Callable[[], None] | None = None) -> None:
        """`guard` runs before every packet and every resend; refusing before the first packet leaves the link up."""
        client = self._client
        writer = self._writer
        generation = self.generation
        if client is None or writer is None:
            error = BleakError("Not connected")
            self.trace.failure(generation, "write_error", "reset", error)
            raise error
        write = {
            "prefix": frame[0],
            "index": frame[1] if frame[0] == BYTE_INDEX_UPLOAD_PREFIX else None,
            "length": len(frame),
        }
        stage = "encode"
        if guard is not None:
            guard()
        sent = False
        try:
            packets = self.encryption.encode(frame)
            stage = "gatt_write"
            self.trace.record(generation, "write_start", write_stage=stage, **write)
            for packet in packets:
                await self._send_packet(client, writer, packet, guard)
                sent = True
                self._ensure_current(client)
            self.trace.record(generation, "write_return", write_stage=stage, **write)
        except IdentityChangedError as err:
            self.trace.failure(generation, "write_error", exception_outcome(err), err, write_stage=stage, **write)
            if sent:  # half a frame went out
                await self._fail(client, err)
            raise
        except BaseException as err:
            self.trace.failure(generation, "write_error", exception_outcome(err), err, write_stage=stage, **write)
            await self._fail(client, err)
            raise

    async def _send_packet(
        self,
        client: BleakClient,
        writer: BleakGATTCharacteristic,
        packet: bytes,
        guard: Callable[[], None] | None = None,
    ) -> None:
        """Send again, unchanged, what Bluetooth refused while the link stayed up; a send that timed out or lost
        the link may have arrived, so it is never repeated."""
        for attempt in count():
            if guard is not None:
                guard()
            try:
                async with asyncio.timeout(GATT_TIMEOUT):
                    await client.write_gatt_char(writer, packet, response=_confirmed(writer))
                return
            except BleakError as err:
                live = self._client is client and client.is_connected
                unanswered = isinstance(err, BleakDBusError) and err.dbus_error == DBUS_NO_REPLY
                if attempt == _RESENDS or not live or unanswered or is_stale_gatt_error(err):
                    raise
            await asyncio.sleep(_RESEND_INTERVAL)
            self._ensure_current(client)

    async def shutdown(self) -> None:
        """Reject queued sessions and retire even a connection that completes after unload."""
        self._shutdown = True
        await self.release()

    def abandon(self) -> None:
        """Stop using the link at once; it disconnects in the background, and the next session opens a new one."""
        if self._cancel_release:
            self._cancel_release()
        self._begin_release()

    async def release(self) -> None:
        """Disconnect because we are done with the link."""
        self.abandon()
        await self._await_closing()

    def _lost(self, client: BleakClient) -> None:
        if client is self._client:
            self.trace.failure(self.generation, "link_lost", "reset")
            self._retire(client)
            self._on_lost()

    async def _fail(self, client: BleakClient, err: BaseException) -> None:
        stale = is_stale_gatt_error(err)
        if client is self._client:
            self._retire(client, clear_cache=stale)
            self._on_lost()
        elif stale:
            closing = self._closing

            async def _clear() -> None:
                if closing is not None:
                    with suppress(asyncio.CancelledError):
                        await closing
                await async_clear_gatt_cache(client)

            self._closing = self.hass.async_create_background_task(_clear(), "govee clear stale GATT cache")
        await self._await_closing()
