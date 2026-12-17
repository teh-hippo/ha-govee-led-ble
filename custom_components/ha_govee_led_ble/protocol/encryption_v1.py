"""BLE v1 (AES-ECB blocks with an RC4 tail) handshake and framing."""

import os
from typing import Any

from cryptography.hazmat.decrepit.ciphers.algorithms import ARC4
from cryptography.hazmat.primitives.ciphers import Cipher as CryptoCipher
from cryptography.hazmat.primitives.ciphers import algorithms, modes
from kaitaistruct import KaitaiStructError

from .encryption import (
    SCHEMA,
    Encryption,
    EncryptionError,
    EncryptionReason,
    EncryptionScheme,
)
from .frame import child, parse_exact, serialize_frame
from .transport import FRAME_SIZE

HandshakeStep = Encryption.V1HandshakeStep
HANDSHAKE_KEY = bytes.fromhex("4d616b696e674c696665536d61727465")
KEY_SIZE: int = SCHEMA.v1_key_size
RANDOM_SIZE: int = SCHEMA.v1_random_size
_BLOCK_SIZE = 16


def v1_transform(data: bytes, key: bytes, *, encrypt: bool) -> bytes:
    """AES-ECB over the whole 16-byte blocks and RC4, keyed afresh, over the rest; the same length either way."""
    if len(key) != KEY_SIZE:
        raise EncryptionError(EncryptionReason.INVALID_KEY_LENGTH)
    boundary = len(data) - len(data) % _BLOCK_SIZE
    aes = CryptoCipher(algorithms.AES(key), modes.ECB())  # noqa: S305 - the lamp's cipher
    blocks = aes.encryptor() if encrypt else aes.decryptor()
    tail = CryptoCipher(ARC4(key), mode=None).encryptor()
    return blocks.update(data[:boundary]) + blocks.finalize() + tail.update(data[boundary:]) + tail.finalize()


def build_v1_request(step: Any, *, random: bytes | None = None) -> bytes:
    random = os.urandom(RANDOM_SIZE) if random is None else random
    if len(random) != RANDOM_SIZE:
        raise EncryptionError(EncryptionReason.INVALID_KEY_LENGTH)
    request = child(Encryption.V1Request, SCHEMA)
    request.magic, request.step, request.random = SCHEMA.v1_handshake_magic, step, random
    return v1_transform(serialize_frame(request), HANDSHAKE_KEY, encrypt=True)


def open_v1_reply(frame: bytes) -> Any:
    """The decrypted reply; the reference checks only its magic and step, so its checksum is not checked."""
    if len(frame) != FRAME_SIZE:
        raise EncryptionError(EncryptionReason.INVALID_FRAME)
    try:
        return parse_exact(Encryption.V1Reply, v1_transform(frame, HANDSHAKE_KEY, encrypt=False), root=SCHEMA)
    except KaitaiStructError, EOFError, ValueError:
        raise EncryptionError(EncryptionReason.INVALID_FRAME) from None


class V1Cipher:
    def __init__(self, *, key: bytes, max_payload: int, confirm_reply: bytes) -> None:
        self._key = key
        self._max_payload = max_payload
        self._confirm_reply: bytes | None = confirm_reply

    def encode_packets(self, plain: bytes) -> tuple[bytes, ...]:
        if len(plain) > self._max_payload:
            raise EncryptionError(EncryptionReason.PAYLOAD_TOO_LARGE)
        return (v1_transform(plain, self._key, encrypt=True),)

    def decode(self, frame: bytes) -> bytes:
        # The lamp may repeat its confirm reply once; the reference drops the next notification when it matches.
        confirm, self._confirm_reply = self._confirm_reply, None
        if frame == confirm:
            raise EncryptionError(EncryptionReason.REPLAYED_FRAME)
        return v1_transform(frame, self._key, encrypt=False)


class V1Handshake:
    def __init__(self, max_payload: int) -> None:
        self._max_payload = max_payload
        self._steps = [HandshakeStep.session_key, HandshakeStep.confirm]
        self._expected: Any = None
        self._key: bytes | None = None
        self._cipher: V1Cipher | None = None

    @property
    def cipher(self) -> V1Cipher:
        assert self._cipher is not None
        return self._cipher

    def requests(self) -> tuple[bytes, ...]:
        if not self._steps:
            return ()
        self._expected = self._steps.pop(0)
        return (build_v1_request(self._expected),)

    def assemble(self, frame: bytes) -> bytes | None:
        if self._expected is None:
            return None
        try:
            return frame if open_v1_reply(frame).step == self._expected else None
        except EncryptionError:
            return None

    def receive(self, reply: bytes) -> None:
        parsed = open_v1_reply(reply)
        if parsed.step != self._expected:
            raise EncryptionError(EncryptionReason.INVALID_FRAME)
        self._expected = None
        if parsed.step == HandshakeStep.session_key:
            self._key = bytes(parsed.body.key)
            return
        assert self._key is not None
        self._cipher = V1Cipher(key=self._key, max_payload=self._max_payload, confirm_reply=reply)


V1_SCHEME: EncryptionScheme = V1Handshake
