"""Palette, drawing and grouped effects for the bulb string."""

from ..vocab import (
    BLUE,
    GROUPED_BODY_SUBTYPE,
    NATIVE_BODY_SUBTYPE,
    EffectKind,
    NativeEffects,
    NativeFamily,
    PaletteSpec,
    PaletteSubstyle,
    Transfer,
)
from .grouped import rewrite_scene
from .palette import ChromaticFamily, Effect, set_speed

_UP = PaletteSubstyle(3, "up", "Up")

_DOWN = PaletteSubstyle(4, "down", "Down")

_CYCLE = PaletteSubstyle(9, "cycle", "Cycle")

_SPREAD = PaletteSubstyle(7, "spread", "Spread")

_GATHER = PaletteSubstyle(8, "gather", "Gather")

_MEDIUM = PaletteSubstyle(2, "medium", "Medium")


def _palette(
    code: int,
    label: str,
    effect: int,
    style: int = 0,
    *,
    variants: tuple[PaletteSubstyle, ...] = (PaletteSubstyle(0, "default", "Default"),),
    bounds: tuple[int, int] = (2, 8),
    speed_min: int = 0,
    speed_default: int = 50,
    grouped: bool = False,
    background: bool = False,
    switch: str | None = None,
    enabled: bool = False,
    width: int | None = None,
) -> ChromaticFamily:
    return ChromaticFamily(
        code,
        label.lower().replace(" ", "_"),
        label,
        variants,
        effect=effect,
        style=style,
        speed_min=speed_min,
        speed_default=speed_default,
        grouped=grouped,
        switch=switch,
        enabled=enabled,
        width=width or 2,
        adjustable_width=effect == Effect.dyeing and width is None,
        palette_min=bounds[0],
        palette_max=bounds[1],
        secondary_bounds=(1, 1) if background else None,
        secondary_default=BLUE if background else None,
        supports_multi=False,
    )


_FAMILIES = {
    891: NativeFamily(EffectKind.DRAWING, Transfer.BYTE_INDEX, NATIVE_BODY_SUBTYPE, set_speeds=set_speed, marked=True),
    892: NativeFamily(
        EffectKind.GROUPED, Transfer.WORD_INDEX, GROUPED_BODY_SUBTYPE, rewrite_scene=rewrite_scene, marked=True
    ),
    894: NativeFamily(EffectKind.PALETTE, Transfer.BYTE_INDEX, NATIVE_BODY_SUBTYPE, set_speeds=set_speed, marked=True),
    895: NativeFamily(EffectKind.PALETTE, Transfer.BYTE_INDEX, NATIVE_BODY_SUBTYPE, set_speeds=set_speed, marked=True),
}

PALETTE = PaletteSpec(
    families=(
        _palette(10, "Dyeing", Effect.dyeing, variants=(_UP, _DOWN, _CYCLE), speed_min=1),
        # Keep saved editor IDs separate from other bulb strings' overlapping wire codes.
        _palette(101, "Fade 1", Effect.fade, 1, grouped=True),
        _palette(102, "Fade 2", Effect.fade, 2),
        _palette(
            103,
            "Rainbow 1",
            Effect.rainbow,
            1,
            variants=(
                PaletteSubstyle(1, "clockwise", "Clockwise"),
                PaletteSubstyle(2, "counterclockwise", "Counterclockwise"),
            ),
        ),
        _palette(104, "Rainbow 2", Effect.rainbow, 2, bounds=(2, 3), grouped=True, speed_default=70),
        _palette(118, "Rainbow 3", Effect.rainbow, 3, bounds=(2, 5), grouped=True, speed_default=70),
        _palette(105, "Flowing 1", Effect.flowing, variants=(_DOWN, _UP), enabled=True, grouped=True),
        _palette(106, "Flowing 2", Effect.flowing, variants=(_CYCLE,), grouped=True),
        _palette(112, "Twinkle 1", Effect.twinkle, variants=(_DOWN,), bounds=(1, 8), enabled=True, grouped=True),
        _palette(113, "Twinkle 2", Effect.twinkle, variants=(_UP,), bounds=(1, 8)),
        _palette(110, "Dyeing 1", Effect.dyeing, variants=(_DOWN, _UP), speed_min=1, width=2, grouped=True),
        _palette(111, "Dyeing 2", Effect.dyeing, variants=(_CYCLE,), speed_min=1, width=3),
        _palette(
            107,
            "Star Flash 1",
            Effect.star_flash,
            1,
            variants=(_MEDIUM, PaletteSubstyle(1, "low", "Low"), PaletteSubstyle(3, "high", "High")),
            bounds=(1, 8),
            speed_min=1,
            background=True,
        ),
        _palette(
            108,
            "Star Flash 2",
            Effect.star_flash,
            2,
            variants=(_MEDIUM,),
            bounds=(1, 8),
            speed_min=1,
            background=True,
        ),
        _palette(109, "Firefly", Effect.firefly, speed_default=70),
        _palette(116, "Fire", Effect.fire, variants=(_UP, _DOWN), bounds=(1, 8), grouped=True),
        _palette(114, "Glow 1", Effect.glow, 1, bounds=(2, 4), grouped=True),
        _palette(115, "Glow 2", Effect.glow, 2),
        _palette(117, "Floating Mist", Effect.mist, bounds=(1, 8), background=True),
        _palette(119, "Stretch", Effect.stretch, speed_min=1),
        _palette(120, "Cover", Effect.cover, speed_min=1, grouped=True),
        _palette(
            121,
            "Colour Wall",
            Effect.colour_wall,
            variants=(
                PaletteSubstyle(5, "both", "Both directions"),
                _UP,
                _DOWN,
                PaletteSubstyle(6, "random", "Random"),
            ),
            bounds=(1, 5),
            speed_min=1,
            speed_default=100,
            grouped=True,
        ),
        _palette(122, "Separation 1", Effect.separation, variants=(_SPREAD,), bounds=(1, 8), speed_min=1, enabled=True),
        _palette(123, "Separation 2", Effect.separation, variants=(_GATHER,), bounds=(1, 8), speed_min=1),
        _palette(
            50,
            "Separation",
            Effect.separation,
            variants=(_SPREAD, _GATHER, PaletteSubstyle(10, "left", "Left"), PaletteSubstyle(11, "right", "Right")),
            bounds=(1, 8),
            speed_min=1,
            switch="Brightness change",
            enabled=True,
        ),
        _palette(51, "Flowing", Effect.flowing, variants=(_DOWN, _UP, _CYCLE), switch="Colourful", enabled=True),
        _palette(53, "Mist", Effect.mist, bounds=(1, 8), switch="Colourful", background=True),
        _palette(
            54,
            "Twinkle",
            Effect.twinkle,
            variants=(_UP, _DOWN),
            bounds=(1, 8),
            switch="Synchronise",
            background=True,
        ),
    ),
)

NATIVE = NativeEffects(_FAMILIES)
