"""Palette effects for the lamp heads."""

from ..vocab import (
    NATIVE_BODY_SUBTYPE,
    EffectKind,
    NativeEffects,
    NativeFamily,
    SizedEffect,
    SizedPaletteVariant,
    Transfer,
)

_FAMILIES = {
    0: NativeFamily(
        EffectKind.SIZED_PALETTE,
        Transfer.BYTE_INDEX,
        NATIVE_BODY_SUBTYPE,
        (
            SizedPaletteVariant(SizedEffect.gradient, "Gradient", 2),
            SizedPaletteVariant(SizedEffect.breathe, "Breathe", 1),
            SizedPaletteVariant(SizedEffect.jumping, "Jumping", 2),
            SizedPaletteVariant(SizedEffect.twinkle, "Twinkle", 1),
            SizedPaletteVariant(SizedEffect.marquee, "Marquee", 2),
            SizedPaletteVariant(SizedEffect.gleam, "Gleam", 2),
            SizedPaletteVariant(SizedEffect.bloom, "Bloom", 2),
            SizedPaletteVariant(SizedEffect.rainbow, "Rainbow", 2),
            SizedPaletteVariant(SizedEffect.graffiti, "Graffiti", 2),
            SizedPaletteVariant(SizedEffect.dripping, "Dripping", 1),
        ),
    )
}

NATIVE = NativeEffects(_FAMILIES)
