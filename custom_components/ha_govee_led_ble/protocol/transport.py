"""BLE transport framing shared by commands and effect uploads."""

import math
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from enum import StrEnum

LIGHT_SERVICE_UUID = "00010203-0405-0607-0809-0a0b0c0d1910"
WRITE_UUID = "00010203-0405-0607-0809-0a0b0c0d2b11"
READ_UUID = "00010203-0405-0607-0809-0a0b0c0d2b10"
ENCRYPTION_UUID = "00010203-0405-0607-0809-0a0b0c0d2b12"

FRAME_SIZE = 20  # every frame, either way, ends with the XOR of the bytes before it
COMMAND_PREFIX = 0x33  # commands and their acknowledgements
QUERY_PREFIX = 0xAA  # status queries and their replies
BULK_PREFIX = 0xAC
_BULK_FIRST_SIZE = 12
_BULK_NEXT_SIZE = 17
_BULK_MAX_FRAMES = 256
REPORT_PREFIX = 0xEE  # changes the lamp reports unasked
A3_PREFIX = 0xA3  # upload frames
A4_PREFIX = 0xA4  # uploads with sixteen-bit indices and short final frames
A4_FINAL_INDEX = 0xFFFF
A4_MIN_FRAME_SIZE = 4  # protocol, sixteen-bit index and checksum
_A4_HEAD = 3  # protocol and a sixteen-bit index
_A4_ENVELOPE_HEAD = 4  # marker, sixteen-bit count, subtype
A3_FINAL_INDEX = 0xFF  # the index of an upload's last frame
A1_PREFIX = 0xA1  # upload frames in the early command language
A1_UPLOAD = 0x02  # the command every A1 upload frame carries
_A1_HEAD = 3  # A1, its command and a frame index
_A1_CHUNK = FRAME_SIZE - _A1_HEAD - 1
_FRAME_HEAD = 2  # a header, then an opcode, domain or upload index
BODY_SIZE = FRAME_SIZE - _FRAME_HEAD - 1  # what remains before the checksum
_ENVELOPE_MARKER = 0x01
_ENVELOPE_HEAD = 2  # marker and frame count


class Transfer(StrEnum):
    """How an upload's frames travel."""

    A3 = "a3"  # A3 frames carrying an indexed envelope: scenes, music bodies and most effects
    A4 = "a4"  # sixteen-bit indexed uploads, with an unpadded final frame
    A1 = "a1"  # A1 frames carrying one body for a slot, in the early command language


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


def _a1_frame(index: int, chunk: bytes = b"") -> bytes:
    packet = bytes([A1_PREFIX, A1_UPLOAD, index, *chunk]).ljust(FRAME_SIZE - 1, b"\0")
    return packet + bytes((xor_checksum(packet),))


def fragment_a1(body: bytes) -> list[bytes]:
    """Frame an A1 upload: the data-frame count, the body in data frames counted from 1, then the end frame."""
    chunks = [body[index : index + _A1_CHUNK] for index in range(0, len(body), _A1_CHUNK)]
    data = [_a1_frame(index, chunk) for index, chunk in enumerate(chunks, 1)]
    return [_a1_frame(0, bytes([len(chunks)])), *data, _a1_frame(A3_FINAL_INDEX)]


def a1_uploads(frames: Sequence[bytes]) -> Iterator[tuple[int, bytes]]:
    """Each complete A1 upload in a frame list: the position of its end frame, and its padded body."""
    data: list[bytes] | None = None
    count = 0
    for position, frame in enumerate(frames):
        if frame[0] != A1_PREFIX:
            continue
        index = frame[2]
        if data is None:
            if index != 0:
                raise ValueError(f"upload frame {position} has index {index}, expected 0")
            data, count = [], frame[_A1_HEAD]
        elif index == A3_FINAL_INDEX:
            if len(data) != count:
                raise ValueError(f"upload ending at frame {position} has {len(data)} data frames, not {count}")
            yield position, b"".join(data)
            data = None
        elif index != len(data) + 1:
            raise ValueError(f"upload frame {position} has index {index}, expected {len(data) + 1}")
        else:
            data.append(frame[_A1_HEAD:-1])
    if data is not None:
        raise ValueError("upload has no final frame")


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


def fragment_a4(type_byte: int, body: bytes) -> list[bytes]:
    """Frame an A4 upload at the minimum supported packet size."""
    first_size = FRAME_SIZE - _A4_HEAD - _A4_ENVELOPE_HEAD - 1
    chunk_size = FRAME_SIZE - _A4_HEAD - 1
    tail = [body[i : i + chunk_size] for i in range(first_size, len(body), chunk_size)] or [b""]
    count = len(tail) + 1
    if count > A4_FINAL_INDEX:
        raise ValueError("A4 upload has too many frames")
    first = bytes([_ENVELOPE_MARKER]) + count.to_bytes(2, "little") + bytes([type_byte]) + body[:first_size]
    chunks = [(0, first), *((i, chunk) for i, chunk in enumerate(tail[:-1], 1)), (A4_FINAL_INDEX, tail[-1])]
    packets = [bytes([A4_PREFIX]) + index.to_bytes(2, "little") + chunk for index, chunk in chunks]
    return [packet + bytes([xor_checksum(packet)]) for packet in packets]


def a4_uploads(frames: Sequence[bytes]) -> Iterator[tuple[int, bytes]]:
    """Complete A4 envelopes, without transport padding; reject missing, reordered or miscounted frames."""
    pending: list[bytes] = []
    for position, frame in enumerate(frames):
        if frame[0] != A4_PREFIX:
            continue
        index = int.from_bytes(frame[1:_A4_HEAD], "little")
        if index != A4_FINAL_INDEX and index != len(pending):
            raise ValueError(f"upload frame {position} has index {index}, expected {len(pending)}")
        if index == A4_FINAL_INDEX and not pending:
            raise ValueError("A4 upload has no start frame")
        pending.append(frame)
        if index == A4_FINAL_INDEX:
            envelope = b"".join(part[_A4_HEAD:-1] for part in pending)
            if int.from_bytes(envelope[1:3], "little") != len(pending):
                raise ValueError("A4 upload has a bad envelope frame count")
            yield position, envelope
            pending = []
        elif len(frame) != FRAME_SIZE and len(pending) > 1:
            raise ValueError("A4 continuation frame is short")
    if pending:
        raise ValueError("A4 upload has no final frame")


@dataclass
class BulkAssembly:
    """One bounded response to the question being asked; a new start, a broken sequence or the end of the wait
    discards the partial response, so a late piece never answers a later question."""

    chunks: list[bytes] = field(default_factory=list)
    count: int = 0
    final_size: int = 0
    asking: bool = True  # pieces count only while their question is outstanding

    def reset(self) -> None:
        self.chunks.clear()
        self.count = self.final_size = 0

    def ask(self, asking: bool) -> None:
        self.reset()
        self.asking = asking

    def accept(self, index: int, payload: bytes, count: int = 0, final_size: int = 0) -> bytes | None:
        if not self.asking:
            return None  # a late piece of a question we stopped waiting for
        if index == 0:
            self.reset()
            if not 1 <= count <= _BULK_MAX_FRAMES or not 0 <= final_size <= (
                _BULK_FIRST_SIZE if count == 1 else _BULK_NEXT_SIZE
            ):
                raise ValueError("bulk reply exceeds frame bounds")
            self.count, self.final_size = count, final_size
        elif not self.chunks or index != (A3_FINAL_INDEX if len(self.chunks) == self.count - 1 else len(self.chunks)):
            self.reset()
            raise ValueError("bulk reply is out of order")
        last = len(self.chunks) == self.count - 1
        self.chunks.append(payload[: self.final_size] if last else payload)
        if not last:
            return None
        data = b"".join(self.chunks)
        self.reset()
        return data
