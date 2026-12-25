"""Palette effects for the bulb string."""

from ..vocab import (
    PALETTE_BLINKING,
    PALETTE_FADE,
    PALETTE_FLOW,
    PALETTE_JUMPING,
    PALETTE_MARQUEE,
    PALETTE_STREAM,
    STANDARD_PALETTE,
    PaletteFamily,
    PaletteSubstyle,
    replace,
)


def _family(code: int, key: str, label: str, *variants: int, second_min: int = 1) -> PaletteFamily:
    return PaletteFamily(
        code,
        key,
        label,
        tuple(
            PaletteSubstyle(value, str(index), str(index), 1 if index == 1 else second_min)
            for index, value in enumerate(variants, 1)
        ),
        supports_multi=False,
        layout="bulb",
    )


PALETTE = replace(
    STANDARD_PALETTE,
    families=(
        PALETTE_FADE,
        PALETTE_JUMPING,
        PALETTE_BLINKING,
        PALETTE_MARQUEE,
        PALETTE_FLOW,
        PALETTE_STREAM,
        _family(12, "retrace", "Retrace", 5),
        _family(13, "spray", "Spray", 1, 2),
        _family(14, "streamer", "Streamer", 0, 1, second_min=2),
        _family(15, "glimmer", "Glimmer", 1),
        replace(_family(16, "star_flash", "Star Flash", 3), secondary_bounds=(1, 1), secondary_default=(0, 0, 255)),
        _family(17, "pile_up", "Pile Up", 0, 1, second_min=2),
    ),
)
