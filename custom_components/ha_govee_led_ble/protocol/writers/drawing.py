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


def png(pixels: Sequence[Rgb | None], width: int) -> bytes:
    # The drawing surface stores RGB565 before exporting an RGB PNG.
    rows = bytearray()
    for index, colour in enumerate(pixels):
        if index % width == 0:
            rows.append(0)  # unfiltered scanline
        red, green, blue = colour or (0, 0, 0)
        rows.extend((red // 8 * 8 + red // 32, green // 4 * 4 + green // 64, blue // 8 * 8 + blue // 32))
    header = struct.pack(">IIBBBBB", width, len(pixels) // width, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", header) + _chunk(b"IDAT", zlib.compress(rows)) + _chunk(b"IEND", b"")
