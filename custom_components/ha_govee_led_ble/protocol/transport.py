"""BLE transport framing shared by commands and effect uploads."""

import math
from collections.abc import Sequence

LIGHT_SERVICE_UUID = "00010203-0405-0607-0809-0a0b0c0d1910"
WRITE_UUID = "00010203-0405-0607-0809-0a0b0c0d2b11"
READ_UUID = "00010203-0405-0607-0809-0a0b0c0d2b10"
ENCRYPTION_UUID = "00010203-0405-0607-0809-0a0b0c0d2b12"

A3_PREFIX = 0xA3
A3_CHUNK_SIZE = 17


def xor_checksum(data: bytes | bytearray) -> int:
    checksum = 0
    for part in data:
        checksum ^= part
    return checksum


def _a3_frame(index: int, chunk: bytes) -> bytes:
    packet = bytearray([A3_PREFIX, index, *chunk])
    packet = (packet + bytearray(19 - len(packet)))[:19]
    packet.append(xor_checksum(packet))
    return bytes(packet)


def fragment_a3(type_byte: int, body: bytes, *, terminator: bool = False) -> list[bytes]:
    """Fragment one A3 body using the data-frame and terminator rules."""
    data = bytes([type_byte]) + body
    chunk_count = math.ceil((len(data) + 2) / A3_CHUNK_SIZE)
    trailing_terminator = terminator or chunk_count == 1
    payload = bytes([0x01, chunk_count + (1 if trailing_terminator else 0)]) + data
    chunks = [payload[index : index + A3_CHUNK_SIZE] for index in range(0, len(payload), A3_CHUNK_SIZE)]
    last = len(chunks) - 1
    packets = [
        _a3_frame(index if trailing_terminator or index != last else 0xFF, chunk) for index, chunk in enumerate(chunks)
    ]
    if trailing_terminator:
        packets.append(_a3_frame(0xFF, b""))
    return packets


def reassemble_a3(frames: Sequence[bytes]) -> bytes:
    """Validate generated A3 frames and return their padded Kaitai envelope."""
    if not frames:
        raise ValueError("A3 reassembly requires a non-empty frame sequence")

    chunks: list[bytes] = []
    for position, frame in enumerate(frames):
        if not isinstance(frame, bytes) or len(frame) != 20:
            raise ValueError(f"A3 frame {position} must be exactly 20 bytes")
        if frame[0] != A3_PREFIX:
            raise ValueError(f"A3 frame {position} has an invalid prefix")
        if xor_checksum(frame[:19]) != frame[19]:
            raise ValueError(f"A3 frame {position} has an invalid checksum")
        expected_index = 0xFF if position + 1 == len(frames) else position
        if frame[1] != expected_index:
            raise ValueError(f"A3 frame {position} has index {frame[1]}, expected {expected_index}")
        chunks.append(frame[2:19])

    envelope = b"".join(chunks)
    if envelope[0] != 0x01:
        raise ValueError("A3 envelope has an invalid marker")
    if envelope[1] != len(frames):
        raise ValueError(f"A3 envelope declares {envelope[1]} frames, received {len(frames)}")
    return envelope
