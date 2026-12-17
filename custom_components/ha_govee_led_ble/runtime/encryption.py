"""Version-agnostic BLE encryption selection, handshake orchestration and session state."""

import asyncio
import logging
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from enum import StrEnum

from bleak.exc import BleakError

from ..protocol.encryption import (
    Cipher,
    EncryptionError,
    EncryptionReason,
    EncryptionScheme,
    EncryptionVersion,
    Handshake,
    Marker,
    parse_marker,
)
from ..protocol.encryption_v1 import V1_SCHEME
from ..protocol.encryption_v2 import V2_SCHEME
from ..protocol.transport import FRAME_SIZE

_LOGGER = logging.getLogger(__name__)
_SCHEMES: Mapping[int, EncryptionScheme] = {int(EncryptionVersion.v1): V1_SCHEME, int(EncryptionVersion.v2): V2_SCHEME}


class SessionReason(StrEnum):
    INVALID_MARKER = "invalid_marker"
    MTU_TOO_SMALL = "mtu_too_small"
    HANDSHAKE_FAILED = "handshake_failed"
    SESSION_NOT_READY = "session_not_ready"
    SESSION_RESET = "session_reset"
    COUNTER_EXHAUSTED = "counter_exhausted"


class SessionError(BleakError):
    def __init__(self, reason: SessionReason, detail: str | None = None) -> None:
        super().__init__(f"{reason}_{detail}" if detail else str(reason))
        self.reason = reason


@dataclass
class EncryptionLatch:
    """The encryption flag the lamp last declared, kept in memory across reconnects, setup retries and reloads."""

    encrypted: bool = False


class EncryptionSession:
    def __init__(self, address: str, latch: EncryptionLatch) -> None:
        self._address = address
        self._latch = latch
        self.ready = False
        self._scheme: EncryptionScheme | None = None
        self._cipher: Cipher | None = None
        self._handshake: Handshake | None = None
        self._waiter: asyncio.Future[bytes] | None = None
        self._held: list[bytes] = []
        self._flag_decided = False

    @property
    def encrypted(self) -> bool:
        return self._cipher is not None

    def observe_advertisement(self, *, encrypted: bool | None) -> bool:
        """Record an advertisement and report whether the session, open or opening on the old flag, must close."""
        if encrypted is None or encrypted == self._latch.encrypted:
            return False
        self._latch.encrypted = encrypted
        return self._flag_decided

    def select(self, marker: bytes | None) -> None:
        """Choose as the reference does: the marker's version when it is 1 or 2, otherwise v1 when the flag is set.

        `marker` is None when the lamp has no marker characteristic."""
        self.reset()
        version, flag = Marker(int(EncryptionVersion.plaintext))
        if marker is not None:
            try:
                version, flag = parse_marker(marker)
            except EncryptionError as err:
                raise SessionError(SessionReason.INVALID_MARKER) from err
        if flag is not None:
            self._latch.encrypted = flag
        self._flag_decided = version not in _SCHEMES and flag is None
        if version not in _SCHEMES:
            version = int(EncryptionVersion.v1 if self._latch.encrypted else EncryptionVersion.plaintext)
        self._scheme = _SCHEMES.get(version)
        self.ready = self._scheme is None

    def handshake(self, max_payload: int) -> Iterator[tuple[tuple[bytes, ...], asyncio.Future[bytes]]]:
        """Write each step's packets and await its pre-armed reply before advancing."""
        if (scheme := self._scheme) is None:
            raise SessionError(SessionReason.SESSION_NOT_READY)
        if max_payload < FRAME_SIZE:
            raise SessionError(SessionReason.MTU_TOO_SMALL)
        self._handshake = handshake = scheme(max_payload)
        while requests := handshake.requests():
            self._held.clear()
            waiter: asyncio.Future[bytes] = asyncio.get_running_loop().create_future()
            self._waiter = waiter
            yield requests, waiter
            if self._waiter is not waiter:
                raise SessionError(SessionReason.SESSION_RESET)
            self._waiter = None
            try:
                handshake.receive(waiter.result())
            except EncryptionError as err:
                self.reset()
                raise SessionError(SessionReason.HANDSHAKE_FAILED, str(err.reason)) from err
        self._cipher = handshake.cipher
        self._handshake = None
        self.ready = True

    def take_held(self) -> list[bytes]:
        """Notifications that followed the final reply before the cipher was ready, decoded in arrival order."""
        held, self._held = self._held, []
        return [frame for raw in held if (frame := self.decode(raw)) is not None]

    def encode(self, packet: bytes) -> tuple[bytes, ...]:
        if not self.ready:
            raise SessionError(SessionReason.SESSION_NOT_READY)
        if (cipher := self._cipher) is None:
            return (packet,)
        try:
            return cipher.encode_packets(packet)
        except EncryptionError as err:
            reason = (
                SessionReason.MTU_TOO_SMALL
                if err.reason is EncryptionReason.PAYLOAD_TOO_LARGE
                else SessionReason.COUNTER_EXHAUSTED
            )
            raise SessionError(reason) from err

    def decode(self, frame: bytes) -> bytes | None:
        if not self.ready:
            if self._waiter is not None and self._waiter.done():
                self._held.append(frame)
                return None
            if self._handshake is not None and self._waiter is not None:
                try:
                    reply = self._handshake.assemble(frame)
                except EncryptionError as err:
                    error = SessionError(SessionReason.HANDSHAKE_FAILED, str(err.reason))
                    error.__cause__ = err
                    self._waiter.set_exception(error)
                else:
                    if reply is not None:
                        self._waiter.set_result(reply)
            return None
        if (cipher := self._cipher) is None:
            return frame
        try:
            return cipher.decode(frame)
        except EncryptionError as err:
            _LOGGER.debug("%s: dropped encrypted notification (%s)", self._address, err.reason)
            return None

    def reset(self) -> None:
        if self._waiter is not None:
            if not self._waiter.done():
                self._waiter.set_exception(SessionError(SessionReason.SESSION_RESET))
            if not self._waiter.cancelled():
                self._waiter.exception()
        self.ready = False
        self._scheme = None
        self._cipher = None
        self._handshake = None
        self._waiter = None
        self._held = []
        self._flag_decided = False
