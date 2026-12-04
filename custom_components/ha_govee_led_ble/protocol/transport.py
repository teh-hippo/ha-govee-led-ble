"""BLE transport framing shared by commands and effect uploads."""

import math
from collections.abc import Iterator, Sequence

WRITE_UUID = "00010203-0405-0607-0809-0a0b0c0d2b11"
READ_UUID = "00010203-0405-0607-0809-0a0b0c0d2b10"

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


def fragment_a3(type_byte: int, body: bytes) -> list[bytes]:
    """Fragment one A3 body using the data-frame and terminator rules."""
    data = bytes([type_byte]) + body
    chunk_count = math.ceil((len(data) + 2) / A3_CHUNK_SIZE)
    trailing_terminator = chunk_count == 1
    payload = bytes([0x01, chunk_count + (1 if trailing_terminator else 0)]) + data
    chunks = [payload[index : index + A3_CHUNK_SIZE] for index in range(0, len(payload), A3_CHUNK_SIZE)]
    last = len(chunks) - 1
    packets = [
        _a3_frame(index if trailing_terminator or index != last else 0xFF, chunk) for index, chunk in enumerate(chunks)
    ]
    if trailing_terminator:
        packets.append(_a3_frame(0xFF, b""))
    return packets


def uploads(frames: Sequence[bytes]) -> Iterator[tuple[int, bytes]]:
    """Each complete upload in a frame list: the position of its last frame, and its padded Kaitai envelope.
    Frames are already whole and checksummed; this checks only how they join."""
    pending: list[bytes] = []
    for position, frame in enumerate(frames):
        if frame[0] != A3_PREFIX:
            continue
        index = 0xFF if frame[1] == 0xFF else len(pending)
        if frame[1] != index:
            raise ValueError(f"upload frame {position} has index {frame[1]}, expected {index}")
        pending.append(frame)
        if index == 0xFF:
            envelope = b"".join(part[2:19] for part in pending)
            if envelope[1] != len(pending):  # the schema checks the marker; only the count spans frames
                raise ValueError(f"upload ending at frame {position} has a bad envelope")
            yield position, envelope
            pending = []
    if pending:
        raise ValueError("upload has no final frame")
