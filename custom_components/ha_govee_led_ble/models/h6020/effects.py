"""Native effects on the matrix."""

from ...protocol.frame import parse_exact, schema_root, serialize
from ..vocab import NATIVE_BODY_SUBTYPE, EffectKind, NativeEffects, NativeFamily, Transfer


def _number_layers(body: bytes) -> bytes:
    """A painted scene's layers, numbered in the order each group holds them."""
    drawing = parse_exact(schema_root("h6020").RasterDrawing, body)
    graffiti = drawing.effect.body
    for group in (graffiti.top, graffiti.middle, graffiti.bottom):
        for number, layer in enumerate(group.layers, 1):
            layer.record.ordinal = number
    return serialize(drawing, len(body))


LARGE_PACKET_GAP = 0.015  # seconds before each write of a large-packet upload


def _sprite_speed(body: bytes, speed: int) -> bytes:
    scene = parse_exact(schema_root("h6020").SpriteScene, body)
    scene.speed = speed
    return serialize(scene, len(body))


def _painted_speeds(body: bytes, option: tuple[int, int, tuple[tuple[int, int, int], ...]]) -> bytes:
    """Each layer that follows the scene keeps its proportion of the chosen speed, to the nearest whole byte."""
    speed, default, layers = option
    drawing = parse_exact(schema_root("h6020").RasterDrawing, body)
    graffiti = drawing.effect.body
    groups = (graffiti.top, graffiti.middle, graffiti.bottom)
    for group, layer, value in layers:
        groups[group].layers[layer].record.speed = (2 * speed * value + default) // (2 * default) % 256
    return serialize(drawing, len(body))


_FAMILIES = {
    764: NativeFamily(
        EffectKind.NATIVE_DIY,
        Transfer.BYTE_INDEX,
        NATIVE_BODY_SUBTYPE,
        set_speeds=_sprite_speed,
        writes_default_speed=True,
    ),
    770: NativeFamily(
        EffectKind.NATIVE_PAINT,
        Transfer.WORD_INDEX,
        NATIVE_BODY_SUBTYPE,
        set_speeds=_painted_speeds,
        writes_default_speed=True,
        rewrite_scene=_number_layers,
        before_write_interval=LARGE_PACKET_GAP,
    ),
}

NATIVE = NativeEffects(_FAMILIES)
