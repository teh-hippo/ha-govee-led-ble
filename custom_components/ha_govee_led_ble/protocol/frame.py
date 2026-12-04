"""20-byte frames, Kaitai serialisation and the parse-back guard."""

import io
from typing import Any

from kaitaistruct import KaitaiStream, KaitaiStructError, ReadWriteKaitaiStruct

from . import load_generated_class
from .transport import A3_PREFIX, reassemble_a3, xor_checksum

FRAME_SIZE = 20
SharedValues = load_generated_class("shared_values", "SharedValues")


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


def parse(struct_type: Any, data: bytes) -> Any:
    parsed = struct_type.from_bytes(data)
    parsed._read()
    return parsed


def _parse_refusing(struct_type: Any, data: bytes) -> None:
    try:
        parse(struct_type, data)
    except (KaitaiStructError, EOFError, UnicodeDecodeError, ValueError) as error:
        raise RefusedFrameError(f"{struct_type.__name__} refuses {data.hex()}: {error}") from error


def guard(schema: str, frames: list[bytes]) -> list[bytes]:
    """Parse every frame, and every reassembled upload, back with the model's root schema."""
    root = schema_root(schema)
    upload: list[bytes] = []
    for frame in frames:
        if len(frame) != FRAME_SIZE or xor_checksum(frame[:-1]) != frame[-1]:
            raise RefusedFrameError(f"malformed frame {frame.hex()}")
        _parse_refusing(root.Write, frame)
        if frame[0] == A3_PREFIX:
            upload.append(frame)
            if frame[1] == 0xFF:
                _parse_refusing(root.UploadBody, reassemble_a3(upload))
                upload = []
    if upload:
        raise RefusedFrameError("upload has no final frame")
    return frames
