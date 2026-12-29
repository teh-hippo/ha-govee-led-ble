"""Turning the hue of the H70B1's pictured and paired-effect scenes."""

from collections import Counter

from ...protocol.converters import Rgb
from ...protocol.writers.recolour import Cursor, Found, Recolour, by_frequency, read_picture

# The same shape where a main and sub effect number choose the parameters.

_PAIRED_MARKER = 0x19
_PAIRED: dict[tuple[int, int], int] = {  # (main, sub): parameter bytes
    (1, 3): 2,
    (1, 4): 3,
    (2, 1): 6,
    (3, 3): 2,
    (3, 4): 2,
    (5, 5): 3,
    (6, 1): 2,
    (7, 1): 1,
    (7, 2): 3,
}
_SHAPED = (2, 1)
_SHAPE_POSITIONED = 0x0B  # its third parameter when a shape and position follow


def _paired(body: bytes) -> Found:
    found, cursor = Found(), Cursor(body)
    cursor.expect(_PAIRED_MARKER)
    effect = cursor.part(cursor.word())
    pair = (effect.byte(), effect.byte())
    if pair not in _PAIRED:
        raise ValueError(f"unknown effect {pair}")
    parameters = effect.part(_PAIRED[pair])
    if pair == _SHAPED:
        parameters.skip(2)
        parameters.expect(_SHAPE_POSITIONED)
    for _ in range(effect.byte()):
        effect.colour(found)
    effect.close()
    cursor.close()
    return found


# Pictures over a background: one list of picture and text layers.

_PICTURE_MARKER = 0x18
_PICTURE_LAYER = 0
_TEXT_LAYER = 2
_LAYER_TAIL = 6


def _picture_layers(body: bytes) -> Found:
    found, cursor = Found(), Cursor(body)
    cursor.expect(_PICTURE_MARKER)
    background = cursor.colour(found, listed=False)
    cursor.skip(2)
    pixels: Counter[Rgb] = Counter()
    for _ in range(cursor.byte()):
        layer_length = cursor.at
        layer = cursor.part(cursor.word())
        kind = layer.byte()
        if kind == _PICTURE_LAYER:
            image_length = layer.at
            image = layer.part(layer.word())
            pixels.update(read_picture(found, image, image_length, layer_length).pixels)
        elif kind == _TEXT_LAYER:
            layer.skip(1)  # text setting
            layer.skip(layer.byte())  # the words
            colour = layer.colour(found, listed=False)
            pixels.update([layer.colour(found, listed=False), colour])  # the text's background counts first
            layer.skip(1)  # background setting
        else:
            raise ValueError(f"unknown layer kind {kind}")
        layer.skip(_LAYER_TAIL)
        layer.close()
    cursor.close()
    found.listed = [background, *by_frequency(pixels)]
    return found


PAIRED_EFFECT = Recolour(_paired)
PICTURE_LAYERS = Recolour(_picture_layers)
