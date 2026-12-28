"""BLE transport framing shared by commands and effect uploads."""

import math
import secrets
import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from enum import StrEnum

from . import load_generated_class

Framing = load_generated_class("framing", "Framing")
LIGHT_SERVICE_UUID = "00010203-0405-0607-0809-0a0b0c0d1910"
WRITE_UUID = "00010203-0405-0607-0809-0a0b0c0d2b11"
READ_UUID = "00010203-0405-0607-0809-0a0b0c0d2b10"
ENCRYPTION_UUID = "00010203-0405-0607-0809-0a0b0c0d2b12"

FRAME_SIZE = 20  # every frame, either way, ends with the XOR of the bytes before it
COMMAND_PREFIX = Framing.Prefix.command
QUERY_PREFIX = Framing.Prefix.query
BULK_PREFIX = Framing.Prefix.bulk
_BULK_FIRST_SIZE = 12
_BULK_NEXT_SIZE = 17
_BULK_MAX_FRAMES = 256
REPORT_PREFIX = Framing.Prefix.report
BYTE_INDEX_UPLOAD_PREFIX = Framing.Prefix.byte_index_upload
WORD_INDEX_UPLOAD_PREFIX = Framing.Prefix.word_index_upload
FINAL_WORD_INDEX = Framing.FinalIndex.word_index
WORD_INDEX_MIN_FRAME_SIZE = 4  # protocol, sixteen-bit index and checksum
_WORD_INDEX_HEADER_SIZE = 3  # protocol and a sixteen-bit index
_WORD_INDEX_ENVELOPE_HEADER_SIZE = 4  # marker, sixteen-bit count, subtype
FINAL_BYTE_INDEX = Framing.FinalIndex.byte_index
COUNTED_UPLOAD_PREFIX = Framing.Prefix.counted_upload
COUNTED_UPLOAD_COMMAND = load_generated_class("counted_upload", "CountedUpload").FrameBody.command[0]
_COUNTED_HEADER_SIZE = 3  # prefix, command and frame index
_COUNTED_CHUNK_SIZE = FRAME_SIZE - _COUNTED_HEADER_SIZE - 1
_FRAME_HEAD = 2  # a header, then an opcode, domain or upload index
BODY_SIZE = FRAME_SIZE - _FRAME_HEAD - 1  # what remains before the checksum
_ENVELOPE_MARKER = load_generated_class("upload", "Upload").Header.marker[0]
_ENVELOPE_HEAD = 2  # marker and frame count
_BATCH_FRAMES = 97
_BATCH_CHECK_SIZE = 8
_BATCH_STAMP_SIZE = 6
# The first frame holds four body bytes after the envelope, batch count, batch number and check bytes.
_BATCH_SIZE = (_BATCH_FRAMES - 1) * BODY_SIZE + BODY_SIZE - _ENVELOPE_HEAD - 1 - 2 - _BATCH_CHECK_SIZE


class Transfer(StrEnum):
    """How an upload's frames travel."""

    BYTE_INDEX = f"{BYTE_INDEX_UPLOAD_PREFIX:02x}"
    BATCHED = f"{BYTE_INDEX_UPLOAD_PREFIX:02x} batched"  # A3 uploads, each carrying one numbered batch of the body
    WORD_INDEX = f"{WORD_INDEX_UPLOAD_PREFIX:02x}"
    COUNTED = f"{COUNTED_UPLOAD_PREFIX:02x}"


def xor_checksum(data: bytes | bytearray) -> int:
    checksum = 0
    for part in data:
        checksum ^= part
    return checksum


def _byte_indexed_frame(index: int, chunk: bytes) -> bytes:
    packet = bytes([BYTE_INDEX_UPLOAD_PREFIX, index, *chunk]).ljust(FRAME_SIZE - 1, b"\0")
    return packet + bytes((xor_checksum(packet),))


def fragment_byte_indexed(type_byte: int, body: bytes) -> list[bytes]:
    """Fragment one A3 body using the data-frame and terminator rules.  The frame count and each frame index keep only
    their low byte, so an upload of more than 255 frames passes indices 0xff and 0 before its final frame."""
    data = bytes([type_byte]) + body
    chunk_count = math.ceil((len(data) + _ENVELOPE_HEAD) / BODY_SIZE)
    trailing_terminator = chunk_count == 1
    payload = bytes([_ENVELOPE_MARKER, (chunk_count + (1 if trailing_terminator else 0)) & 0xFF]) + data
    chunks = [payload[index : index + BODY_SIZE] for index in range(0, len(payload), BODY_SIZE)]
    last = len(chunks) - 1
    packets = [
        _byte_indexed_frame(index & 0xFF if trailing_terminator or index != last else FINAL_BYTE_INDEX, chunk)
        for index, chunk in enumerate(chunks)
    ]
    if trailing_terminator:
        packets.append(_byte_indexed_frame(FINAL_BYTE_INDEX, b""))
    return packets


def fragment_batched(type_byte: int, body: bytes, stamp: int | None = None) -> list[bytes]:
    """Split a large body into numbered batches of at most 97 frames, each its own A3 upload that opens with the
    batch count, its number from 1 and eight check bytes every batch repeats: six of the time, then two of those."""
    clock = (time.time_ns() // 1_000_000 if stamp is None else stamp) % (1 << (8 * _BATCH_STAMP_SIZE))
    check = clock.to_bytes(_BATCH_STAMP_SIZE, "big")
    check += bytes(secrets.choice(check) for _ in range(_BATCH_CHECK_SIZE - _BATCH_STAMP_SIZE))
    batches = [body[index : index + _BATCH_SIZE] for index in range(0, len(body), _BATCH_SIZE)]
    return [
        frame
        for number, batch in enumerate(batches, 1)
        for frame in fragment_byte_indexed(type_byte, bytes([len(batches), number]) + check + batch)
    ]


def _counted_frame(index: int, chunk: bytes = b"") -> bytes:
    packet = bytes([COUNTED_UPLOAD_PREFIX, COUNTED_UPLOAD_COMMAND, index, *chunk]).ljust(FRAME_SIZE - 1, b"\0")
    return packet + bytes((xor_checksum(packet),))


def fragment_counted(body: bytes) -> list[bytes]:
    """Frame an A1 upload: the data-frame count, the body in data frames counted from 1, then the end frame."""
    chunks = [body[index : index + _COUNTED_CHUNK_SIZE] for index in range(0, len(body), _COUNTED_CHUNK_SIZE)]
    data = [_counted_frame(index, chunk) for index, chunk in enumerate(chunks, 1)]
    return [_counted_frame(0, bytes([len(chunks)])), *data, _counted_frame(FINAL_BYTE_INDEX)]


def counted_uploads(frames: Sequence[bytes]) -> Iterator[tuple[int, bytes]]:
    """Each complete A1 upload in a frame list: the position of its end frame, and its padded body."""
    data: list[bytes] | None = None
    count = 0
    for position, frame in enumerate(frames):
        if frame[0] != COUNTED_UPLOAD_PREFIX:
            if data is not None:
                raise ValueError(f"A1 upload interrupted at frame {position}")
            continue
        index = frame[2]
        if data is None:
            if index != 0:
                raise ValueError(f"upload frame {position} has index {index}, expected 0")
            data, count = [], frame[_COUNTED_HEADER_SIZE]
        elif index == FINAL_BYTE_INDEX:
            if len(data) != count:
                raise ValueError(f"upload ending at frame {position} has {len(data)} data frames, not {count}")
            yield position, b"".join(data)
            data = None
        elif index != len(data) + 1:
            raise ValueError(f"upload frame {position} has index {index}, expected {len(data) + 1}")
        else:
            data.append(frame[_COUNTED_HEADER_SIZE:-1])
    if data is not None:
        raise ValueError("upload has no final frame")


def uploads(frames: Sequence[bytes]) -> Iterator[tuple[int, bytes]]:
    """Each complete upload in a frame list: the position of its last frame, and its padded Kaitai envelope.
    Frames are already whole and checksummed; this checks only how they join."""
    for start, end in upload_runs(frames):
        yield end, b"".join(frame[_FRAME_HEAD:-1] for frame in frames[start : end + 1])


def upload_runs(frames: Sequence[bytes]) -> Iterator[tuple[int, int]]:
    """The first and last position of each complete A3 upload.  Indices wrap past 0xff, so 0xff ends an upload only
    where the frames so far match the header's count, and is passed over where the next frame continues the body at
    index 0 rather than opening another upload with the envelope marker."""
    start: int | None = None
    for position, frame in enumerate(frames):
        if frame[0] != BYTE_INDEX_UPLOAD_PREFIX:
            if start is not None:
                raise ValueError(f"A3 upload interrupted at frame {position}")
            continue
        index, sent = frame[1], 0 if start is None else position - start
        if index != sent & 0xFF and not (sent and index == FINAL_BYTE_INDEX):
            raise ValueError(f"upload frame {position} has index {index}, expected {sent & 0xFF}")
        if start is None:
            start = position
        if index == FINAL_BYTE_INDEX:
            if frames[start][_FRAME_HEAD + _ENVELOPE_HEAD - 1] != (sent + 1) & 0xFF:
                if sent & 0xFF != FINAL_BYTE_INDEX:  # the schema checks the marker; only the count spans frames
                    raise ValueError(f"upload ending at frame {position} has a bad envelope")
                continue
            following = frames[position + 1] if position + 1 < len(frames) else None
            if (
                sent & 0xFF == FINAL_BYTE_INDEX
                and following is not None
                and following[:2] == bytes((BYTE_INDEX_UPLOAD_PREFIX, 0))
                and following[_FRAME_HEAD] != _ENVELOPE_MARKER
            ):
                continue
            yield start, position
            start = None
    if start is not None:
        raise ValueError("upload has no final frame")


def fragment_word_indexed(type_byte: int, body: bytes) -> list[bytes]:
    """Frame an A4 upload at the minimum supported packet size."""
    first_size = FRAME_SIZE - _WORD_INDEX_HEADER_SIZE - _WORD_INDEX_ENVELOPE_HEADER_SIZE - 1
    chunk_size = FRAME_SIZE - _WORD_INDEX_HEADER_SIZE - 1
    tail = [body[i : i + chunk_size] for i in range(first_size, len(body), chunk_size)] or [b""]
    count = len(tail) + 1
    if count > FINAL_WORD_INDEX:
        raise ValueError("A4 upload has too many frames")
    first = bytes([_ENVELOPE_MARKER]) + count.to_bytes(2, "little") + bytes([type_byte]) + body[:first_size]
    chunks = [(0, first), *((i, chunk) for i, chunk in enumerate(tail[:-1], 1)), (FINAL_WORD_INDEX, tail[-1])]
    packets = [bytes([WORD_INDEX_UPLOAD_PREFIX]) + index.to_bytes(2, "little") + chunk for index, chunk in chunks]
    return [packet + bytes([xor_checksum(packet)]) for packet in packets]


FRAGMENTS: dict[Transfer, Callable[[int, bytes], list[bytes]]] = {
    Transfer.BYTE_INDEX: fragment_byte_indexed,
    Transfer.BATCHED: fragment_batched,
    Transfer.WORD_INDEX: fragment_word_indexed,
}


@dataclass(frozen=True, slots=True)
class Upload:
    """One upload before it is split into frames, so it can also be stored inside another message."""

    subtype: int
    body: bytes
    transfer: Transfer = Transfer.BYTE_INDEX

    @property
    def frames(self) -> list[bytes]:
        return FRAGMENTS[self.transfer](self.subtype, self.body)


def word_indexed_uploads(frames: Sequence[bytes]) -> Iterator[tuple[int, bytes]]:
    """Complete A4 envelopes, without transport padding; reject missing, reordered or miscounted frames."""
    pending: list[bytes] = []
    for position, frame in enumerate(frames):
        if frame[0] != WORD_INDEX_UPLOAD_PREFIX:
            if pending:
                raise ValueError(f"A4 upload interrupted at frame {position}")
            continue
        index = int.from_bytes(frame[1:_WORD_INDEX_HEADER_SIZE], "little")
        if index != FINAL_WORD_INDEX and index != len(pending):
            raise ValueError(f"upload frame {position} has index {index}, expected {len(pending)}")
        if index == FINAL_WORD_INDEX and not pending:
            raise ValueError("A4 upload has no start frame")
        pending.append(frame)
        if index == FINAL_WORD_INDEX:
            envelope = b"".join(part[_WORD_INDEX_HEADER_SIZE:-1] for part in pending)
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
    completed: bytes = b""  # the last whole response, until taken
    asking: bool = True  # pieces count only while their question is outstanding
    command: int = 0  # what was asked for, where a lamp has more than one such question

    def reset(self) -> None:
        self.chunks.clear()
        self.count = self.final_size = 0

    def ask(self, asking: bool, command: int = 0) -> None:
        self.reset()
        self.asking, self.command = asking, command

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
        elif not self.chunks or index != (FINAL_BYTE_INDEX if len(self.chunks) == self.count - 1 else len(self.chunks)):
            self.reset()
            raise ValueError("bulk reply is out of order")
        last = len(self.chunks) == self.count - 1
        self.chunks.append(payload[: self.final_size] if last else payload)
        if not last:
            return None
        self.completed = b"".join(self.chunks)
        self.reset()
        return self.completed

    def take(self) -> bytes:
        completed, self.completed = self.completed, b""
        return completed
