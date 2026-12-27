"""A GIF imported onto the curtain: Studio crops its frames to one light per pixel; the curtain keeps what fits."""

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
_MAX_FRAMES = 500
_MAX_DURATION = 0xFFFF  # hundredths of a second
_LONGEST_DELAY = _MAX_DURATION * 10
_DEFAULT_DELAY = 100  # milliseconds, for frames that ask for under 20
_SHORTEST_DELAY = 20

type _Frame = tuple[bytes, int]  # the PNG and its milliseconds


def _pixels(value: object) -> list[Rgb]:
    try:
        data = bytes.fromhex(value) if isinstance(value, str) else b""
    except ValueError:
        data = b""
    if len(data) != _COLUMNS * _ROWS * 3:
        raise EffectError(f"each frame must hold {_COLUMNS} by {_ROWS} colours as hex")
    return [(data[index], data[index + 1], data[index + 2]) for index in range(0, len(data), 3)]


def _frames(raw: Mapping[str, Any]) -> list[_Frame]:
    """The GIF's frames, already cropped to the curtain by Studio, as the curtain's pictures and their timing."""
    frames = raw.get("frames")
    if not isinstance(frames, Sequence) or isinstance(frames, str) or not 1 <= len(frames) <= _MAX_FRAMES:
        raise EffectError(f"frames must list 1 to {_MAX_FRAMES} frames")
    decoded = []
    for frame in frames:
        if not isinstance(frame, Mapping) or set(frame) != {"pixels", "duration"}:
            raise EffectError("each frame must have only pixels and duration")
        delay = integer(frame, "duration", 0, _LONGEST_DELAY)
        decoded.append((png(_pixels(frame["pixels"]), _COLUMNS), delay if delay >= _SHORTEST_DELAY else _DEFAULT_DELAY))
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
    return {"gif": {"width": _COLUMNS, "height": _ROWS}}


GIF = Editor(studio, encode, Subtype.curtain_gif)
