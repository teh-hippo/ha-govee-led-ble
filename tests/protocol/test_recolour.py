"""Reading catalogue scene bodies for their colours: pictures, and bodies that are not what a format says."""

import struct
import zlib

import pytest

from custom_components.ha_govee_led_ble.protocol.writers.drawing import PNG_HEADER, PNG_SIGNATURE, png
from custom_components.ha_govee_led_ble.protocol.writers.recolour import (
    LAYERED_SCENE,
    PALETTE_SCENE,
    Cursor,
    Found,
    Recolour,
    read_picture,
    turned,
)

RED, GREEN, BLUE = (255, 0, 0), (0, 255, 0), (0, 0, 255)
PIXELS = [RED, GREEN, BLUE, (10, 20, 30)]
WIDTH = 2


def _chunk(tag: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body))


def _image(rows: bytes, *, header: tuple[int, ...] = (WIDTH, 2, 8, 2, 0, 0, 0), extra: bytes = b"") -> bytes:
    packed = _chunk(b"IDAT", zlib.compress(rows))
    return PNG_SIGNATURE + _chunk(b"IHDR", struct.pack(PNG_HEADER, *header)) + extra + packed


def _pixels(image: bytes) -> list[tuple[int, int, int]]:
    return read_picture(Found(), Cursor(image)).pixels


ROW = bytes((*RED, *GREEN))
PLAIN_ROWS = b"\0" + ROW + b"\0" + ROW


@pytest.mark.parametrize(
    ("second_filter", "second"),
    [
        (0, [BLUE, RED]),
        (1, [BLUE, (255, 0, 255)]),
        (2, [(255, 0, 255), (255, 255, 0)]),
        (3, [(127, 0, 255), (62, 127, 127)]),
        (4, [(255, 0, 255), (255, 255, 255)]),
    ],
)
def test_each_row_filter_is_undone(second_filter: int, second: list[tuple[int, int, int]]) -> None:
    raw = bytes((*BLUE, *RED))
    pixels = _pixels(_image(b"\0" + ROW + bytes((second_filter,)) + raw))
    assert pixels[:2] == [RED, GREEN]
    assert len(pixels) == 4
    assert pixels[2:] == second


@pytest.mark.parametrize(
    ("image", "problem"),
    [
        (b"GIF89a", "not a PNG"),
        (_image(PLAIN_ROWS, extra=_chunk(b"tRNS", b"\0")), "transparency"),
        (PNG_SIGNATURE, "no header"),
        (_image(PLAIN_ROWS, header=(WIDTH, 2, 8, 6, 0, 0, 0)), "not 8-bit RGB"),
        (
            PNG_SIGNATURE + _chunk(b"IHDR", struct.pack(PNG_HEADER, WIDTH, 2, 8, 2, 0, 0, 0)) + _chunk(b"IDAT", b"?"),
            "not decompress",
        ),
        (_image(PLAIN_ROWS[:-1]), "wrong size"),
        (_image(b"\5" + ROW + b"\0" + ROW), "unknown filter"),
    ],
)
def test_a_picture_of_another_kind_is_refused(image: bytes, problem: str) -> None:
    with pytest.raises(ValueError, match=problem):
        _pixels(image)


def test_a_turned_picture_keeps_its_place_and_corrects_its_lengths() -> None:
    image = png(PIXELS, WIDTH)
    size = len(image).to_bytes(2, "little")

    def find(body: bytes) -> Found:
        found, cursor = Found(), Cursor(body)
        at = cursor.at
        read_picture(found, cursor.part(cursor.word()), at)
        cursor.skip(3)
        cursor.close()
        return found

    recolour, body = Recolour(find), size + image + b"end"
    shifted = recolour.shifted(body, 120)
    assert recolour.shifted(body, 0) == body
    assert int.from_bytes(shifted[:2], "little") == len(shifted) - 5
    assert shifted[-3:] == b"end"
    assert find(shifted).pictures[0].pixels[:3] == [GREEN, BLUE, RED]


def test_a_turn_goes_all_the_way_round() -> None:
    assert turned(RED, 0) == RED
    assert turned(RED, 360) == RED
    assert turned(RED, -120) == BLUE
    assert turned((90, 90, 90), 120) == (90, 90, 90)


@pytest.mark.parametrize(
    ("recolour", "body", "problem"),
    [
        (PALETTE_SCENE, bytes((0x23, 0)), "unknown palette scene layout"),
        (PALETTE_SCENE, bytes((0x13, 1, 0)), "ends early"),
        (PALETTE_SCENE, bytes((0x13, 0, 1)), "left over"),
        (LAYERED_SCENE, bytes((1, 18, *([0] * 18))), "left over"),
    ],
)
def test_a_body_that_is_not_the_format_is_refused(recolour: Recolour, body: bytes, problem: str) -> None:
    with pytest.raises(ValueError, match=problem):
        recolour.find(body)
