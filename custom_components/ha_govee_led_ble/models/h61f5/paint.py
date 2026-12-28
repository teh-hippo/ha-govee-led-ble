"""H61F5 paint effects."""

from ..vocab import (
    PAINT_BREATHE,
    PAINT_CLOCKWISE,
    PAINT_COUNTER_CLOCKWISE,
    PAINT_CYCLE,
    PAINT_GRADIENT,
    PAINT_TWINKLE,
    PaintSpec,
    Slider,
)

PAINT = PaintSpec(
    addressing="lights",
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
