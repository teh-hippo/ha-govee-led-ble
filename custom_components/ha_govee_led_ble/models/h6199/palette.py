"""H6199 palette effects."""

from ..authoring import PALETTE_MUSIC
from ..vocab import (
    BLUE,
    GREEN,
    MUSIC_PALETTE,
    PALETTE_BLINKING,
    PALETTE_CHASE,
    PALETTE_FADE,
    PALETTE_FLOW,
    PALETTE_JUMPING,
    PALETTE_MARQUEE,
    PALETTE_STREAM,
    RED,
    PaletteSpec,
)

PALETTE = PaletteSpec(
    families=(
        PALETTE_FADE.offer("whole", "sections", "cycle", colours=(1, 8), combines=True, speed_default=50),
        PALETTE_JUMPING.offer("whole", "cycle", colours=(1, 8), combines=True, speed_default=50),
        PALETTE_BLINKING.offer("whole", "sections", "cycle", colours=(1, 8), combines=True, speed_default=50),
        PALETTE_MARQUEE.offer("all", "gathered", "dispersive", colours=(1, 8), combines=True, speed_default=50),
        PALETTE_STREAM.offer("clockwise", "counter_clockwise", colours=(1, 8), combines=True, speed_default=50),
        PALETTE_FLOW.offer("clockwise", "counter_clockwise", colours=(1, 8), combines=True, speed_default=50),
        PALETTE_CHASE.offer(
            "default", colours=(1, 3), combines=False, speed_default=100, colours_default=(RED, GREEN, BLUE)
        ),
        PALETTE_MUSIC.offer(
            "rhythm", "spectrum", "rolling", colours=(1, 8), combines=False, fixed_speed=50, speed_default=50
        ),
    ),
    basic_speed_min=1,
    combined_speed_min=0,
    combined_max=4,
    default_colours=MUSIC_PALETTE,
)
