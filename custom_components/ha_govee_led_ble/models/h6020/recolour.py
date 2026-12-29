"""Turning the hue of the H6020's matrix animations and pictured scenes."""

from collections import Counter

from ...protocol.converters import Rgb
from ...protocol.writers.recolour import Cursor, Found, Recolour, by_frequency, read_picture

# Matrix animations: a length, a kind, that kind's parameters and one palette.  Some kinds hold one further colour among
# the parameters, which turns with the palette and counts whatever it is.

_SPRITES: dict[int, tuple[int, int | None]] = {  # kind: parameter bytes, offset of the further colour
    7: (4, 1),
    8: (4, 1),
    9: (2, None),
    13: (5, None),
    15: (5, None),
    17: (2, None),
    18: (7, 4),
    19: (5, 2),
    20: (2, None),
    21: (3, None),
}


def _sprite(body: bytes) -> Found:
    found, cursor = Found(), Cursor(body)
    effect = cursor.part(cursor.word())
    kind = effect.byte()
    if kind not in _SPRITES:
        raise ValueError(f"unknown matrix animation {kind}")
    size, further = _SPRITES[kind]
    parameters = effect.part(size)
    if further is not None:
        parameters.skip(further)
        found.unfiltered.append(parameters.colour(found, listed=False))
    for _ in range(effect.byte()):
        effect.colour(found)
    effect.close()
    cursor.close()
    return found


# Pictures in three groups, inside one length.

_GROUPED_KIND = 22
_PICTURE_GROUPS = 3
_GROUP_SETTINGS = 2
_RECORD_TAIL = 8
_GROUP_COUNT_ORDER = (0, 2, 1)  # the order the groups' pixels are counted in, which settles equal counts


def _grouped_pictures(body: bytes) -> Found:
    found, cursor = Found(), Cursor(body)
    scene = cursor.part(cursor.word())
    scene.expect(_GROUPED_KIND)
    background = scene.colour(found, listed=False)
    scene.skip(_GROUP_SETTINGS)
    groups: list[list[Rgb]] = []
    for _ in range(_PICTURE_GROUPS):
        pixels: list[Rgb] = []
        for _ in range(scene.byte()):
            record_length = scene.at
            record = scene.part(scene.word())
            record.skip(1)  # drawing target
            image_length = record.at
            image = record.part(record.word())
            pixels += read_picture(found, image, image_length, record_length, 0).pixels
            record.skip(_RECORD_TAIL)
            record.close()
        groups.append(pixels)
    scene.close()
    cursor.close()
    counted = Counter(pixel for group in _GROUP_COUNT_ORDER for pixel in groups[group])
    counted[background] += 1
    found.listed = by_frequency(counted)
    return found


MATRIX_ANIMATION = Recolour(_sprite)
GROUPED_PICTURES = Recolour(_grouped_pictures)
