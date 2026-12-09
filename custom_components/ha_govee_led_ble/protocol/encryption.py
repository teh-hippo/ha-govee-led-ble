"""Version-agnostic BLE encryption markers and protocol interfaces."""

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from kaitaistruct import KaitaiStructError

from . import load_generated_class
from .frame import parse_exact

Encryption = load_generated_class("encryption", "Encryption")
EncryptionVersion = Encryption.EncryptionVersion
SCHEMA = Encryption()
ATT_WRITE_HEADER = 3


class EncryptionReason(StrEnum):
    INVALID_MARKER = "invalid_marker"
    INVALID_FRAME = "invalid_frame"
    INVALID_KEY_LENGTH = "invalid_key_length"
    HANDSHAKE_AUTH_FAILED = "handshake_authentication_failed"
    FRAME_AUTH_FAILED = "frame_authentication_failed"
    PAYLOAD_TOO_LARGE = "payload_too_large"
    COUNTER_EXHAUSTED = "counter_exhausted"
    REPLAYED_FRAME = "replayed_frame"


class EncryptionError(ValueError):
    def __init__(self, reason: EncryptionReason) -> None:
        super().__init__(reason)
        self.reason = reason


class Cipher(Protocol):
    def encode(self, plain: bytes) -> bytes: ...
    def decode(self, frame: bytes) -> bytes: ...


class Handshake(Protocol):
    @property
    def cipher(self) -> Cipher: ...
    def next_request(self) -> bytes | None: ...
    def accepts(self, frame: bytes) -> bool: ...
    def receive(self, reply: bytes) -> None: ...


@dataclass(frozen=True)
class EncryptionScheme:
    min_mtu: int
    start_handshake: Callable[[int], Handshake]


def parse_marker(data: bytes) -> int:
    """Encryption version declared by characteristic 2b12 (`0` when empty or not a marker format)."""
    if not data:
        return int(EncryptionVersion.plaintext)
    try:
        marker = parse_exact(Encryption.Marker, data, root=SCHEMA)
    except KaitaiStructError, EOFError, ValueError:
        raise EncryptionError(EncryptionReason.INVALID_MARKER) from None
    return int(EncryptionVersion.plaintext) if isinstance(marker.body, bytes) else int(marker.body.version)
