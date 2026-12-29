"""Accumulation, paint and palette effects."""

from ..vocab import (
    MUSIC_PALETTE,
    NATIVE_BODY_SUBTYPE,
    PAINT_BREATHE,
    PAINT_CLOCKWISE,
    PAINT_COUNTER_CLOCKWISE,
    PAINT_CYCLE,
    PAINT_GRADIENT,
    PAINT_TWINKLE,
    PALETTE_BLINKING,
    PALETTE_FADE,
    PALETTE_FLOW,
    PALETTE_JUMPING,
    PALETTE_MARQUEE,
    PALETTE_STREAM,
    EffectKind,
    NativeEffects,
    NativeFamily,
    NativePreset,
    PaintSpec,
    PaletteSpec,
    Slider,
    Transfer,
)
from .accumulation import AccumulationBody, read

PAINT = PaintSpec(
    background=(255, 255, 255),
    styles=(PAINT_CLOCKWISE, PAINT_COUNTER_CLOCKWISE, PAINT_CYCLE, PAINT_GRADIENT, PAINT_TWINKLE, PAINT_BREATHE),
    default_style="clockwise",
    speed=Slider(0, 100, 50),
    brightness=Slider(1, 100, 100),
    background_brightness=None,
    wire_indices=(),
    body=None,
    counts_wrap=True,
)

PALETTE = PaletteSpec(
    families=(
        PALETTE_FADE.offer(
            "whole",
            "sections",
            "cycle",
            colours=(1, 8),
            combines=True,
            speed_default=50,
            start="whole",
            style_label="Style",
        ),
        PALETTE_JUMPING.offer(
            "whole",
            "cycle",
            colours=(1, 8),
            combines=True,
            speed_default=50,
            start="whole",
            style_label="Style",
        ),
        PALETTE_BLINKING.offer(
            "whole",
            "cycle",
            colours=(1, 8),
            combines=True,
            speed_default=50,
            start="whole",
            style_label="Style",
        ),
        PALETTE_MARQUEE.offer(
            "all",
            "gathered",
            "dispersive",
            colours=(1, 8),
            combines=True,
            speed_default=50,
            start="all",
            style_label="Style",
        ),
        PALETTE_STREAM.offer(
            "clockwise",
            "counter_clockwise",
            colours=(1, 8),
            combines=True,
            speed_default=50,
            start="clockwise",
            style_label="Style",
        ),
        PALETTE_FLOW.offer(
            "clockwise",
            "counter_clockwise",
            colours=(1, 8),
            combines=True,
            speed_default=50,
            start="clockwise",
            style_label="Style",
        ),
    ),
    basic_speed_min=1,
    combined_speed_min=0,
    combined_max=4,
    default_colours=MUSIC_PALETTE,
    start_effect=0,
)

_FAMILIES = {
    948: NativeFamily(EffectKind.ACCUMULATION, Transfer.BYTE_INDEX, NATIVE_BODY_SUBTYPE, read=read, marked=False)
}

_PRESETS = (
    NativePreset(0, "Stacking1", 948, AccumulationBody(50, 1, False, MUSIC_PALETTE)),
    NativePreset(1, "Stacking2", 948, AccumulationBody(50, 1, True, MUSIC_PALETTE)),
)

NATIVE = NativeEffects(_FAMILIES, _PRESETS, start=0, first_section=None, second_section=None)
