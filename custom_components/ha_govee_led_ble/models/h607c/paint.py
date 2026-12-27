"""H607C paint effects."""

from ..vocab import (
    PAINT_BREATHE,
    PAINT_CLOCKWISE,
    PAINT_COUNTER_CLOCKWISE,
    PAINT_CYCLE,
    PAINT_GRADIENT,
    PAINT_TWINKLE,
    PaintSpec,
)

PAINT = PaintSpec(
    addressing="lights",
    background=(255, 255, 255),
    styles=(PAINT_CLOCKWISE, PAINT_COUNTER_CLOCKWISE, PAINT_CYCLE, PAINT_GRADIENT, PAINT_TWINKLE, PAINT_BREATHE),
    brightness_bounds=(1, 100),
)
