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
    replace,
)

PALETTE = PaletteSpec(
    families=(
        PALETTE_FADE,
        PALETTE_JUMPING,
        PALETTE_BLINKING,
        PALETTE_MARQUEE,
        PALETTE_STREAM,
        PALETTE_FLOW,
        replace(PALETTE_CHASE, speed_default=100, colours_default=(RED, GREEN, BLUE)),
        replace(PALETTE_MUSIC, fixed_speed=50),
    ),
    basic_speed_min=1,
    combined_speed_min=0,
    combined_max=4,
    default_colours=MUSIC_PALETTE,
)
