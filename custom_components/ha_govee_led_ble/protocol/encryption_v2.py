"""BLE v2 (AES-GCM) handshake, key derivation and counter-authenticated framing."""

import os
from typing import Any, Self

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers import Cipher as CryptoCipher
from cryptography.hazmat.primitives.ciphers import algorithms, modes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from kaitaistruct import KaitaiStructError

from .encryption import (
    ATT_WRITE_HEADER,
    SCHEMA,
    Encryption,
    EncryptionError,
    EncryptionReason,
    EncryptionScheme,
)
from .frame import child, parse_exact, serialize

HANDSHAKE_MAGIC: bytes = SCHEMA.v2_handshake_magic
HandshakeKind = Encryption.V2HandshakeKind
HANDSHAKE_KEY = bytes.fromhex("fc03783c7c42cb83e202a1643648aff6")
_DEVICE_KEY = bytes.fromhex("ae028b630bae6ecc4bff1b249e22f955")
IV_KEY_SIZE: int = SCHEMA.v2_iv_key_size
NONCE_SIZE: int = SCHEMA.v2_nonce_size
TAG_SIZE: int = SCHEMA.v2_tag_size
KEY_SIZE = len(_DEVICE_KEY)
COUNTER_SIZE: int = SCHEMA.v2_counter_size
SKU_SIZE: int = SCHEMA.v2_sku_size
MAC_SIZE: int = SCHEMA.v2_mac_size
REQUEST_HEADER_SIZE = len(HANDSHAKE_MAGIC) + 1 + NONCE_SIZE + 1
RESPONSE_HEADER_SIZE = len(HANDSHAKE_MAGIC) + 1 + NONCE_SIZE
IDENTITY_SIZE = IV_KEY_SIZE + SKU_SIZE + MAC_SIZE
RESPONSE_SIZE = RESPONSE_HEADER_SIZE + IDENTITY_SIZE + TAG_SIZE
FRAME_OVERHEAD = COUNTER_SIZE + TAG_SIZE
MIN_MTU = RESPONSE_SIZE + ATT_WRITE_HEADER
_MAX_COUNTER = (1 << (COUNTER_SIZE * 8)) - 1
# The reference starts v2 outbound counters at 1 on each handshake.
_INITIAL_OUTBOUND_COUNTER = 1


def is_v2_handshake(data: bytes) -> bool:
    try:
        parse_exact(Encryption.V2HandshakePrefix, data, root=SCHEMA)
    except KaitaiStructError, EOFError, ValueError:
        return False
    return True


def derive_v2_key(sku: bytes, mac_wire_order: bytes) -> bytes:
    if len(sku) != SKU_SIZE or len(mac_wire_order) != MAC_SIZE:
        raise EncryptionError(EncryptionReason.INVALID_KEY_LENGTH)
    material = (sku + mac_wire_order).ljust(KEY_SIZE, b"\0")
    encryptor = CryptoCipher(algorithms.AES(_DEVICE_KEY), modes.ECB()).encryptor()  # noqa: S305 - protocol key derivation
    return encryptor.update(material) + encryptor.finalize()


def build_v2_request(client_iv: bytes, *, nonce: bytes | None = None) -> bytes:
    if len(client_iv) != IV_KEY_SIZE:
        raise EncryptionError(EncryptionReason.INVALID_KEY_LENGTH)
    nonce = os.urandom(NONCE_SIZE) if nonce is None else nonce
    if len(nonce) != NONCE_SIZE:
        raise EncryptionError(EncryptionReason.INVALID_KEY_LENGTH)
    root = child(Encryption.V2Request, SCHEMA)
    header = child(Encryption.V2RequestHeader, root)
    header.magic, header.kind, header.nonce, header.tag_length = (
        HANDSHAKE_MAGIC,
        HandshakeKind.request,
        nonce,
        TAG_SIZE,
    )
    aad = serialize(header, REQUEST_HEADER_SIZE)
    root.header = header
    root.sealed = AESGCM(HANDSHAKE_KEY).encrypt(nonce, client_iv, aad)
    return serialize(root, REQUEST_HEADER_SIZE + IV_KEY_SIZE + header.tag_length)


def open_v2_response(frame: bytes) -> tuple[bytes, bytes]:
    response = _parse_frame(Encryption.V2Response, frame)
    aad = serialize(response.header, RESPONSE_HEADER_SIZE)
    try:
        plain = AESGCM(HANDSHAKE_KEY).decrypt(response.header.nonce, response.sealed, aad)
    except InvalidTag, ValueError:
        raise EncryptionError(EncryptionReason.HANDSHAKE_AUTH_FAILED) from None
    identity = _parse_frame(Encryption.V2Identity, plain)
    return bytes(identity.iv_key), derive_v2_key(bytes(identity.sku), bytes(identity.mac_wire_order))


def seal(plain: bytes, iv_key: bytes, key: bytes, counter: int) -> bytes:
    if not 1 <= counter <= _MAX_COUNTER:
        raise EncryptionError(EncryptionReason.COUNTER_EXHAUSTED)
    if len(iv_key) != IV_KEY_SIZE or len(key) != KEY_SIZE:
        raise EncryptionError(EncryptionReason.INVALID_KEY_LENGTH)
    root = child(Encryption.V2Frame, SCHEMA)
    header = child(Encryption.V2Counter, root)
    header.value = counter
    aad = serialize(header, COUNTER_SIZE)
    root.counter = header
    root.sealed = AESGCM(key).encrypt(iv_key + aad, plain, aad)
    return serialize(root, COUNTER_SIZE + len(root.sealed))


def open_frame(frame: bytes, iv_key: bytes, key: bytes) -> tuple[int, bytes]:
    encoded = _parse_frame(Encryption.V2Frame, frame)
    if len(encoded.sealed) < TAG_SIZE or len(iv_key) != IV_KEY_SIZE or len(key) != KEY_SIZE:
        raise EncryptionError(EncryptionReason.INVALID_FRAME)
    aad = serialize(encoded.counter, COUNTER_SIZE)
    try:
        plain = AESGCM(key).decrypt(iv_key + aad, encoded.sealed, aad)
    except InvalidTag, ValueError:
        raise EncryptionError(EncryptionReason.FRAME_AUTH_FAILED) from None
    return int(encoded.counter.value), plain


def _parse_frame(struct_type: Any, data: bytes) -> Any:
    try:
        return parse_exact(struct_type, data, root=SCHEMA)
    except KaitaiStructError, EOFError, ValueError:
        raise EncryptionError(EncryptionReason.INVALID_FRAME) from None


class V2Cipher:
    def __init__(self, *, client_iv: bytes, device_iv: bytes, key: bytes, max_payload: int) -> None:
        self._client_iv = client_iv
        self._device_iv = device_iv
        self._key = key
        self._max_payload = max_payload
        self._out_counter = _INITIAL_OUTBOUND_COUNTER
        self._in_counter = 0

    def encode(self, plain: bytes) -> bytes:
        if len(plain) + FRAME_OVERHEAD > self._max_payload:
            raise EncryptionError(EncryptionReason.PAYLOAD_TOO_LARGE)
        frame = seal(plain, self._client_iv, self._key, self._out_counter)
        self._out_counter += 1
        return frame

    def decode(self, frame: bytes) -> bytes:
        counter, plain = open_frame(frame, self._device_iv, self._key)
        if counter <= self._in_counter:
            raise EncryptionError(EncryptionReason.REPLAYED_FRAME)
        self._in_counter = counter
        return plain


class V2Handshake:
    def __init__(self, client_iv: bytes, max_payload: int) -> None:
        self._client_iv = client_iv
        self._max_payload = max_payload
        self._request: bytes | None = build_v2_request(client_iv)
        self._cipher: V2Cipher | None = None

    @classmethod
    def start(cls, max_payload: int) -> Self:
        return cls(os.urandom(IV_KEY_SIZE), max_payload)

    @property
    def cipher(self) -> V2Cipher:
        assert self._cipher is not None
        return self._cipher

    def next_request(self) -> bytes | None:
        request, self._request = self._request, None
        return request

    def accepts(self, frame: bytes) -> bool:
        return self._cipher is None and is_v2_handshake(frame)

    def receive(self, reply: bytes) -> None:
        device_iv, key = open_v2_response(reply)
        self._cipher = V2Cipher(
            client_iv=self._client_iv,
            device_iv=device_iv,
            key=key,
            max_payload=self._max_payload,
        )


V2_SCHEME = EncryptionScheme(min_mtu=MIN_MTU, start_handshake=V2Handshake.start)
