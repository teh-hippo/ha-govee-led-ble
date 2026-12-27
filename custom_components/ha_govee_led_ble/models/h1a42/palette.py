"""H1A42 palette effects."""

from ..authoring import PALETTE_MUSIC
from ..vocab import (
    PALETTE_BLINKING,
    PALETTE_CHASE,
    PALETTE_FADE,
    PALETTE_FLOW,
    PALETTE_JUMPING,
    PALETTE_MARQUEE,
    PALETTE_STREAM,
    PaletteSpec,
)

PALETTE = PaletteSpec(
    families=(
        PALETTE_FADE,
        PALETTE_JUMPING,
        PALETTE_BLINKING,
        PALETTE_MARQUEE,
        PALETTE_MUSIC,
        PALETTE_STREAM,
        PALETTE_FLOW,
        PALETTE_CHASE,
    )
)
