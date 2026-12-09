"""Advertisement bitfields, characteristic 2b12 markers and v2 AES-GCM framing against fixed vectors."""

import pytest

from custom_components.ha_govee_led_ble.protocol.advertisement import protocol_ids, read_advertisement
from custom_components.ha_govee_led_ble.protocol.encryption import (
    EncryptionError,
    EncryptionReason,
    parse_marker,
)
from custom_components.ha_govee_led_ble.protocol.encryption_v2 import (
    build_v2_request,
    derive_v2_key,
    is_v2_handshake,
    open_frame,
    open_v2_response,
    seal,
)

SKU = b"HRGBI"
MAC = bytes.fromhex("aabbccddeeff")
CLIENT_IV = bytes.fromhex("0001020304050607")
DEVICE_IV = bytes.fromhex("1011121314151617")
NONCE = bytes.fromhex("202122232425262728292a2b")
POWER_ON_FRAME = bytes.fromhex("3301010000000000000000000000000000000033")

EXPECTED_KEY = bytes.fromhex("a9e8e65ff1f18902b5a08d1b3477d65f")
EXPECTED_REQUEST = bytes.fromhex("e71101202122232425262728292a2b106505d286763e042b1c6dbb9cfcaa7ccaf2a37e2307498b24")
EXPECTED_RESPONSE = bytes.fromhex(
    "e71100202122232425262728292a2b7515c296662e143b8131cc013d6d0283811322638db644ce51b30d28b5e35403b6f821"
)
EXPECTED_SEALED_FRAME = bytes.fromhex(
    "00000001dcba67b606f979922c3baa02bdde596c3b8a4994a8139075c7ced7bc27a64430477970b6"
)


def test_advertisement_bitfields_separate_encryption_and_protocol_id() -> None:
    assert read_advertisement({0x8803: bytes.fromhex("ec00030100")}) == (frozenset({(3, 1)}), False)
    assert read_advertisement({0x8843: bytes.fromhex("ec00030100")}) == (frozenset({(3, 1)}), True)
    assert protocol_ids({0x8843: bytes.fromhex("ec00030100")}) == frozenset({(3, 1)})
    assert read_advertisement({0x8840: bytes.fromhex("ec000301")}) == (frozenset(), True)
    assert read_advertisement({0x8800: bytes.fromhex("ec000301")}) == (frozenset(), False)
    assert read_advertisement({0x8843: b"\xec"}) == (frozenset(), False)
    assert read_advertisement({}) == (frozenset(), False)


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        pytest.param(b"", 0, id="empty"),
        pytest.param(b"\x00\x02\x00\x00", 0, id="unrecognised-format"),
        pytest.param(b"\xff\x01\x02", 0, id="legacy-bytes"),
        pytest.param(b"\x01\x00\x00\x00", 0, id="format-1-plaintext"),
        pytest.param(b"\x01\x01\x00\x00", 1, id="format-1-v1"),
        pytest.param(b"\x01\x02\x00\x00", 2, id="format-1-v2"),
        pytest.param(b"\x02\x02\x01\x00\x03\x01", 2, id="format-2-v2"),
    ],
)
def test_parse_marker_reads_versions_and_treats_non_markers_as_plaintext(payload: bytes, expected: int) -> None:
    assert parse_marker(payload) == expected


@pytest.mark.parametrize(
    "payload", [pytest.param(b"\x01", id="short-f1"), pytest.param(b"\x02\x02\x01", id="short-f2")]
)
def test_truncated_markers_are_refused(payload: bytes) -> None:
    with pytest.raises(EncryptionError) as err:
        parse_marker(payload)
    assert err.value.reason is EncryptionReason.INVALID_MARKER


def test_v2_handshake_and_key_derivation_match_fixed_vectors() -> None:
    assert derive_v2_key(SKU, MAC) == EXPECTED_KEY
    assert build_v2_request(CLIENT_IV, nonce=NONCE) == EXPECTED_REQUEST
    assert is_v2_handshake(EXPECTED_RESPONSE) is True
    assert is_v2_handshake(POWER_ON_FRAME) is False
    assert open_v2_response(EXPECTED_RESPONSE) == (DEVICE_IV, EXPECTED_KEY)


@pytest.mark.parametrize(
    ("call_fn", "reason"),
    [
        pytest.param(lambda: build_v2_request(b"short"), EncryptionReason.INVALID_KEY_LENGTH, id="bad-iv-size"),
        pytest.param(
            lambda: build_v2_request(CLIENT_IV, nonce=b"short"),
            EncryptionReason.INVALID_KEY_LENGTH,
            id="bad-nonce-size",
        ),
        pytest.param(lambda: derive_v2_key(b"ABCD", MAC), EncryptionReason.INVALID_KEY_LENGTH, id="bad-sku-size"),
        pytest.param(
            lambda: open_v2_response(b"\xe7\x11\x01" + EXPECTED_RESPONSE[3:]),
            EncryptionReason.INVALID_FRAME,
            id="non-zero-status",
        ),
        pytest.param(
            lambda: open_v2_response(EXPECTED_RESPONSE + b"\x00"),
            EncryptionReason.INVALID_FRAME,
            id="trailing-bytes",
        ),
        pytest.param(
            lambda: open_v2_response(EXPECTED_RESPONSE[:-1] + bytes([EXPECTED_RESPONSE[-1] ^ 0xFF])),
            EncryptionReason.HANDSHAKE_AUTH_FAILED,
            id="bad-tag",
        ),
    ],
)
def test_v2_handshake_rejects_malformed_or_tampered_inputs(call_fn, reason: EncryptionReason) -> None:
    with pytest.raises(EncryptionError) as err:
        call_fn()
    assert err.value.reason is reason


def test_v2_frame_matches_fixed_vector_and_authenticates_counter() -> None:
    assert seal(POWER_ON_FRAME, CLIENT_IV, EXPECTED_KEY, 1) == EXPECTED_SEALED_FRAME
    assert open_frame(EXPECTED_SEALED_FRAME, CLIENT_IV, EXPECTED_KEY) == (1, POWER_ON_FRAME)

    tampered_counter = b"\x00\x00\x00\x02" + EXPECTED_SEALED_FRAME[4:]
    with pytest.raises(EncryptionError) as err:
        open_frame(tampered_counter, CLIENT_IV, EXPECTED_KEY)
    assert err.value.reason is EncryptionReason.FRAME_AUTH_FAILED


@pytest.mark.parametrize(
    ("call_fn", "reason"),
    [
        pytest.param(lambda: seal(b"x", CLIENT_IV, EXPECTED_KEY, 0), EncryptionReason.COUNTER_EXHAUSTED, id="zero"),
        pytest.param(
            lambda: seal(b"x", CLIENT_IV, EXPECTED_KEY, 0x1_0000_0000),
            EncryptionReason.COUNTER_EXHAUSTED,
            id="overflow",
        ),
        pytest.param(lambda: seal(b"x", b"short", EXPECTED_KEY, 1), EncryptionReason.INVALID_KEY_LENGTH, id="bad-iv"),
        pytest.param(
            lambda: open_frame(b"\x00\x00\x00\x01short", CLIENT_IV, EXPECTED_KEY),
            EncryptionReason.INVALID_FRAME,
            id="short",
        ),
        pytest.param(
            lambda: open_frame(b"xx", CLIENT_IV, EXPECTED_KEY),
            EncryptionReason.INVALID_FRAME,
            id="truncated-header",
        ),
    ],
)
def test_v2_frame_rejects_invalid_bounds(call_fn, reason: EncryptionReason) -> None:
    with pytest.raises(EncryptionError) as err:
        call_fn()
    assert err.value.reason is reason
