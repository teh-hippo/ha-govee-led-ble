"""Native effects on the matrix."""

from ..vocab import NATIVE_BODY_SUBTYPE, EffectKind, NativeEffects, NativeFamily, Transfer

_FAMILIES = {
    764: NativeFamily(EffectKind.NATIVE_DIY, Transfer.BYTE_INDEX, NATIVE_BODY_SUBTYPE),
    770: NativeFamily(EffectKind.NATIVE_PAINT, Transfer.WORD_INDEX, NATIVE_BODY_SUBTYPE),
}

NATIVE = NativeEffects(_FAMILIES)
