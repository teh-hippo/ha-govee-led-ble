"""Turning the hue of the H6022's flat palette and painted scenes."""

from ...protocol.writers.drawing import RGB_SIZE
from ...protocol.writers.recolour import Cursor, Found, Recolour, point_layers

# One palette behind a five-byte header; a combined effect then lists its parts.

_FLAT_MARKER = 0x00
_COMBINED = 0xFF


def _flat_palette(body: bytes) -> Found:
    found, cursor = Found(), Cursor(body)
    cursor.expect(_FLAT_MARKER)
    family = cursor.byte()
    cursor.skip(2)  # style and speed
    size = cursor.byte()
    if size % RGB_SIZE:
        raise ValueError("palette length is not whole colours")
    for _ in range(size // RGB_SIZE):
        cursor.colour(found)
    if family == _COMBINED:
        cursor.skip(cursor.byte())
    cursor.close()
    return found


def _points(body: bytes) -> Found:
    return point_layers(body, header=(0x41,), settings=2, count_size=1, tail=11)


FLAT_PALETTE = Recolour(_flat_palette)
POINT_LAYERS = Recolour(_points)
