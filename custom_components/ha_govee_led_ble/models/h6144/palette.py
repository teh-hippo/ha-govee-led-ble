"""H6144 palette effects."""

from ..authoring import PALETTE_MUSIC
from ..vocab import (
    BLUE,
    GREEN,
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
        PALETTE_MUSIC,
    )
)
