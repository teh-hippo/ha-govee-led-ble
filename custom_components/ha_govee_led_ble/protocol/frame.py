"""20-byte frames, Kaitai serialisation and the parse-back guard."""

import io
from typing import Any

from kaitaistruct import ConsistencyError, KaitaiStream, KaitaiStructError, ReadWriteKaitaiStruct

from . import load_generated_class
from .transport import (
    FRAME_SIZE,
    WORD_INDEX_MIN_FRAME_SIZE,
    WORD_INDEX_UPLOAD_PREFIX,
    Transfer,
    counted_uploads,
    upload_runs,
    uploads,
    word_indexed_uploads,
    xor_checksum,
)

SharedValues = load_generated_class("shared_values", "SharedValues")
WRITE_ERRORS = (ConsistencyError, KaitaiStructError, EOFError, ValueError)  # what an unwritable body raises


class RefusedFrameError(ValueError):
    """An outgoing frame that the model's own schema does not accept."""


def child(struct_type: Any, parent: Any, *params: Any) -> Any:
    return struct_type(*params, None, parent, parent._root)


def rgb_node(parent: Any, rgb: tuple[int, int, int]) -> Any:
    colour = child(SharedValues.Rgb, parent)
    colour.red, colour.green, colour.blue = rgb
    return colour


def _check_tree(value: Any) -> None:
    for name, item in tuple(vars(value).items()):
        if name.startswith("_"):
            continue
        for node in item if isinstance(item, list) else (item,):
            if isinstance(node, ReadWriteKaitaiStruct):
                _check_tree(node)
    value._check()


def serialize(root: Any, length: int) -> bytes:
    _check_tree(root)
    stream = KaitaiStream(io.BytesIO(bytes(length)))
    root._write(stream)
    return bytes(stream.to_byte_array())


def serialize_frame(root: Any) -> bytes:
    """Write a 20-byte frame root whose last field is the XOR checksum."""
    root.checksum = 0
    body = serialize(root, FRAME_SIZE)[:-1]
    return body + bytes((xor_checksum(body),))


def schema_root(module: str) -> Any:
    """The generated root class of a Kaitai module, named as the compiler names it."""
    return load_generated_class(module, "".join(part.capitalize() for part in module.split("_")))


def parse(struct_type: Any, data: bytes, *params: Any, root: Any = None) -> Any:
    """`params` are the type's Kaitai parameters, in schema order."""
    parsed = (
        struct_type(*params, KaitaiStream(io.BytesIO(data)))
        if root is None
        else struct_type(*params, KaitaiStream(io.BytesIO(data)), root, root)
    )
    parsed._read()
    return parsed


def parse_partly(struct_type: Any, data: bytes, *params: Any, root: Any = None) -> tuple[Any, Exception | None]:
    """What was read before a message was refused, and why it was."""
    parsed = struct_type(*params, KaitaiStream(io.BytesIO(data)), *((root, root) if root else ()))
    try:
        parsed._read()
    except (KaitaiStructError, EOFError, UnicodeDecodeError, ValueError) as error:
        return parsed, error
    return parsed, None


def parse_exact(struct_type: Any, data: bytes, *, root: Any = None) -> Any:
    """Parse `data` as `struct_type` and require the whole buffer to be consumed."""
    parsed = parse(struct_type, data, root=root)
    if not parsed._io.is_eof():
        raise ValueError("trailing bytes")
    return parsed


def parse_child(struct_type: Any, parent: Any, data: bytes) -> Any:
    """Parse `data` as a node of `parent`'s tree, ready to serialise with it."""
    parsed = struct_type(KaitaiStream(io.BytesIO(data)), parent, parent._root)
    parsed._read()
    return parsed


def pack(struct_type: Any, preserved: int, **fields: Any) -> int:
    """A one-byte struct: `preserved` supplies the bits no field names, `fields` set the rest."""
    node = parse(struct_type, bytes((preserved,)))
    for name, value in fields.items():
        setattr(node, name, value)
    return serialize(node, 1)[0]


def _parse_refusing(struct_type: Any, data: bytes) -> None:
    try:
        parse(struct_type, data)
    except (KaitaiStructError, EOFError, UnicodeDecodeError, ValueError) as error:
        raise RefusedFrameError(f"{struct_type.__name__} refuses {data.hex()}: {error}") from error


def guard(
    schema: str, frames: list[bytes], transfers: frozenset[Transfer] = frozenset({Transfer.BYTE_INDEX})
) -> list[bytes]:
    """Parse every frame, and every reassembled upload, back with the model's root schema. An upload travels only in
    the transfers the model's effect routes declare; A3 carries scenes and music bodies on every lamp."""
    root = schema_root(schema)
    try:
        runs = list(upload_runs(frames))
    except ValueError:
        runs = []  # refused below, once each frame is checked
    # Past 255 frames an upload's index wraps to 0 mid-body; the reassembled upload checks those frames instead.
    wrapped = {position for start, end in runs for position in range(start + 1, end + 1) if frames[position][1] == 0}
    for position, frame in enumerate(frames):
        if (
            len(frame) != FRAME_SIZE
            and not (
                Transfer.WORD_INDEX in transfers
                and WORD_INDEX_MIN_FRAME_SIZE <= len(frame) <= FRAME_SIZE
                and frame[0] == WORD_INDEX_UPLOAD_PREFIX
            )
        ) or xor_checksum(frame[:-1]) != frame[-1]:
            raise RefusedFrameError(f"malformed frame {frame.hex()}")
        if position not in wrapped:
            _parse_refusing(root.Write, frame)
    try:
        for _end, envelope in uploads(frames):
            _parse_refusing(root.UploadBody, envelope)
        for _end, envelope in word_indexed_uploads(frames):
            if Transfer.WORD_INDEX not in transfers or not hasattr(root, "WordIndexedUploadBody"):
                raise RefusedFrameError(f"{schema} takes no A4 uploads")
            _parse_refusing(root.WordIndexedUploadBody, envelope)
        for _end, body in counted_uploads(frames):
            if Transfer.COUNTED not in transfers or not hasattr(root, "CountedUploadBody"):
                raise RefusedFrameError(f"{schema} takes no A1 uploads")
            _parse_refusing(root.CountedUploadBody, body)
    except RefusedFrameError:
        raise
    except ValueError as error:
        raise RefusedFrameError(str(error)) from error
    return frames
