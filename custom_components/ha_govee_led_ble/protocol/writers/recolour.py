"""Turning the hue of the colours in a catalogue scene body.

Each `Recolour` reads one body format, as the catalogue ships it, and refuses anything else with `ValueError`.
Every RGB entry of the format's palettes turns, whether or not it counts.  A turned layer also has each movement's flags
written afresh; white channels and every other byte are kept.
The formats several lamps use are here; a format only one lamp has is in its folder.
"""

import struct
import zlib
from collections import Counter
from collections.abc import Callable
from ctypes import c_float
from dataclasses import dataclass, field
from math import fmod

from ..converters import Rgb
from .drawing import PNG_DEPTH, PNG_HEADER, PNG_RGB, PNG_SIGNATURE, RGB_SIZE, png

_WORD_SIZE = 2
_CHANNEL_MAX = 255
_HUE_TURN = 360
_HUE_SECTOR = 60
_COUNTED_LIMIT = 5


@dataclass
class Picture:
    at: int
    length: int
    length_fields: tuple[int, ...]  # little-endian words that grow and shrink with the image
    width: int
    pixels: list[Rgb]


@dataclass
class Found:
    turned: list[int] = field(default_factory=list)  # where each RGB entry starts
    listed: list[Rgb] = field(default_factory=list)  # in the order they count, before the filter
    unfiltered: list[Rgb] = field(default_factory=list)  # count after the rest, whatever their colour
    pictures: list[Picture] = field(default_factory=list)
    movements: list[tuple[int, int]] = field(default_factory=list)  # where a movement's flags are, and its last kind


class Cursor:
    def __init__(self, body: bytes, at: int = 0, end: int | None = None) -> None:
        self.body, self.at, self.end = body, at, len(body) if end is None else end

    def skip(self, size: int) -> int:
        start = self.at
        if size < 0 or start + size > self.end:
            raise ValueError("scene body ends early")
        self.at = start + size
        return start

    def byte(self) -> int:
        return self.body[self.skip(1)]

    def word(self, *, big: bool = False) -> int:
        start = self.skip(_WORD_SIZE)
        return int.from_bytes(self.body[start : self.at], "big" if big else "little")

    def expect(self, *values: int) -> None:
        if self.byte() not in values:
            raise ValueError(f"unexpected byte at {self.at - 1} of the scene body")

    def part(self, size: int) -> Cursor:
        start = self.skip(size)
        return Cursor(self.body, start, self.at)

    def colour(self, found: Found, *, listed: bool = True) -> Rgb:
        start = self.skip(RGB_SIZE)
        found.turned.append(start)
        rgb = (self.body[start], self.body[start + 1], self.body[start + 2])
        if listed:
            found.listed.append(rgb)
        return rgb

    def close(self) -> None:
        if self.at != self.end:
            raise ValueError("scene body has bytes left over")

    def close_padded(self) -> None:
        if any(self.body[self.at : self.end]):
            raise ValueError("scene body has bytes left over")


# Hue arithmetic in single precision with truncation, so each channel matches the reference exactly.


def _single(value: float) -> float:
    return c_float(value).value


def _hsv(rgb: Rgb) -> tuple[float, float, float]:
    red, green, blue = (_single(channel / _CHANNEL_MAX) for channel in rgb)
    high = max(red, green, blue)
    span = _single(high - min(red, green, blue))
    if span == 0:
        hue = 0.0
    elif high == red:
        hue = fmod(_single(_single(green - blue) / span), 6.0)
    elif high == green:
        hue = _single(_single(_single(blue - red) / span) + 2.0)
    else:
        hue = _single(_single(_single(red - green) / span) + 4.0)
    hue = _single(hue * _HUE_SECTOR)
    if hue < 0:
        hue = _single(hue + _HUE_TURN)
    return hue, 0.0 if high == 0 else _single(span / high), high


def turned(rgb: Rgb, degrees: int) -> Rgb:
    """One colour with its hue turned; greys and a turn of zero leave it as it is."""
    if degrees == 0:
        return rgb
    hue, saturation, value = _hsv(rgb)
    hue = fmod(_single(hue + degrees), _HUE_TURN)
    if hue < 0:
        hue = _single(hue + _HUE_TURN)
    chroma = _single(saturation * value)
    second = _single(_single(1 - abs(_single(fmod(_single(hue / _HUE_SECTOR), 2) - 1))) * chroma)
    base = _single(value - chroma)
    sectors = (
        (chroma, second, 0.0),
        (second, chroma, 0.0),
        (0.0, chroma, second),
        (0.0, second, chroma),
        (second, 0.0, chroma),
        (chroma, 0.0, second),
    )
    red, green, blue = (
        max(0, min(_CHANNEL_MAX, int(_single(_single(part + base) * _CHANNEL_MAX))))
        for part in sectors[min(int(hue // _HUE_SECTOR), len(sectors) - 1)]
    )
    return red, green, blue


_DIM = _single(0.2)
_PALE = _single(0.05)
_BRIGHT = _single(0.85)


def _counts(rgb: Rgb) -> bool:
    _, saturation, value = _hsv(rgb)
    return saturation != 0 and value > _DIM and not (saturation <= _PALE and value >= _BRIGHT)


def by_frequency(colours: Counter[Rgb]) -> list[Rgb]:
    return [colour for colour, _ in colours.most_common()]  # ties keep the order first seen


# Pictures.


def _paeth(left: int, up: int, corner: int) -> int:
    guess = left + up - corner
    return min((left, up, corner), key=lambda near: abs(guess - near))


_PNG_FILTERS: tuple[Callable[[int, int, int], int], ...] = (
    lambda _left, _up, _corner: 0,
    lambda left, _up, _corner: left,
    lambda _left, up, _corner: up,
    lambda left, up, _corner: (left + up) // 2,
    _paeth,
)


def _read_png(data: bytes) -> tuple[int, list[Rgb]]:
    """Width and pixels of an 8-bit RGB image, the only kind the pictures use."""
    if not data.startswith(PNG_SIGNATURE):
        raise ValueError("scene picture is not a PNG")
    at, header, packed = len(PNG_SIGNATURE), b"", b""
    while at + 8 <= len(data):
        size, tag = struct.unpack_from(">I4s", data, at)
        chunk = data[at + 8 : at + 8 + size]
        at += size + 12
        if tag == b"IHDR":
            header = chunk
        elif tag == b"IDAT":
            packed += chunk
        elif tag == b"tRNS":
            raise ValueError("scene picture has transparency")
    if len(header) != struct.calcsize(PNG_HEADER):
        raise ValueError("scene picture has no header")
    width, height, depth, kind, *rest = struct.unpack(PNG_HEADER, header)
    if depth != PNG_DEPTH or kind != PNG_RGB or any(rest):
        raise ValueError("scene picture is not 8-bit RGB")
    try:
        rows = zlib.decompress(packed)
    except zlib.error as error:
        raise ValueError("scene picture does not decompress") from error
    stride = width * RGB_SIZE
    if len(rows) != height * (stride + 1):
        raise ValueError("scene picture has the wrong size")
    previous, pixels = bytearray(stride), []
    for start in range(0, len(rows), stride + 1):
        if rows[start] >= len(_PNG_FILTERS):
            raise ValueError("scene picture has an unknown filter")
        predict, line = _PNG_FILTERS[rows[start]], bytearray(rows[start + 1 : start + 1 + stride])
        for x in range(stride):
            left = line[x - RGB_SIZE] if x >= RGB_SIZE else 0
            corner = previous[x - RGB_SIZE] if x >= RGB_SIZE else 0
            line[x] = (line[x] + predict(left, previous[x], corner)) & _CHANNEL_MAX
        previous = line
        pixels += [(line[x], line[x + 1], line[x + 2]) for x in range(0, stride, RGB_SIZE)]
    return width, pixels


def read_picture(found: Found, image: Cursor, *length_fields: int) -> Picture:
    width, pixels = _read_png(image.body[image.at : image.end])
    picture = Picture(image.at, image.end - image.at, length_fields, width, pixels)
    found.pictures.append(picture)
    return picture


@dataclass(frozen=True)
class Recolour:
    """How one scene body format's colours are found and turned."""

    find: Callable[[bytes], Found]

    def shifted(self, body: bytes, degrees: int) -> bytes:
        found = self.find(body)
        if degrees == 0:
            return body
        out = bytearray(body)
        for at in found.turned:
            out[at : at + RGB_SIZE] = turned((body[at], body[at + 1], body[at + 2]), degrees)
        for at, last_kind in found.movements:
            out[at] = _movement_flags(body[at], last_kind)
        for picture in reversed(found.pictures):  # from the end, so earlier positions still hold
            image = png([turned(each, degrees) for each in picture.pixels], picture.width)
            out[picture.at : picture.at + picture.length] = image
            for at in picture.length_fields:
                length = int.from_bytes(out[at : at + _WORD_SIZE], "little") + len(image) - picture.length
                out[at : at + _WORD_SIZE] = length.to_bytes(_WORD_SIZE, "little")
        return bytes(out)

    def colours(self, body: bytes) -> tuple[Rgb, ...]:
        """The first colours that count, unturned.  A scene with none offers no shift."""
        found = self.find(body)
        counted = list(dict.fromkeys(colour for colour in found.listed if _counts(colour)))
        return tuple((counted + found.unfiltered)[:_COUNTED_LIMIT])


# Palettes held as steps: each step is five bytes, then either its own colour or one shared palette after the steps.

_STEP_SIZE = 5
_SHARED_PALETTE = 0
_STEP_COLOURS = 1
_LAYOUT_SHIFT, _THREE_BITS = 4, 0x07  # the first byte holds the layout in its high half and the colour size in its low
_COLOUR_STRIDES = (3, 5)  # red, green, blue, and two white channels where five


def _stepped_palette(body: bytes) -> Found:
    found, cursor = Found(), Cursor(body)
    config = cursor.byte()
    layout, stride = (config >> _LAYOUT_SHIFT) & _THREE_BITS, config & _THREE_BITS
    if layout not in (_SHARED_PALETTE, _STEP_COLOURS) or stride not in _COLOUR_STRIDES:
        raise ValueError("unknown palette scene layout")
    steps = cursor.byte()
    if layout == _SHARED_PALETTE:
        cursor.skip(steps * _STEP_SIZE)
        steps = cursor.byte()
    for _ in range(steps):
        if layout == _STEP_COLOURS:
            cursor.skip(_STEP_SIZE)
        cursor.colour(found)
        cursor.skip(stride - RGB_SIZE)
    cursor.close_padded()
    return found


# Layer records: a count, then each layer behind its length.

_LAYER_HEAD = 5
_AREA_SIZE = 6
_LAYER_AFTER_AREAS = 3  # bytes between the areas and the colour count
_LAYER_MOVEMENT = 7  # in-area and area movement after the colours
_COMPOSE_MARKER = 0x0A
_MOVEMENTS = ((0, 7), (3, 3))  # where each movement's flags are within them, and the last kind it has


def _movement_flags(flags: int, last_kind: int) -> int:
    """The flags as a turned scene is written out again: whether it moves, and how, with nothing else kept."""
    return (0x10 if flags >> 4 == 1 else 0) | min(flags & 0x0F, last_kind)


def _layer(found: Found, layer: Cursor) -> None:
    layer.skip(_LAYER_HEAD)
    layer.skip(layer.byte() * _AREA_SIZE + _LAYER_AFTER_AREAS)
    for _ in range(layer.byte()):
        layer.colour(found)
    movement = layer.skip(_LAYER_MOVEMENT)
    found.movements.extend((movement + offset, last_kind) for offset, last_kind in _MOVEMENTS)


def _layered(body: bytes) -> Found:
    found, cursor = Found(), Cursor(body)
    for _ in range(cursor.byte()):
        layer = cursor.part(cursor.byte())
        _layer(found, layer)
        layer.close()
    cursor.close_padded()
    return found


def compose_into(found: Found, cursor: Cursor) -> None:
    cursor.expect(_COMPOSE_MARKER)
    for _ in range(cursor.byte()):
        layer = cursor.part(cursor.byte())
        _layer(found, layer)
        layer.skip(1)  # flag
        layer.skip(layer.byte() + 1)
        layer.close()
    cursor.close_padded()


# Painted layers: a background, then layers that list the points of each colour.

_POINT_LAYER = 3


def point_layers(body: bytes, header: tuple[int, ...], settings: int, count_size: int, tail: int) -> Found:
    """`header` is the leading bytes; `settings` the bytes between the background and the layer count."""
    found, cursor = Found(), Cursor(body)
    for value in header:
        cursor.expect(value)
    background = cursor.colour(found, listed=False)
    cursor.skip(settings)
    points: Counter[Rgb] = Counter()
    for _ in range(cursor.byte()):
        layer = cursor.part(cursor.word())
        layer.expect(_POINT_LAYER)
        groups = layer.part(layer.word())
        for _ in range(int.from_bytes(body[groups.skip(count_size) : groups.at], "little")):
            size = int.from_bytes(body[groups.skip(count_size) : groups.at], "little")
            points[groups.colour(found, listed=False)] += size
            groups.skip(size)
        groups.close()
        layer.skip(tail)
        layer.close()
    cursor.close()
    found.listed = [background, *by_frequency(points)]
    return found


PALETTE_SCENE = Recolour(_stepped_palette)
LAYERED_SCENE = Recolour(_layered)
