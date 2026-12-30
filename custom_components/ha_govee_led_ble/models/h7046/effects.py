"""Palette effects for the bulb string."""

from ...protocol.writers.effect_bodies import Subtype
from ..authoring import SAME_FAMILIES
from ..vocab import (
    BLUE,
    PaletteSpec,
    PaletteSubstyle,
)
from .music import MUSIC_PALETTE
from .palette import ChromaticFamily, Effect

_UP = PaletteSubstyle(3, "up", "Up", motion="up")

_DOWN = PaletteSubstyle(4, "down", "Down", motion="down")

_CYCLE = PaletteSubstyle(9, "cycle", "Cycle")

_SPREAD = PaletteSubstyle(7, "spread", "Diffuse")

_GATHER = PaletteSubstyle(8, "gather", "Gather")

_MEDIUM = PaletteSubstyle(2, "medium", "Medium")


def _palette(
    code: int,
    key: str,
    label: str,
    effect: int,
    style: int = 0,
    *,
    substyles: tuple[PaletteSubstyle, ...] = (PaletteSubstyle(0, "default", "Default"),),
    bounds: tuple[int, int] = (2, 8),
    speed_min: int = 0,
    speed_default: int = 50,
    grouped: bool = False,
    background: bool = False,
    switch: str | None = None,
    enabled: bool = False,
    width: int | None = None,
    style_label: str = "Style",
) -> ChromaticFamily:
    return ChromaticFamily(
        code,
        key,
        label,
        substyles,
        start_style=substyles[0].code,
        effect=effect,
        style=style,
        speed_min=speed_min,
        speed_max=100,
        speed_default=speed_default,
        rate="speed",
        grouped=grouped,
        switch=switch,
        enabled=enabled,
        width=width or 2,
        adjustable_width=effect == Effect.dyeing and width is None,
        palette_min=bounds[0],
        palette_max=bounds[1],
        secondary_bounds=(1, 1) if background else None,
        secondary_default=BLUE if background else None,
        secondary_label="Background color" if background else None,
        supports_multi=False,
        style_label=style_label,
    )


PALETTE = PaletteSpec(
    own_subtype=Subtype.native_layers,
    families=(
        # Keep saved editor IDs separate from other bulb strings' overlapping wire codes.
        _palette(101, "fade_1", "Gradient 1", Effect.fade, 1, grouped=True),
        _palette(102, "fade_2", "Gradient 2", Effect.fade, 2),
        _palette(
            103,
            "rainbow_1",
            "Rainbow 1",
            Effect.rainbow,
            1,
            substyles=(
                PaletteSubstyle(1, "clockwise", "Clockwise"),
                PaletteSubstyle(2, "counterclockwise", "Counterclockwise"),
            ),
        ),
        _palette(104, "rainbow_2", "Rainbow 2", Effect.rainbow, 2, bounds=(2, 3), grouped=True, speed_default=70),
        _palette(118, "rainbow_3", "Rainbow 3", Effect.rainbow, 3, bounds=(2, 5), grouped=True, speed_default=70),
        _palette(
            105, "flowing_1", "Flowing Light 1", Effect.flowing, substyles=(_DOWN, _UP), enabled=True, grouped=True
        ),
        _palette(106, "flowing_2", "Flowing Light 2", Effect.flowing, substyles=(_CYCLE,), grouped=True),
        _palette(
            112, "twinkle_1", "Dream 1", Effect.twinkle, substyles=(_DOWN,), bounds=(1, 8), enabled=True, grouped=True
        ),
        _palette(113, "twinkle_2", "Dream 2", Effect.twinkle, substyles=(_UP,), bounds=(1, 8)),
        _palette(
            110, "dyeing_1", "Smudge 1", Effect.dyeing, substyles=(_DOWN, _UP), speed_min=1, width=2, grouped=True
        ),
        _palette(111, "dyeing_2", "Smudge 2", Effect.dyeing, substyles=(_CYCLE,), speed_min=1, width=3),
        _palette(
            107,
            "star_flash_1",
            "Star 1",
            Effect.star_flash,
            1,
            substyles=(_MEDIUM, PaletteSubstyle(1, "low", "Small"), PaletteSubstyle(3, "high", "Large")),
            style_label="Density",
            bounds=(1, 8),
            speed_min=1,
            background=True,
        ),
        _palette(
            108,
            "star_flash_2",
            "Star 2",
            Effect.star_flash,
            2,
            substyles=(_MEDIUM,),
            bounds=(1, 8),
            speed_min=1,
            background=True,
        ),
        _palette(109, "firefly", "Firefly", Effect.firefly, speed_default=70),
        _palette(116, "fire", "Fire", Effect.fire, substyles=(_UP, _DOWN), bounds=(1, 8), grouped=True),
        _palette(114, "glow_1", "Gleam 1", Effect.glow, 1, bounds=(2, 4), grouped=True),
        _palette(115, "glow_2", "Gleam 2", Effect.glow, 2),
        _palette(117, "floating_mist", "Floating Mist", Effect.mist, bounds=(1, 8), background=True),
        _palette(119, "stretch", "Flexing", Effect.stretch, speed_min=1),
        _palette(120, "cover", "Cover", Effect.cover, speed_min=1, grouped=True),
        _palette(
            121,
            "colour_wall",
            "Graffiti",
            Effect.colour_wall,
            substyles=(
                PaletteSubstyle(5, "both", "Two-way", motion="both"),
                _UP,
                _DOWN,
                PaletteSubstyle(6, "random", "Random"),
            ),
            bounds=(1, 5),
            speed_min=1,
            speed_default=100,
            grouped=True,
        ),
        _palette(
            122,
            "separation_1",
            "Separation 1",
            Effect.separation,
            substyles=(_SPREAD,),
            bounds=(1, 8),
            speed_min=1,
            enabled=True,
        ),
        _palette(
            123, "separation_2", "Separation 2", Effect.separation, substyles=(_GATHER,), bounds=(1, 8), speed_min=1
        ),
        _palette(
            50,
            "separation",
            "Separation",
            Effect.separation,
            substyles=(_SPREAD, _GATHER, PaletteSubstyle(10, "left", "Left"), PaletteSubstyle(11, "right", "Right")),
            bounds=(1, 8),
            speed_min=1,
            switch="Progressive Brightness",
            enabled=True,
        ),
        _palette(
            51,
            "flowing",
            "Flowing Light",
            Effect.flowing,
            substyles=(_DOWN, _UP, _CYCLE),
            switch="Colorful",
            enabled=True,
        ),
        _palette(
            10, "dyeing", "Smudge", Effect.dyeing, substyles=(_UP, _DOWN, _CYCLE), speed_min=1, style_label="Direction"
        ),
        _palette(
            53, "mist", "Floating Mist (advanced)", Effect.mist, bounds=(1, 8), switch="Colorful", background=True
        ),
        _palette(
            54,
            "twinkle",
            "Dream",
            Effect.twinkle,
            substyles=(_UP, _DOWN),
            bounds=(1, 8),
            switch="Sync",
            background=True,
        ),
    ),
    combined_speed_min=0,
    combined_speed_max=100,
    combined_max=4,
    default_colours=MUSIC_PALETTE,
    start_effect=101,
    combined_families=SAME_FAMILIES,
)
