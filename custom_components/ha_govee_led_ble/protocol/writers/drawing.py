"""Records and images shared by matrix drawing uploads."""

import struct
import zlib
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from ..converters import Rgb
from ..frame import SharedValues, child, rgb_node

DrawingMode = SharedValues.DrawingMode
RGB_SIZE = 3
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PNG_HEADER = ">IIBBBBB"
PNG_DEPTH = 8
PNG_RGB = 2


@dataclass(frozen=True)
class Text:
    """Words the lamp draws itself; `size` and `position` are named by the lamp."""

    value: bytes
    colour: Rgb
    size: str
    position: str


@dataclass(frozen=True)
class Layer:
    role: str
    target: str
    action: int
    speed: int
    duration: int
    priority: int
    pixels: tuple[Rgb | None, ...]
    brightness: int | None  # None: the lamp's layers have none
    text: Text | None = None  # in place of painted cells


def colour_groups(wire: Any, body: Any, layer: Layer) -> None:
    """Cells by colour, in the lamp's own record."""
    indices: dict[Rgb, list[int]] = {}
    for index, colour in enumerate(layer.pixels):
        if colour is not None:
            indices.setdefault(colour, []).append(index)
    data = body.data = child(wire.ColourGroups, body)
    data.num_groups, data.groups = len(indices), []
    body.len_data = 1
    for colour, cells in indices.items():
        group = child(wire.ColourGroup, data)
        group.num_indices, group.indices = len(cells), cells
        group.colour = rgb_node(group, colour)
        data.groups.append(group)
        body.len_data += 1 + RGB_SIZE + len(cells)


def _chunk(tag: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))


def _through_bitmap(channel: int, levels: int, scale: int, bias: int, divisor: int) -> int:
    stored = (channel * scale + bias) // divisor
    return (stored * 255 * 2 + levels) // (2 * levels)


def png(pixels: Sequence[Rgb | None], width: int) -> bytes:
    """An RGB image of the pixels, None as black, its channels quantised as the reference's drawing surface does.

    The surface is an RGB565 bitmap: Skia rounds to five or six bits going in (`store_565` in SkRasterPipeline_opts.h)
    and rounds back to eight bits coming out (the PNG encoder's skcms transform), in Android 10 to 16.
    """
    rows = bytearray()
    for index, colour in enumerate(pixels):
        if index % width == 0:
            rows.append(0)  # unfiltered scanline
        red, green, blue = colour or (0, 0, 0)
        rows.extend(
            (
                _through_bitmap(red, 31, 9, 36, 74),
                _through_bitmap(green, 63, 21, 42, 85),
                _through_bitmap(blue, 31, 9, 36, 74),
            )
        )
    header = struct.pack(PNG_HEADER, width, len(pixels) // width, PNG_DEPTH, PNG_RGB, 0, 0, 0)
    return PNG_SIGNATURE + _chunk(b"IHDR", header) + _chunk(b"IDAT", zlib.compress(rows)) + _chunk(b"IEND", b"")
