"""H607C paint effects."""

from ..vocab import (
    PAINT_BREATHE,
    PAINT_CYCLE,
    PAINT_GRADIENT,
    PAINT_TWINKLE,
    PaintSpec,
    PaintStyle,
    Slider,
)

# The keys are the names saved effects and automations store.
PAINT_UP = PaintStyle(9, "clockwise", "Up")
PAINT_DOWN = PaintStyle(10, "counter_clockwise", "Down")

PAINT = PaintSpec(
    background=(255, 255, 255),
    styles=(PAINT_UP, PAINT_DOWN, PAINT_CYCLE, PAINT_GRADIENT, PAINT_TWINKLE, PAINT_BREATHE),
    default_style="clockwise",
    speed=Slider(0, 100, 50),
    brightness=Slider(1, 100, 100),
    background_brightness=None,
    wire_indices=(),
    body=None,
    counts_wrap=False,
)
