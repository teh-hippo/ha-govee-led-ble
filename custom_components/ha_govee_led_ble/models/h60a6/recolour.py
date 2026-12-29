"""Turning the hue of the H60A6's painted and moving-layer scenes."""

from ...protocol.writers.recolour import Cursor, Found, Recolour, point_layers


def _points(body: bytes) -> Found:
    return point_layers(body, header=(0x50, 0x20), settings=2, count_size=2, tail=10)


# Moving layers, each with its own kind and palette, over one or more backgrounds.

_MOVING_MARKER = 0x50
_PALETTE_AT: dict[int, int] = {1: 14, 5: 3, 7: 3}  # kind: parameter bytes before the colour count
_POINTED_KIND = 2  # holds a counted list of points among its parameters
_BEFORE_POINTS = 3
_AFTER_POINTS = 5


def _moving_layers(body: bytes) -> Found:
    found, cursor = Found(), Cursor(body)
    cursor.expect(_MOVING_MARKER)
    scene = cursor.part(cursor.word())
    layers, backgrounds = scene.byte(), scene.byte()
    for _ in range(backgrounds):
        scene.colour(found)
    scene.skip(1)  # background brightness
    for _ in range(layers):
        layer = scene.part(scene.word())
        kind = layer.byte()
        if kind == _POINTED_KIND:
            layer.skip(_BEFORE_POINTS)
            layer.skip(layer.byte() + _AFTER_POINTS)
        elif kind in _PALETTE_AT:
            layer.skip(_PALETTE_AT[kind])
        else:
            raise ValueError(f"unknown layer kind {kind}")
        for _ in range(layer.byte()):
            layer.colour(found)
        layer.close()
    scene.close()
    cursor.close()
    return found


POINT_LAYERS = Recolour(_points)
MOVING_LAYERS = Recolour(_moving_layers)
