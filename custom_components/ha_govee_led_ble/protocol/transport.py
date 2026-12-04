"""BLE transport framing shared by commands and effect uploads."""

import math
from collections.abc import Iterator, Sequence

WRITE_UUID = "00010203-0405-0607-0809-0a0b0c0d2b11"
READ_UUID = "00010203-0405-0607-0809-0a0b0c0d2b10"

FRAME_SIZE = 20  # every frame, either way, ends with the XOR of the bytes before it
COMMAND_PREFIX = 0x33  # commands and their acknowledgements
QUERY_PREFIX = 0xAA  # status queries and their replies
A3_PREFIX = 0xA3  # upload frames
A3_FINAL_INDEX = 0xFF  # the index of an upload's last frame
_FRAME_HEAD = 2  # a header, then an opcode, domain or upload index
BODY_SIZE = FRAME_SIZE - _FRAME_HEAD - 1  # what remains before the checksum
_ENVELOPE_MARKER = 0x01
_ENVELOPE_HEAD = 2  # marker and frame count


def xor_checksum(data: bytes | bytearray) -> int:
    checksum = 0
    for part in data:
        checksum ^= part
    return checksum


def _a3_frame(index: int, chunk: bytes) -> bytes:
    packet = bytes([A3_PREFIX, index, *chunk]).ljust(FRAME_SIZE - 1, b"\0")
    return packet + bytes((xor_checksum(packet),))


def fragment_a3(type_byte: int, body: bytes) -> list[bytes]:
    """Fragment one A3 body using the data-frame and terminator rules."""
    data = bytes([type_byte]) + body
    chunk_count = math.ceil((len(data) + _ENVELOPE_HEAD) / BODY_SIZE)
    trailing_terminator = chunk_count == 1
    payload = bytes([_ENVELOPE_MARKER, chunk_count + (1 if trailing_terminator else 0)]) + data
    chunks = [payload[index : index + BODY_SIZE] for index in range(0, len(payload), BODY_SIZE)]
    last = len(chunks) - 1
    packets = [
        _a3_frame(index if trailing_terminator or index != last else A3_FINAL_INDEX, chunk)
        for index, chunk in enumerate(chunks)
    ]
    if trailing_terminator:
        packets.append(_a3_frame(A3_FINAL_INDEX, b""))
    return packets


def uploads(frames: Sequence[bytes]) -> Iterator[tuple[int, bytes]]:
    """Each complete upload in a frame list: the position of its last frame, and its padded Kaitai envelope.
    Frames are already whole and checksummed; this checks only how they join."""
    pending: list[bytes] = []
    for position, frame in enumerate(frames):
        if frame[0] != A3_PREFIX:
            continue
        index = A3_FINAL_INDEX if frame[1] == A3_FINAL_INDEX else len(pending)
        if frame[1] != index:
            raise ValueError(f"upload frame {position} has index {frame[1]}, expected {index}")
        pending.append(frame)
        if index == A3_FINAL_INDEX:
            envelope = b"".join(part[_FRAME_HEAD:-1] for part in pending)
            count = envelope[_ENVELOPE_HEAD - 1]
            if count != len(pending):  # the schema checks the marker; only the count spans frames
                raise ValueError(f"upload ending at frame {position} has a bad envelope")
            yield position, envelope
            pending = []
    if pending:
        raise ValueError("upload has no final frame")
