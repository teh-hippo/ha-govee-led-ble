"""BLE v2 (AES-GCM) handshake, key derivation and counter-authenticated framing."""

import os
from typing import Any, Self

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers import Cipher as CryptoCipher
from cryptography.hazmat.primitives.ciphers import algorithms, modes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from kaitaistruct import KaitaiStructError

from .encryption import (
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
_SPLIT_TAG: int = SCHEMA.v2_split_tag_size
_CHUNK: int = SCHEMA.v2_split_chunk_size
_SPLIT_HANDSHAKE: bytes = SCHEMA.v2_split_handshake_magic
_SPLIT_DATA: bytes = SCHEMA.v2_split_data_magic
_FINAL = bytes((SCHEMA.v2_split_final,))
KEY_SIZE = len(_DEVICE_KEY)
COUNTER_SIZE: int = SCHEMA.v2_counter_size
SKU_SIZE: int = SCHEMA.v2_sku_size
MAC_SIZE: int = SCHEMA.v2_mac_size
REQUEST_HEADER_SIZE = len(HANDSHAKE_MAGIC) + 1 + NONCE_SIZE + 1
RESPONSE_HEADER_SIZE = len(HANDSHAKE_MAGIC) + 1 + NONCE_SIZE
IDENTITY_SIZE = IV_KEY_SIZE + SKU_SIZE + MAC_SIZE
RESPONSE_SIZE = RESPONSE_HEADER_SIZE + IDENTITY_SIZE + TAG_SIZE
FRAME_OVERHEAD = COUNTER_SIZE + TAG_SIZE
_SPLIT_RESPONSE_HEADER = RESPONSE_HEADER_SIZE + 1
_SPLIT_REQUEST_HEADER = REQUEST_HEADER_SIZE + 1
_SPLIT_RESPONSE_SIZE = _SPLIT_RESPONSE_HEADER + IDENTITY_SIZE + _SPLIT_TAG
_SPLIT_DATA_HEADER = len(_SPLIT_DATA) + 1 + COUNTER_SIZE
_SPLIT_DATA_SIZE = _SPLIT_DATA_HEADER + _CHUNK + _SPLIT_TAG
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
    return _identity(plain)


def _identity(plain: bytes) -> tuple[bytes, bytes]:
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


def _seal_split(key: bytes, nonce: bytes, plain: bytes, aad: bytes) -> bytes:
    return AESGCM(key).encrypt(nonce, plain, aad)[: len(plain) + _SPLIT_TAG]


def _open_split(key: bytes, nonce: bytes, sealed: bytes, aad: bytes, reason: EncryptionReason) -> bytes:
    try:
        decryptor = CryptoCipher(
            algorithms.AES(key), modes.GCM(nonce, sealed[-_SPLIT_TAG:], min_tag_length=_SPLIT_TAG)
        ).decryptor()
        decryptor.authenticate_additional_data(aad)
        return decryptor.update(sealed[:-_SPLIT_TAG]) + decryptor.finalize()
    except InvalidTag, ValueError:
        raise EncryptionError(reason) from None


def _split(frame: bytes) -> tuple[bytes, bytes]:
    return frame[:_CHUNK], _FINAL + frame[_CHUNK:]


class _SplitAssembly:
    def __init__(self, prefix: bytes, size: int) -> None:
        self._prefix = prefix
        self._size = size
        self._count = (size + _CHUNK - 1) // _CHUNK
        self._pending = b""
        self._next = 2

    def clear(self) -> None:
        self._pending = b""

    def feed(self, frame: bytes) -> bytes | None:
        pending, self._pending = self._pending, b""
        index, self._next = self._next, 2
        if frame.startswith(self._prefix[:2]):
            if pending and self._prefix != _SPLIT_DATA:
                raise EncryptionError(EncryptionReason.INVALID_FRAME)
            if len(frame) == _CHUNK and frame.startswith(self._prefix + bytes((self._count,))):
                self._pending = frame
                return None
        elif not pending and self._prefix != _SPLIT_DATA:
            return None
        elif pending and 1 < len(frame) <= _CHUNK + 1:
            assembled = pending + frame[1:]
            if index == self._count and frame.startswith(_FINAL) and len(assembled) == self._size:
                if self._prefix == _SPLIT_DATA:
                    # A delayed trailer may belong to the previous header.  Consume only after authentication.
                    self._pending = pending
                return assembled
            if index < self._count and frame[0] == index and len(assembled) < self._size:
                self._pending = assembled
                self._next = index + 1
                return None
        raise EncryptionError(EncryptionReason.INVALID_FRAME)


class V2Cipher:
    def __init__(self, *, client_iv: bytes, device_iv: bytes, key: bytes, max_payload: int) -> None:
        self._client_iv = client_iv
        self._device_iv = device_iv
        self._key = key
        self._max_payload = max_payload
        self._out_counter = _INITIAL_OUTBOUND_COUNTER
        self._in_counter = 0
        self._assembly = (
            _SplitAssembly(_SPLIT_DATA, _SPLIT_DATA_SIZE) if _CHUNK <= max_payload < RESPONSE_SIZE else None
        )

    def encode_packets(self, plain: bytes) -> tuple[bytes, ...]:
        if self._assembly is None:
            if len(plain) + FRAME_OVERHEAD > self._max_payload:
                raise EncryptionError(EncryptionReason.PAYLOAD_TOO_LARGE)
            frame = seal(plain, self._client_iv, self._key, self._out_counter)
            self._out_counter += 1
            return (frame,)
        if len(plain) != _CHUNK:
            raise EncryptionError(EncryptionReason.INVALID_FRAME)
        if not 1 <= self._out_counter <= _MAX_COUNTER:
            raise EncryptionError(EncryptionReason.COUNTER_EXHAUSTED)
        if len(self._client_iv) != IV_KEY_SIZE or len(self._key) != KEY_SIZE:
            raise EncryptionError(EncryptionReason.INVALID_KEY_LENGTH)
        counter = self._out_counter.to_bytes(COUNTER_SIZE, "big")
        header = child(Encryption.V2SplitDataHeader, SCHEMA)
        header.magic, header.count = _SPLIT_DATA, 2
        header.counter = child(Encryption.V2Counter, header)
        header.counter.value = self._out_counter
        aad = serialize(header, _SPLIT_DATA_HEADER)
        frame = aad + _seal_split(self._key, self._client_iv + counter, plain, aad)
        self._out_counter += 1
        return _split(frame)

    def decode(self, frame: bytes) -> bytes | None:
        if self._assembly is None:
            counter, plain = open_frame(frame, self._device_iv, self._key)
        else:
            assembled = self._assembly.feed(frame)
            if assembled is None:
                return None
            aad = assembled[:_SPLIT_DATA_HEADER]
            wire_counter = aad[-COUNTER_SIZE:]
            counter = int.from_bytes(wire_counter, "big")
            plain = _open_split(
                self._key,
                self._device_iv + wire_counter,
                assembled[_SPLIT_DATA_HEADER:],
                aad,
                EncryptionReason.FRAME_AUTH_FAILED,
            )
            self._assembly.clear()
        if counter <= self._in_counter:
            raise EncryptionError(EncryptionReason.REPLAYED_FRAME)
        self._in_counter = counter
        return plain


class V2Handshake:
    def __init__(self, client_iv: bytes, max_payload: int) -> None:
        self._client_iv = client_iv
        self._max_payload = max_payload
        if max_payload < _CHUNK:
            raise EncryptionError(EncryptionReason.PAYLOAD_TOO_LARGE)
        self._assembly = None
        if max_payload < RESPONSE_SIZE:
            if len(client_iv) != IV_KEY_SIZE:
                raise EncryptionError(EncryptionReason.INVALID_KEY_LENGTH)
            nonce = os.urandom(NONCE_SIZE)
            header = child(Encryption.V2SplitHandshakeHeader, SCHEMA, int(HandshakeKind.request))
            header.magic, header.kind, header.count = _SPLIT_HANDSHAKE, int(HandshakeKind.request), 2
            header.nonce, header.tag_length = nonce, _SPLIT_TAG
            aad = serialize(header, _SPLIT_REQUEST_HEADER)
            self._requests: tuple[bytes, ...] = _split(aad + _seal_split(HANDSHAKE_KEY, nonce, client_iv, aad))
            self._assembly = _SplitAssembly(_SPLIT_HANDSHAKE + b"\x00", _SPLIT_RESPONSE_SIZE)
        else:
            self._requests = (build_v2_request(client_iv),)
        self._cipher: V2Cipher | None = None

    @classmethod
    def start(cls, max_payload: int) -> Self:
        return cls(os.urandom(IV_KEY_SIZE), max_payload)

    @property
    def cipher(self) -> V2Cipher:
        assert self._cipher is not None
        return self._cipher

    def requests(self) -> tuple[bytes, ...]:
        """Consume the request and return its ordered BLE writes."""
        requests, self._requests = self._requests, ()
        return requests

    def assemble(self, frame: bytes) -> bytes | None:
        """Return a complete matching reply envelope for authentication by receive()."""
        if self._cipher is not None:
            return None
        if self._assembly is not None:
            return self._assembly.feed(frame)
        return frame if is_v2_handshake(frame) else None

    def receive(self, reply: bytes) -> None:
        if self._assembly is None:
            device_iv, key = open_v2_response(reply)
        else:
            aad = reply[:_SPLIT_RESPONSE_HEADER]
            if len(reply) != _SPLIT_RESPONSE_SIZE or not aad.startswith(_SPLIT_HANDSHAKE + b"\x00\x03"):
                raise EncryptionError(EncryptionReason.INVALID_FRAME)
            plain = _open_split(
                HANDSHAKE_KEY,
                aad[-NONCE_SIZE:],
                reply[_SPLIT_RESPONSE_HEADER:],
                aad,
                EncryptionReason.HANDSHAKE_AUTH_FAILED,
            )
            device_iv, key = _identity(plain)
        self._cipher = V2Cipher(
            client_iv=self._client_iv,
            device_iv=device_iv,
            key=key,
            max_payload=self._max_payload,
        )


V2_SCHEME: EncryptionScheme = V2Handshake.start
