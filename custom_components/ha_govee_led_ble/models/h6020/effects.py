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


_FAMILIES = {
    764: NativeFamily(EffectKind.NATIVE_DIY, Transfer.BYTE_INDEX, NATIVE_BODY_SUBTYPE),
    770: NativeFamily(EffectKind.NATIVE_PAINT, Transfer.WORD_INDEX, NATIVE_BODY_SUBTYPE, rewrite_scene=_number_layers),
}

NATIVE = NativeEffects(_FAMILIES)
