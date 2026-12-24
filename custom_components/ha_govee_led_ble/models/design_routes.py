"""Bind declared design editors to their authoring data and upload families."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from . import outdoor_lights
from .authoring import (
    BAR_PALETTE,
    PAIRED_BAR_PALETTE,
    PHYSICAL_IC_PAINT,
    WHOLE_BASIC_FAMILIES,
    WHOLE_LIGHT_PALETTE,
    resolve_palette,
)
from .layer_patterns import BULB_RIBBON, bulb_spin_layers, rgbic_variants
from .layered_presets import rgbic_layered_presets
from .normal_presets import normal_presets
from .vocab import (
    BLUE,
    CYAN,
    GREEN,
    GROUPED_BODY_SUBTYPE,
    MUSIC_PALETTE,
    NATIVE_BODIES,
    NATIVE_BODY_SUBTYPE,
    ORANGE,
    PALETTE_BLINKING,
    PALETTE_CHASE,
    PALETTE_FADE,
    PALETTE_FLOW,
    PALETTE_JUMPING,
    PALETTE_MARQUEE,
    PALETTE_MUSIC,
    PALETTE_STREAM,
    RED,
    STANDARD_PALETTE,
    STRIP_NON_MUSIC_FAMILIES,
    VIOLET,
    YELLOW,
    ChromaticFamily,
    ChromaticPalette,
    EffectKind,
    LayeredAreaSpec,
    LayeredMovementSpec,
    LayeredPreset,
    NativeFamily,
    NativePreset,
    PaintSpec,
    PaintStyle,
    PaletteFamily,
    PaletteSpec,
    PaletteSubstyle,
    QuantitySelection,
    RandomSelection,
    SizedEffect,
    SizedPaletteVariant,
    Transfer,
    brightness_block,
    preset_layer,
)

if TYPE_CHECKING:
    from .product import Menu, Resolved


@dataclass(frozen=True, slots=True)
class Editors:
    paint: PaintSpec | None = None
    palette: PaletteSpec | None = None
    layered_presets: tuple[LayeredPreset, ...] = ()
    native_presets: tuple[NativePreset, ...] = ()
    native_families: Mapping[int, NativeFamily] = field(default_factory=dict)
    default_effect_families: frozenset[str] | None = None


def _stock_layers(editor: Menu) -> tuple[LayeredPreset, ...]:
    match editor.options.get("recipe"):
        case "outdoor":
            return outdoor_lights.LAYERED_PRESETS
        case "spin_four":
            return (
                LayeredPreset(
                    17, "Spin 1", "advanced", bulb_spin_layers((3, 1, 3, 1), brightness_order=2), scene_code=510
                ),
                LayeredPreset(
                    18, "Spin 2", "advanced", bulb_spin_layers((1, 3, 1, 3), brightness_order=2), scene_code=510
                ),
                LayeredPreset(19, "Ribbon", "advanced", BULB_RIBBON, scene_code=509),
            )
        case "spin_five":
            return (
                LayeredPreset(17, "Spin 1", "advanced", bulb_spin_layers((3, 1, 3, 1, 3)), scene_code=508),
                LayeredPreset(18, "Spin 2", "advanced", bulb_spin_layers((1, 3, 1, 3, 1)), scene_code=508),
                LayeredPreset(19, "Ribbon", "advanced", BULB_RIBBON, scene_code=509),
            )
    return ()


def _layers(editor: Menu, lights: int | None) -> tuple[LayeredPreset, ...]:
    if editor.name == "stock_layers":
        return _stock_layers(editor)
    if lights is None or lights < 1:
        return ()
    if editor.name == "grouped_meteors_layers":
        from .h66a0.presets import template_seeds  # noqa: PLC0415 - the product imports the design binder.

        return template_seeds(lights)
    if editor.name == "rgbic_layers" or editor.options.get("recipe") == "rgbic":
        presets = rgbic_layered_presets(lights)
        return rgbic_variants(presets, lights) if editor.options.get("variants") else presets
    return normal_presets(lights)


def _palettes(editor: Menu, menus: Mapping[str, Menu]) -> PaletteSpec:
    options = editor.options
    if "grouped" in menus:
        return _CHROMATIC_PALETTE
    if "accumulation" in menus:
        return _ACCUMULATION_PALETTE
    if "grouped_meteors_layers" in menus:
        return _METEOR_PALETTE
    if "drawing" in menus:
        return _GRID_PALETTE
    if options.get("sections"):
        return _SECTIONS_PALETTE
    if options.get("retain_native_parameters"):
        return _BULB_PALETTE
    stock = menus.get("stock_layers")
    if stock and stock.options.get("resize") is False:
        return replace(STANDARD_PALETTE, families=STRIP_NON_MUSIC_FAMILIES, combined_speed_min=1)
    if stock and stock.options.get("recipe") == "outdoor":
        return outdoor_lights.PALETTE
    match options.get("profile"):
        case "string":
            return _EXTENDED_STRING_PALETTE if options.get("extended") else _STRING_PALETTE
        case "early_strip":
            families = (PALETTE_FADE, PALETTE_JUMPING, PALETTE_BLINKING, PALETTE_MARQUEE, PALETTE_MUSIC)
            if options.get("combined") or options.get("eight_colours"):
                return PaletteSpec(families=families)
            return PaletteSpec(
                families=tuple(replace(family, palette_max=4) for family in families),
                default_colours=MUSIC_PALETTE[:4],
            )
        case "bar":
            return BAR_PALETTE
        case "paired_bar":
            return PAIRED_BAR_PALETTE
        case "programme":
            return _PROGRAMME_PALETTE
        case "floor":
            return _FLOOR_PALETTE
        case "whole":
            return _WHOLE_PALETTE
        case "bulb":
            return WHOLE_LIGHT_PALETTE
    if options.get("speed_min") == 0:
        return PaletteSpec(families=WHOLE_BASIC_FAMILIES, basic_speed_min=0, combined_speed_min=0)
    palette = STANDARD_PALETTE
    if options.get("combined_speed_min") == 1:
        palette = replace(palette, combined_speed_min=1)
    if options.get("hide_music_rate"):
        music_families = tuple(
            replace(family, fixed_speed=50) if family is PALETTE_MUSIC else family for family in palette.families
        )
        palette = replace(palette, families=music_families)
    return palette


def bind_designs(model: Resolved) -> Editors:
    """Bind only the editors admitted by the resolved product."""
    menus = {design.editor.name: design.editor for design in model.designs}
    effects = model.effects
    paint = PHYSICAL_IC_PAINT if "paint" in menus else None
    palette = resolve_palette(_palettes(menus["palettes"], menus)) if "palettes" in menus else None
    layered = next(
        (_layers(design.editor, model.lights) for design in model.designs if EffectKind.LAYERED in design.kinds),
        (),
    )
    families: dict[int, NativeFamily] = {}
    presets: tuple[NativePreset, ...] = ()
    if "native_diy" in menus:
        families.update(_CEILING_NATIVE_FAMILIES)
        presets = _CEILING_NATIVE_PRESETS
        if paint:
            paint = _CEILING_PAINT
    if "dual_section" in menus:
        families.update(_DUAL_NATIVE_FAMILIES)
        presets = _DUAL_NATIVE_PRESETS
    if "accumulation" in menus:
        families.update(_ACCUMULATION_NATIVE_FAMILIES)
        presets = _ACCUMULATION_NATIVE_PRESETS
        if paint:
            paint = _ACCUMULATION_PAINT
        if "stock_layers" in menus:
            layered = _ACCUMULATION_LAYERED_PRESETS
    if "sized_palette" in menus:
        families.update(_SIZED_NATIVE_FAMILIES)
    if "grouped" in menus:
        families.update(_CHROMATIC_NATIVE_FAMILIES)
    if EffectKind.SPATIAL in effects and effects[EffectKind.SPATIAL].encoding == "matrix_motion":
        families.update(_MATRIX_NATIVE_FAMILIES)
    defaults = frozenset({"video"}) if any(menu.options.get("video_only") for menu in menus.values()) else None
    return Editors(paint, palette, layered, presets, families, defaults)


_COLOURS = ((255, 0, 0), (0, 255, 0))

_FIRST = (
    ("Temperature", NATIVE_BODIES.Section(1, parameter=100, kelvin=1700)),
    ("Fade", NATIVE_BODIES.Section(4, palette=_COLOURS)),
    ("Breathe", NATIVE_BODIES.Section(2, palette=_COLOURS)),
    ("Blink", NATIVE_BODIES.Section(3, palette=_COLOURS)),
)

_SECOND = (
    ("Temperature", NATIVE_BODIES.Section(15, parameter=100, kelvin=1700)),
    ("Fade 1", NATIVE_BODIES.Section(1, palette=_COLOURS, parameter=1)),
    ("Fade 2", NATIVE_BODIES.Section(1, palette=_COLOURS, parameter=2)),
    ("Jump 1", NATIVE_BODIES.Section(2, palette=_COLOURS, parameter=1)),
    ("Jump 2", NATIVE_BODIES.Section(2, palette=_COLOURS, parameter=2)),
    ("Breathe 1", NATIVE_BODIES.Section(11, palette=_COLOURS, parameter=255)),
    ("Breathe 2", NATIVE_BODIES.Section(11, palette=_COLOURS, parameter=3, flag=1)),
    ("Chase", NATIVE_BODIES.Section(3, palette=_COLOURS, parameter=1)),
    ("Flow", NATIVE_BODIES.Section(5, palette=_COLOURS, parameter=1)),
    ("Stream", NATIVE_BODIES.Section(4, palette=_COLOURS, parameter=2)),
    ("Swing", NATIVE_BODIES.Section(6, palette=_COLOURS)),
    ("Streamer", NATIVE_BODIES.Section(7, palette=_COLOURS, parameter=1, flag=1)),
    ("Background", NATIVE_BODIES.Section(8, palette=_COLOURS, background=(0, 0, 0))),
    ("Stack 1", NATIVE_BODIES.Section(10, palette=_COLOURS, parameter=2)),
    ("Stack 2", NATIVE_BODIES.Section(10, palette=_COLOURS, parameter=2, flag=1)),
    ("Refresh", NATIVE_BODIES.Section(14, palette=_COLOURS)),
)

_DUAL_NATIVE_FAMILIES = {
    957: NativeFamily(EffectKind.DUAL_SECTION, Transfer.BYTE_INDEX, NATIVE_BODY_SUBTYPE, marked=True)
}

_DUAL_NATIVE_PRESETS = (
    *(
        NativePreset(n, f"Section 1 {name}", 957, NATIVE_BODIES.DualBody(layer, None))
        for n, (name, layer) in enumerate(_FIRST)
    ),
    *(
        NativePreset(n, f"Section 2 {name}", 957, NATIVE_BODIES.DualBody(None, layer, basic=True))
        for n, (name, layer) in enumerate(_SECOND, 100)
    ),
)

_BLUE_BACKGROUND = ((0, 0, 255),)

_PRESETS = (
    NativePreset(
        1,
        "Native preset 1",
        797,
        NATIVE_BODIES.DiyBody(
            (
                NATIVE_BODIES.AreaFlowLayer(50, MUSIC_PALETTE, -50, 0, 50, 50, 4, 0, 0, 0, 0),
                NATIVE_BODIES.AreaFlowLayer(50, MUSIC_PALETTE, -100, 0, 50, 50, 4, 0, 0, 0, 0),
            ),
            _BLUE_BACKGROUND,
            15,
        ),
    ),
    NativePreset(
        2,
        "Native preset 2",
        797,
        NATIVE_BODIES.DiyBody(
            (NATIVE_BODIES.LineFlowLayer(50, MUSIC_PALETTE, 8, 1, (1, 61)),),
            _BLUE_BACKGROUND,
            15,
        ),
    ),
    NativePreset(
        3,
        "Native preset 3",
        797,
        NATIVE_BODIES.DiyBody(
            (NATIVE_BODIES.LineFlowLayer(50, MUSIC_PALETTE, 9, 1, (1, 61)),),
            _BLUE_BACKGROUND,
            15,
        ),
    ),
    NativePreset(
        4,
        "Native preset 4",
        797,
        NATIVE_BODIES.DiyBody(
            (NATIVE_BODIES.LineFlowLayer(50, MUSIC_PALETTE, 10, 1, (1, 61)),),
            _BLUE_BACKGROUND,
            15,
        ),
    ),
    NativePreset(
        5,
        "Native preset 5",
        797,
        NATIVE_BODIES.DiyBody((NATIVE_BODIES.SpreadGatherLayer(50, MUSIC_PALETTE, 1, 5, 6),), _BLUE_BACKGROUND, 15),
    ),
    NativePreset(
        6,
        "Native preset 6",
        797,
        NATIVE_BODIES.DiyBody((NATIVE_BODIES.SpreadGatherLayer(50, MUSIC_PALETTE, 1, 5, 5),), _BLUE_BACKGROUND, 15),
    ),
    NativePreset(
        7,
        "Native preset 7",
        797,
        NATIVE_BODIES.DiyBody((NATIVE_BODIES.RotationLayer(50, MUSIC_PALETTE, 8, 90, 0),), _BLUE_BACKGROUND, 15),
    ),
    NativePreset(
        8,
        "Native preset 8",
        797,
        NATIVE_BODIES.DiyBody((NATIVE_BODIES.RotationLayer(50, MUSIC_PALETTE, 8, 90, 1),), _BLUE_BACKGROUND, 15),
    ),
    NativePreset(
        9,
        "Native preset 9",
        797,
        NATIVE_BODIES.DiyBody((NATIVE_BODIES.RandomBreathingLayer(100, MUSIC_PALETTE, 10, 1),), _BLUE_BACKGROUND, 5),
    ),
    NativePreset(
        10,
        "Native preset 10",
        797,
        NATIVE_BODIES.DiyBody((NATIVE_BODIES.RandomBreathingLayer(50, MUSIC_PALETTE, 10, 0),), _BLUE_BACKGROUND, 15),
    ),
    NativePreset(
        11,
        "Native preset 11",
        797,
        NATIVE_BODIES.DiyBody((NATIVE_BODIES.MeteorLayer(100, MUSIC_PALETTE, 8, 5, 3, 5, 1),), _BLUE_BACKGROUND, 5),
    ),
    NativePreset(
        12,
        "Native preset 12",
        797,
        NATIVE_BODIES.DiyBody((NATIVE_BODIES.MeteorLayer(100, MUSIC_PALETTE, 8, 5, 3, 5, 0),), _BLUE_BACKGROUND, 5),
    ),
    NativePreset(
        13,
        "Native preset 13",
        797,
        NATIVE_BODIES.DiyBody((NATIVE_BODIES.RandomGradientLayer(50, MUSIC_PALETTE, 1, 12),), _BLUE_BACKGROUND, 15),
    ),
    NativePreset(
        14,
        "Native preset 14",
        797,
        NATIVE_BODIES.DiyBody((NATIVE_BODIES.SingleParameterLayer(8, 50, MUSIC_PALETTE),), _BLUE_BACKGROUND, 15),
    ),
    NativePreset(
        15,
        "Color Painting",
        798,
        NATIVE_BODIES.PaintBody((NATIVE_BODIES.PaintLayer((), 1, 50, 100, 1, 0),), (0, 0, 0), 100, 1),
    ),
)

_CEILING_PAINT = PaintSpec(
    addressing="lights",
    background=(255, 255, 255),
    default_style="flash",
    styles=(
        PaintStyle(1, "flash", "Flash"),
        PaintStyle(2, "breathe", "Breathe"),
        PaintStyle(3, "clockwise", "Clockwise"),
        PaintStyle(4, "counter_clockwise", "Counterclockwise"),
        PaintStyle(5, "contract", "Contract"),
        PaintStyle(6, "expand", "Expand"),
        PaintStyle(7, "cross", "Cross"),
    ),
    # Centre, then five rings from the inside out, each in editor order.
    wire_indices=(
        132,
        *range(125, 119, -1),
        *range(131, 125, -1),
        *range(106, 95, -1),
        *range(119, 106, -1),
        *range(76, 59, -1),
        *range(95, 76, -1),
        *range(34, 11, -1),
        *range(59, 34, -1),
        *range(5, -1, -1),
        *range(11, 5, -1),
    ),
)

_CEILING_NATIVE_PRESETS = _PRESETS

_CEILING_NATIVE_FAMILIES = {
    797: NativeFamily(
        EffectKind.NATIVE_DIY,
        Transfer.BYTE_INDEX,
        NATIVE_BODY_SUBTYPE,
        spatial_variants=(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 13, 14),
        marked=True,
    ),
    798: NativeFamily(EffectKind.NATIVE_PAINT, Transfer.WORD_INDEX, NATIVE_BODY_SUBTYPE, marked=True),
}

_SIZED_NATIVE_FAMILIES = {
    0: NativeFamily(
        EffectKind.SIZED_PALETTE,
        Transfer.BYTE_INDEX,
        NATIVE_BODY_SUBTYPE,
        (
            SizedPaletteVariant(SizedEffect.gradient, "Gradient", 2),
            SizedPaletteVariant(SizedEffect.breathe, "Breathe", 1),
            SizedPaletteVariant(SizedEffect.jumping, "Jumping", 2),
            SizedPaletteVariant(SizedEffect.twinkle, "Twinkle", 1),
            SizedPaletteVariant(SizedEffect.marquee, "Marquee", 2),
            SizedPaletteVariant(SizedEffect.gleam, "Gleam", 2),
            SizedPaletteVariant(SizedEffect.bloom, "Bloom", 2),
            SizedPaletteVariant(SizedEffect.rainbow, "Rainbow", 2),
            SizedPaletteVariant(SizedEffect.graffiti, "Graffiti", 2),
            SizedPaletteVariant(SizedEffect.dripping, "Dripping", 1),
        ),
    )
}

_MATRIX_NATIVE_FAMILIES = {
    764: NativeFamily(EffectKind.NATIVE_DIY, Transfer.BYTE_INDEX, NATIVE_BODY_SUBTYPE),
    770: NativeFamily(EffectKind.NATIVE_PAINT, Transfer.WORD_INDEX, NATIVE_BODY_SUBTYPE),
}

_EFFECT = ChromaticPalette.Effect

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
        layout="bulb",
        effect=effect,
        style=style,
        speed_min=speed_min,
        speed_default=speed_default,
        grouped=grouped,
        switch=switch,
        enabled=enabled,
        width=width or 2,
        adjustable_width=effect == _EFFECT.dyeing and width is None,
        palette_min=bounds[0],
        palette_max=bounds[1],
        secondary_bounds=(1, 1) if background else None,
        secondary_default=BLUE if background else None,
        supports_multi=False,
    )


_CHROMATIC_NATIVE_FAMILIES = {
    891: NativeFamily(EffectKind.DRAWING, Transfer.BYTE_INDEX, NATIVE_BODY_SUBTYPE, marked=True),
    892: NativeFamily(EffectKind.GROUPED, Transfer.WORD_INDEX, GROUPED_BODY_SUBTYPE, marked=True),
    894: NativeFamily(EffectKind.PALETTE, Transfer.BYTE_INDEX, NATIVE_BODY_SUBTYPE, marked=True),
    895: NativeFamily(EffectKind.PALETTE, Transfer.BYTE_INDEX, NATIVE_BODY_SUBTYPE, marked=True),
}

_CHROMATIC_PALETTE = PaletteSpec(
    families=(
        _palette(10, "Dyeing", _EFFECT.dyeing, variants=(_UP, _DOWN, _CYCLE), speed_min=1),
        # Keep saved editor IDs separate from other bulb strings' overlapping wire codes.
        _palette(101, "Fade 1", _EFFECT.fade, 1, grouped=True),
        _palette(102, "Fade 2", _EFFECT.fade, 2),
        _palette(
            103,
            "Rainbow 1",
            _EFFECT.rainbow,
            1,
            variants=(
                PaletteSubstyle(1, "clockwise", "Clockwise"),
                PaletteSubstyle(2, "counterclockwise", "Counterclockwise"),
            ),
        ),
        _palette(104, "Rainbow 2", _EFFECT.rainbow, 2, bounds=(2, 3), grouped=True, speed_default=70),
        _palette(118, "Rainbow 3", _EFFECT.rainbow, 3, bounds=(2, 5), grouped=True, speed_default=70),
        _palette(105, "Flowing 1", _EFFECT.flowing, variants=(_DOWN, _UP), enabled=True, grouped=True),
        _palette(106, "Flowing 2", _EFFECT.flowing, variants=(_CYCLE,), grouped=True),
        _palette(112, "Twinkle 1", _EFFECT.twinkle, variants=(_DOWN,), bounds=(1, 8), enabled=True, grouped=True),
        _palette(113, "Twinkle 2", _EFFECT.twinkle, variants=(_UP,), bounds=(1, 8)),
        _palette(110, "Dyeing 1", _EFFECT.dyeing, variants=(_DOWN, _UP), speed_min=1, width=2, grouped=True),
        _palette(111, "Dyeing 2", _EFFECT.dyeing, variants=(_CYCLE,), speed_min=1, width=3),
        _palette(
            107,
            "Star Flash 1",
            _EFFECT.star_flash,
            1,
            variants=(_MEDIUM, PaletteSubstyle(1, "low", "Low"), PaletteSubstyle(3, "high", "High")),
            bounds=(1, 8),
            speed_min=1,
            background=True,
        ),
        _palette(
            108,
            "Star Flash 2",
            _EFFECT.star_flash,
            2,
            variants=(_MEDIUM,),
            bounds=(1, 8),
            speed_min=1,
            background=True,
        ),
        _palette(109, "Firefly", _EFFECT.firefly, speed_default=70),
        _palette(116, "Fire", _EFFECT.fire, variants=(_UP, _DOWN), bounds=(1, 8), grouped=True),
        _palette(114, "Glow 1", _EFFECT.glow, 1, bounds=(2, 4), grouped=True),
        _palette(115, "Glow 2", _EFFECT.glow, 2),
        _palette(117, "Floating Mist", _EFFECT.mist, bounds=(1, 8), background=True),
        _palette(119, "Stretch", _EFFECT.stretch, speed_min=1),
        _palette(120, "Cover", _EFFECT.cover, speed_min=1, grouped=True),
        _palette(
            121,
            "Colour Wall",
            _EFFECT.colour_wall,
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
        _palette(
            122, "Separation 1", _EFFECT.separation, variants=(_SPREAD,), bounds=(1, 8), speed_min=1, enabled=True
        ),
        _palette(123, "Separation 2", _EFFECT.separation, variants=(_GATHER,), bounds=(1, 8), speed_min=1),
        _palette(
            50,
            "Separation",
            _EFFECT.separation,
            variants=(_SPREAD, _GATHER, PaletteSubstyle(10, "left", "Left"), PaletteSubstyle(11, "right", "Right")),
            bounds=(1, 8),
            speed_min=1,
            switch="Brightness change",
            enabled=True,
        ),
        _palette(51, "Flowing", _EFFECT.flowing, variants=(_DOWN, _UP, _CYCLE), switch="Colourful", enabled=True),
        _palette(53, "Mist", _EFFECT.mist, bounds=(1, 8), switch="Colourful", background=True),
        _palette(
            54,
            "Twinkle",
            _EFFECT.twinkle,
            variants=(_UP, _DOWN),
            bounds=(1, 8),
            switch="Synchronise",
            background=True,
        ),
    ),
)

_STILL = LayeredMovementSpec(0, 0, False, False, 128)

_SHOWER = preset_layer(
    area=(0, 2),
    palette=(ORANGE, CYAN),
    selection=QuantitySelection(1),
    brightness_blocks=brightness_block(1, 0, 1, 2, 255, 10),
    brightness_gradient=True,
    colour_speed=200,
    colour_retention=100,
    selected_movement=_STILL,
    overall_movement=LayeredMovementSpec(0, 0, True, False, 252),
)

_SPIN = preset_layer(
    area=(0, 2),
    palette=MUSIC_PALETTE,
    selection=QuantitySelection(1),
    brightness_blocks=brightness_block(10, 128, 10, 3, 255, 0),
    brightness_gradient=True,
    colour_speed=243,
    colour_retention=20,
    selected_movement=LayeredMovementSpec(3, 0, True, True, 252),
    overall_movement=_STILL,
)

_REVERSE = replace(_SPIN.selected_movement, direction=1)

_ACCUMULATION_PAINT = PaintSpec(addressing="lights")

_ACCUMULATION_PALETTE = PaletteSpec(
    families=(
        PALETTE_FADE,
        PALETTE_JUMPING,
        replace(PALETTE_BLINKING, substyles=PALETTE_JUMPING.substyles),
        PALETTE_MARQUEE,
        PALETTE_STREAM,
        PALETTE_FLOW,
    )
)

_ACCUMULATION_LAYERED_PRESETS = (
    LayeredPreset(
        15,
        "Shine",
        "advanced",
        (
            preset_layer(
                palette=(RED, ORANGE, YELLOW, GREEN, CYAN, BLUE),
                selection=RandomSelection(10, 5),
                brightness_blocks=brightness_block(1, 200, 1, 3, 255, 0),
                colour_speed=0,
                colour_retention=1,
                distribution=(False, 1),
                brightness_gradient=True,
                selected_movement=_STILL,
                overall_movement=LayeredMovementSpec(0, 0, False, False, 239),
            ),
            preset_layer(
                palette=(BLUE,),
                selection=QuantitySelection(1),
                brightness_blocks=brightness_block(20, 0, 20, 0, 51, 51),
                colour_speed=0,
                colour_retention=20,
                selected_movement=_STILL,
                overall_movement=_STILL,
            ),
        ),
        scene_code=505,
        editor_scene_code=2002,
    ),
    LayeredPreset(
        16,
        "Meteor Shower",
        "advanced",
        (
            _SHOWER,
            replace(_SHOWER, area=LayeredAreaSpec(2, 2), palette=(RED, GREEN)),
            replace(_SHOWER, area=LayeredAreaSpec(4, 2), palette=(YELLOW, VIOLET)),
            replace(_SHOWER, area=LayeredAreaSpec(6, 2), palette=(GREEN, ORANGE)),
            replace(_SHOWER, area=LayeredAreaSpec(8, 2), palette=(BLUE, VIOLET)),
        ),
        scene_code=504,
        editor_scene_code=2002,
    ),
    LayeredPreset(
        17,
        "Spin",
        "advanced",
        (
            _SPIN,
            replace(_SPIN, area=LayeredAreaSpec(2, 2), selected_movement=_REVERSE),
            replace(_SPIN, area=LayeredAreaSpec(4, 2), colour_speed=242),
            replace(_SPIN, area=LayeredAreaSpec(6, 2), selected_movement=_REVERSE),
            replace(_SPIN, area=LayeredAreaSpec(8, 2)),
        ),
        scene_code=508,
    ),
)

_ACCUMULATION_NATIVE_FAMILIES = {948: NativeFamily(EffectKind.ACCUMULATION, Transfer.BYTE_INDEX, NATIVE_BODY_SUBTYPE)}

_ACCUMULATION_NATIVE_PRESETS = (
    NativePreset(0, "Accumulation", 948, NATIVE_BODIES.AccumulationBody(50, 1, False, MUSIC_PALETTE)),
    NativePreset(1, "Accumulation Return", 948, NATIVE_BODIES.AccumulationBody(50, 1, True, MUSIC_PALETTE)),
)


_FLOOR_PALETTE = PaletteSpec(
    families=(
        PaletteFamily(0, "fade", "Fade", (PaletteSubstyle(1, "1", "Fade 1"), PaletteSubstyle(0, "2", "Fade 2"))),
        PaletteFamily(
            5,
            "breathe",
            "Breathe",
            (
                PaletteSubstyle(1, "1", "Breathe 1"),
                PaletteSubstyle(0, "2", "Breathe 2"),
                PaletteSubstyle(2, "3", "Breathe 3"),
            ),
        ),
        PaletteFamily(
            1,
            "jumping",
            "Jumping",
            (PaletteSubstyle(2, "1", "Jumping 1"), PaletteSubstyle(0, "2", "Jumping 2")),
        ),
        PaletteFamily(24, "accumulation", "Accumulation", (PaletteSubstyle(0, "default", "Default"),)),
        PaletteFamily(10, "chase", "Chase", (PaletteSubstyle(0, "default", "Default"),)),
        PaletteFamily(
            9,
            "stream",
            "Stream",
            (PaletteSubstyle(13, "1", "Stream 1"), PaletteSubstyle(14, "2", "Stream 2")),
        ),
        PaletteFamily(25, "jet", "Jet", (PaletteSubstyle(0, "default", "Default"),)),
        PaletteFamily(
            4,
            "music",
            "Music",
            (
                PaletteSubstyle(8, "1", "Music 1"),
                PaletteSubstyle(17, "2", "Music 2"),
                PaletteSubstyle(18, "3", "Music 3"),
                PaletteSubstyle(11, "4", "Music 4"),
                PaletteSubstyle(16, "5", "Music 5"),
            ),
            supports_multi=False,
        ),
    ),
    basic_speed_min=0,
    combined_speed_min=0,
)

_DEFAULT = (PaletteSubstyle(0, "default", "Default"),)

_VARIANTS = (PaletteSubstyle(89, "first", "1"), PaletteSubstyle(88, "second", "2"))

_STREAM = (PaletteSubstyle(13, "first", "1"), PaletteSubstyle(14, "second", "2"))

_LAVA = PaletteFamily(114, "lava", "Lava", _DEFAULT, palette_min=3)

_WALL = PaletteFamily(109, "colour_wall", "Colour Wall", _DEFAULT, palette_min=2)

_GLOW = PaletteFamily(110, "glow", "Glow", _DEFAULT, secondary_bounds=(1, 1))

_CHASE = PaletteFamily(111, "chase", "Chase", _DEFAULT, palette_min=2)

_SECTIONS_PALETTE = PaletteSpec(
    families=(
        PaletteFamily(106, "fade", "Fade", _VARIANTS, palette_min=2),
        PaletteFamily(107, "breathe", "Breathe", _VARIANTS, palette_min=2),
        PaletteFamily(108, "stream", "Stream", _STREAM, palette_min=2),
        _LAVA,
        _WALL,
        PaletteFamily(112, "shock", "Shock", _VARIANTS, supports_multi=False),
        _GLOW,
        PaletteFamily(
            113,
            "drip",
            "Drip",
            _DEFAULT,
            supports_multi=False,
            palette_min=2,
            secondary_bounds=(2, 8),
            fixed_speed=50,
        ),
        _CHASE,
    ),
    combined_speed_min=1,
    section_families=(
        PaletteFamily(106, "fade", "Fade", (PaletteSubstyle(89, "initial", "Initial"), *_DEFAULT), palette_min=2),
        PaletteFamily(107, "breathe", "Breathe", _DEFAULT, palette_min=2),
        PaletteFamily(
            108,
            "stream",
            "Stream",
            (*_STREAM, PaletteSubstyle(108, "third", "3"), PaletteSubstyle(107, "fourth", "4")),
            palette_min=2,
        ),
        _LAVA,
        _WALL,
        _GLOW,
        _CHASE,
    ),
)

_PROGRAMME_PALETTE = PaletteSpec(
    families=(
        PaletteFamily(0, "fade", "Fade", (PaletteSubstyle(0, "default", "Default"),)),
        PaletteFamily(1, "jumping", "Jumping", (PaletteSubstyle(0, "default", "Default"),)),
        PaletteFamily(2, "blinking", "Blinking", (PaletteSubstyle(0, "default", "Default"),)),
        PaletteFamily(5, "breathe", "Breathe", (PaletteSubstyle(0, "default", "Default"),)),
        PaletteFamily(8, "stream", "Stream", (PaletteSubstyle(0, "default", "Default"),)),
        PaletteFamily(9, "flow", "Flow", (PaletteSubstyle(0, "default", "Default"),)),
        PaletteFamily(10, "chase", "Chase", (PaletteSubstyle(0, "default", "Default"),)),
        PaletteFamily(11, "snow", "Snow", (PaletteSubstyle(0, "default", "Default"),)),
        PaletteFamily(13, "aurora", "Aurora", (PaletteSubstyle(0, "default", "Default"),)),
    ),
    combined_speed_min=1,
)

_GRID_DEFAULT = (PaletteSubstyle(0, "default", "Default"),)

_GRID_VERTICAL = (PaletteSubstyle(13, "up", "Up"), PaletteSubstyle(14, "down", "Down"))

_GRID_PALETTE = PaletteSpec(
    families=(
        PaletteFamily(5, "breath", "Breath", _GRID_DEFAULT, supports_multi=False),
        PaletteFamily(0, "gradual", "Gradual", _GRID_DEFAULT, supports_multi=False, palette_min=2),
        PaletteFamily(15, "fire", "Fire", _GRID_DEFAULT, supports_multi=False),
        PaletteFamily(9, "stream", "Stream", _GRID_DEFAULT, supports_multi=False, palette_min=2, speed_min=0),
        PaletteFamily(14, "fantasy", "Fantasy", _GRID_VERTICAL, supports_multi=False, speed_min=0),
        PaletteFamily(
            82,
            "colour_wall",
            "Colour wall",
            (*_GRID_VERTICAL, PaletteSubstyle(57, "two_way", "Two-way"), PaletteSubstyle(58, "random", "Random")),
            supports_multi=False,
            speed_min=0,
        ),
        PaletteFamily(83, "shimmer", "Shimmer", _GRID_DEFAULT, supports_multi=False),
    )
)

_METEOR_FIRST = PaletteSubstyle(0, "first", "First")

_METEOR_SECOND = PaletteSubstyle(1, "second", "Second")

_METEOR_PALETTE = PaletteSpec(
    families=(
        *STRIP_NON_MUSIC_FAMILIES,
        PaletteFamily(37, "fill", "Fill", (_METEOR_FIRST,), supports_multi=False),
        PaletteFamily(38, "confrontation", "Confrontation", (_METEOR_FIRST, _METEOR_SECOND), supports_multi=False),
        PaletteFamily(39, "stretch", "Stretch", (_METEOR_FIRST,), supports_multi=False),
        PaletteFamily(40, "halo", "Halo", (_METEOR_FIRST, _METEOR_SECOND), supports_multi=False),
    ),
    combined_speed_min=1,
)


def _bulb(code: int, key: str, label: str, *variants: int, second_min: int = 1) -> PaletteFamily:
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


_BULB_PALETTE = replace(
    STANDARD_PALETTE,
    families=(
        PALETTE_FADE,
        PALETTE_JUMPING,
        PALETTE_BLINKING,
        PALETTE_MARQUEE,
        PALETTE_FLOW,
        PALETTE_STREAM,
        _bulb(12, "retrace", "Retrace", 5),
        _bulb(13, "spray", "Spray", 1, 2),
        _bulb(14, "streamer", "Streamer", 0, 1, second_min=2),
        _bulb(15, "glimmer", "Glimmer", 1),
        replace(_bulb(16, "star_flash", "Star Flash", 3), secondary_bounds=(1, 1), secondary_default=(0, 0, 255)),
        _bulb(17, "pile_up", "Pile Up", 0, 1, second_min=2),
    ),
)

_WHOLE = PaletteSubstyle(0, "whole", "Whole light")

_WHOLE_PALETTE = PaletteSpec(
    families=(
        replace(PALETTE_FADE, substyles=(_WHOLE, *PALETTE_FADE.substyles[1:])),
        replace(PALETTE_JUMPING, substyles=(_WHOLE, *PALETTE_JUMPING.substyles[1:])),
        replace(PALETTE_BLINKING, substyles=(_WHOLE, *PALETTE_BLINKING.substyles[1:])),
        PALETTE_MARQUEE,
        PALETTE_STREAM,
        PALETTE_FLOW,
        replace(PALETTE_CHASE, palette_max=8),
    ),
    basic_speed_min=0,
)

_STRING_PALETTE = replace(STANDARD_PALETTE, basic_speed_min=0)
_EXTENDED_STRING_PALETTE = replace(
    _STRING_PALETTE,
    families=(
        *STANDARD_PALETTE.families,
        PaletteFamily(
            138,
            "stacking",
            "Stacking",
            (
                PaletteSubstyle(9, "clockwise", "Clockwise"),
                PaletteSubstyle(10, "counter_clockwise", "Counterclockwise"),
            ),
            supports_multi=False,
            speed_min=1,
        ),
        PaletteFamily(
            139,
            "colorful",
            "Colorful",
            (
                PaletteSubstyle(9, "clockwise", "Clockwise"),
                PaletteSubstyle(10, "counter_clockwise", "Counterclockwise"),
            ),
            supports_multi=False,
            speed_min=1,
        ),
        PaletteFamily(
            140,
            "strike",
            "Strike",
            (PaletteSubstyle(0, "default", "Default"),),
            supports_multi=False,
            layout="strike",
            tail=(20, 80),
        ),
    ),
)
