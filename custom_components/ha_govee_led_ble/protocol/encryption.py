"""Version-agnostic BLE encryption markers and protocol interfaces."""

from collections.abc import Callable
from enum import StrEnum
from typing import NamedTuple, Protocol

from kaitaistruct import KaitaiStructError

from . import load_generated_class
from .frame import parse_exact

Encryption = load_generated_class("encryption", "Encryption")
EncryptionVersion = Encryption.EncryptionVersion
MarkerFormat = Encryption.MarkerFormat
SCHEMA = Encryption()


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
    def encode_packets(self, plain: bytes) -> tuple[bytes, ...]: ...
    def decode(self, frame: bytes) -> bytes | None: ...


class Handshake(Protocol):
    @property
    def cipher(self) -> Cipher: ...
    def requests(self) -> tuple[bytes, ...]: ...
    def assemble(self, frame: bytes) -> bytes | None: ...
    def receive(self, reply: bytes) -> None: ...


type EncryptionScheme = Callable[[int], Handshake]


class Marker(NamedTuple):
    """What characteristic 2b12 declares. `flag` is the encryption flag a marker with the protocol ID also sets;
    the reference keeps it with the advertisement's."""

    version: int
    flag: bool | None = None


def parse_marker(data: bytes) -> Marker:
    """An empty or unrecognised marker declares version 0."""
    if not data:
        return Marker(int(EncryptionVersion.plaintext))
    try:
        marker = parse_exact(Encryption.Marker, data, root=SCHEMA)
    except KaitaiStructError, EOFError, ValueError:
        raise EncryptionError(EncryptionReason.INVALID_MARKER) from None
    if isinstance(marker.body, bytes):
        return Marker(int(EncryptionVersion.plaintext))
    version = int(marker.body.version)
    flag = version > int(EncryptionVersion.plaintext) if marker.format == MarkerFormat.with_protocol_id else None
    return Marker(version, flag)
