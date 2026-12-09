"""Version-agnostic BLE encryption selection, handshake orchestration and session state."""

import asyncio
import logging
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from bleak.exc import BleakCharacteristicNotFoundError, BleakError

from ..protocol.encryption import (
    ATT_WRITE_HEADER,
    Cipher,
    EncryptionError,
    EncryptionReason,
    EncryptionScheme,
    EncryptionVersion,
    Handshake,
    parse_marker,
)
from ..protocol.encryption_v2 import V2_SCHEME
from ..protocol.transport import ENCRYPTION_UUID

_LOGGER = logging.getLogger(__name__)
_SCHEMES: Mapping[int, EncryptionScheme] = {int(EncryptionVersion.v2): V2_SCHEME}


class SessionReason(StrEnum):
    MARKER_MISSING = "encryption_marker_missing"
    MARKER_DISAGREES = "encryption_marker_disagrees"
    INVALID_MARKER = "invalid_marker"
    UNSUPPORTED_VERSION = "unsupported_encryption_version"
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
    """Per-device facts retained in memory across reconnects, setup retries and reloads."""

    min_version: int = 0
    marker_unresolved: bool = False


class EncryptionSession:
    def __init__(self, address: str, latch: EncryptionLatch) -> None:
        self._address = address
        self._latch = latch
        self.ready = False
        self._scheme: EncryptionScheme | None = None
        self._cipher: Cipher | None = None
        self._handshake: Handshake | None = None
        self._waiter: asyncio.Future[bytes] | None = None

    @property
    def encrypted(self) -> bool:
        return self._cipher is not None

    @property
    def min_mtu(self) -> int:
        return 0 if self._scheme is None else self._scheme.min_mtu

    def observe_advertisement(self, *, encrypted: bool) -> bool:
        """Record an advertisement and report whether an open plaintext session must close."""
        if not encrypted:
            return False
        self._latch.min_version = max(self._latch.min_version, int(EncryptionVersion.v1))
        return self.ready and not self.encrypted

    def mark_reading(self) -> None:
        self.reset()
        self._latch.marker_unresolved = True

    def select_absent(self) -> None:
        self.reset()
        if self._latch.marker_unresolved or self._latch.min_version > int(EncryptionVersion.plaintext):
            raise SessionError(SessionReason.MARKER_MISSING) from BleakCharacteristicNotFoundError(ENCRYPTION_UUID)
        self.ready = True

    def select_marker(self, data: bytes) -> None:
        self.reset()
        try:
            version = parse_marker(data)
        except EncryptionError as err:
            raise SessionError(SessionReason.INVALID_MARKER) from err
        if version < self._latch.min_version:
            raise SessionError(SessionReason.MARKER_DISAGREES)
        self._latch.marker_unresolved = False
        self._latch.min_version = version
        if version == int(EncryptionVersion.plaintext):
            self.ready = True
            return
        self._select_version(version)

    def _select_version(self, version: int) -> None:
        if (scheme := _SCHEMES.get(version)) is None:
            raise SessionError(SessionReason.UNSUPPORTED_VERSION, str(version))
        self._scheme = scheme

    def begin_handshake(self, mtu: int) -> None:
        if (scheme := self._scheme) is None:
            raise SessionError(SessionReason.SESSION_NOT_READY)
        if mtu < scheme.min_mtu:
            raise SessionError(SessionReason.MTU_TOO_SMALL)
        self._handshake = scheme.start_handshake(max(mtu - ATT_WRITE_HEADER, 0))

    def next_handshake_step(self) -> tuple[bytes, asyncio.Future[bytes]] | None:
        if (handshake := self._handshake) is None:
            raise SessionError(SessionReason.SESSION_RESET)
        if (request := handshake.next_request()) is None:
            self._cipher = handshake.cipher
            self._handshake = None
            self._waiter = None
            self.ready = True
            return None
        waiter: asyncio.Future[bytes] = asyncio.get_running_loop().create_future()
        self._waiter = waiter
        return request, waiter

    def receive_handshake_reply(self, waiter: asyncio.Future[bytes], reply: bytes) -> None:
        if self._waiter is not waiter or (handshake := self._handshake) is None:
            raise SessionError(SessionReason.SESSION_RESET)
        self._waiter = None
        try:
            handshake.receive(reply)
        except EncryptionError as err:
            self.reset()
            raise SessionError(SessionReason.HANDSHAKE_FAILED, str(err.reason)) from err

    def encode(self, packet: bytes) -> bytes:
        if not self.ready:
            raise SessionError(SessionReason.SESSION_NOT_READY)
        if (cipher := self._cipher) is None:
            return packet
        try:
            return cipher.encode(packet)
        except EncryptionError as err:
            reason = (
                SessionReason.MTU_TOO_SMALL
                if err.reason is EncryptionReason.PAYLOAD_TOO_LARGE
                else SessionReason.COUNTER_EXHAUSTED
            )
            raise SessionError(reason) from err

    def decode(self, frame: bytes) -> bytes | None:
        if not self.ready:
            if (
                self._handshake is not None
                and self._waiter is not None
                and not self._waiter.done()
                and self._handshake.accepts(frame)
            ):
                self._waiter.set_result(frame)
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
