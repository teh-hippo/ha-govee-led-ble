"""A GIF imported onto the curtain: Studio crops it to one light per pixel and keeps the frames that fit in one upload."""

import base64
import struct
import zlib
from collections.abc import Mapping, Sequence
from typing import Any

from ...protocol.converters import Rgb
from ...protocol.frame import child, schema_root, serialize
from ...protocol.writers.drawing import png
from ...protocol.writers.effect_bodies import Subtype
from ..editing import Editor, EffectError, integer

_WIRE = schema_root("h70b1")
_COLUMNS, _ROWS = 20, 26
_BUDGET = 4907  # every frame's image and its four-byte head, after the frame count: three batches in all
_FRAME_HEAD = 4  # duration and image length
_MAX_FRAMES = 255
_MAX_DURATION = 0xFFFF  # hundredths of a second
_LONGEST_DELAY = _MAX_DURATION * 10
_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_HEADER = struct.pack(">IIBBBBB", _COLUMNS, _ROWS, 8, 2, 0, 0, 0)  # 8-bit RGB, not interlaced
_ROW = 1 + _COLUMNS * 3  # filter byte, then the row's colours

type _Frame = tuple[bytes, int]  # the PNG and its milliseconds


def _chunks(data: bytes) -> list[tuple[bytes, bytes]]:
    if not data.startswith(_SIGNATURE):
        raise ValueError
    chunks = []
    position = len(_SIGNATURE)
    while position < len(data):
        (size,) = struct.unpack_from(">I", data, position)
        kind, body = data[position + 4 : position + 8], data[position + 8 : position + 8 + size]
        if len(body) != size or len(data) < position + 12 + size:
            raise ValueError
        chunks.append((kind, body))
        position += 12 + size
    return chunks


def _rows(value: object) -> bytes:
    data = base64.b64decode(value, validate=True) if isinstance(value, str) else b""
    chunks = _chunks(data)
    if not chunks or chunks[0] != (b"IHDR", _HEADER):
        raise ValueError
    inflater = zlib.decompressobj()
    rows = inflater.decompress(b"".join(body for kind, body in chunks if kind == b"IDAT"), _ROW * _ROWS + 1)
    if not inflater.eof or len(rows) != _ROW * _ROWS or any(rows[index] for index in range(0, len(rows), _ROW)):
        raise ValueError
    return rows


def _pixels(value: object) -> list[Rgb]:
    """The colours of one of Studio's frames: an unfiltered 8-bit RGB PNG at the curtain's size."""
    try:
        rows = _rows(value)
    except (ValueError, struct.error, zlib.error) as error:
        raise EffectError(f"each frame must be a {_COLUMNS} by {_ROWS} RGB PNG") from error
    colours = b"".join(rows[index + 1 : index + _ROW] for index in range(0, len(rows), _ROW))
    return [(colours[index], colours[index + 1], colours[index + 2]) for index in range(0, len(colours), 3)]


def _frames(raw: Mapping[str, Any]) -> list[_Frame]:
    """The GIF's frames, already cropped and thinned by Studio, redrawn as the curtain's pictures with their timing."""
    frames = raw.get("frames")
    if not isinstance(frames, Sequence) or isinstance(frames, str) or not 1 <= len(frames) <= _MAX_FRAMES:
        raise EffectError(f"frames must list 1 to {_MAX_FRAMES} frames")
    decoded = []
    for frame in frames:
        if not isinstance(frame, Mapping) or set(frame) != {"image", "duration"}:
            raise EffectError("each frame must have only image and duration")
        decoded.append((png(_pixels(frame["image"]), _COLUMNS), integer(frame, "duration", 0, _LONGEST_DELAY)))
    return decoded


def _fitted(frames: list[_Frame], count: int) -> list[_Frame]:
    """Spread `count` frames evenly through the GIF, each lasting until the next, fewer while over the budget."""
    if count < 1:
        raise EffectError("a frame of this GIF is too detailed for the curtain")
    if count == 1:
        return frames[:1] if len(frames[0][0]) + _FRAME_HEAD <= _BUDGET else _fitted(frames, 0)
    step = len(frames) // (count - 1)
    spread = (count - 1) * step
    chosen: list[_Frame] = []
    used = 0
    for start in range(0, spread, step):
        used += len(frames[start][0]) + _FRAME_HEAD
        if used > _BUDGET:
            return _fitted(frames, len(chosen))
        chosen.append((frames[start][0], sum(delay for _, delay in frames[start : start + step])))
    last = frames[-1][0]
    if used + len(last) + _FRAME_HEAD > _BUDGET:
        return _fitted(frames, count - 1)
    return [*chosen, (last, sum(delay for _, delay in frames[spread:]))]


def encode(raw: Mapping[str, Any]) -> bytes:
    frames = _frames(raw)
    root = _WIRE.CurtainGif()
    root.frames = []
    size = 1
    for image, delay in _fitted(frames, len(frames)):
        node = child(_WIRE.GifFrame, root)
        node.duration, node.len_image, node.image = min(delay // 10, _MAX_DURATION), len(image), image
        root.frames.append(node)
        size += _FRAME_HEAD + len(image)
    setattr(root, "num_frames", len(root.frames))  # noqa: B010  # a wire field nothing reads back
    return serialize(root, size)


def studio() -> dict[str, Any]:
    return {"gif": {"width": _COLUMNS, "height": _ROWS, "budget": _BUDGET, "frame_head": _FRAME_HEAD}}


GIF = Editor(studio, encode, Subtype.curtain_gif)
