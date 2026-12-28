"""Palette and layered effects for the bulb string."""

from ..layer_patterns import ribbon_look, spin_look
from ..layered_presets import shared_look_templates
from ..vocab import (
    BLUE,
    BULB_RIBBON,
    GREEN,
    MUSIC_PALETTE,
    RED,
    LayeredPreset,
    PaletteFamily,
    PaletteSpec,
    PaletteSubstyle,
    bulb_spin_layers,
)

_WHOLE = PaletteSubstyle(0, "whole", "Whole")
_CYCLE = PaletteSubstyle(2, "cycle", "Cycle")
_SECTIONS = (_WHOLE, PaletteSubstyle(1, "sections", "Subsection"), _CYCLE)
_DIRECTIONS = (
    PaletteSubstyle(9, "clockwise", "Clockwise"),
    PaletteSubstyle(10, "counter_clockwise", "Counterclockwise"),
)
_MARQUEE = (
    PaletteSubstyle(3, "all", "Straight"),
    PaletteSubstyle(4, "gathered", "Gather"),
    PaletteSubstyle(5, "dispersive", "Disperse"),
)

PALETTE = PaletteSpec(
    families=(
        PaletteFamily(0, "fade", "Fade", _SECTIONS, palette_max=8, supports_multi=True, palette_min=1),
        PaletteFamily(1, "jumping", "Jumping", (_WHOLE, _CYCLE), palette_max=8, supports_multi=True, palette_min=1),
        PaletteFamily(2, "blinking", "Twinkle", _SECTIONS, palette_max=8, supports_multi=True, palette_min=1),
        PaletteFamily(3, "marquee", "Marquee", _MARQUEE, palette_max=8, supports_multi=True, palette_min=1),
        PaletteFamily(8, "stream", "Chasing", _DIRECTIONS, palette_max=8, supports_multi=True, palette_min=1),
        PaletteFamily(9, "flow", "Rainbow", _DIRECTIONS, palette_max=8, supports_multi=True, palette_min=1),
        PaletteFamily(
            10,
            "chase",
            "Crossing",
            (PaletteSubstyle(0, "default", "Default"),),
            palette_max=3,
            supports_multi=False,
            colours_default=(RED, GREEN, BLUE),
            palette_min=1,
        ),
    ),
    combined_speed_min=1,
    basic_speed_min=1,
    combined_max=4,
    default_colours=MUSIC_PALETTE,
)
LAYERS = (
    LayeredPreset(17, "Spin 1", "advanced", bulb_spin_layers((3, 1, 3, 1), brightness_order=2), scene_code=510),
    LayeredPreset(18, "Spin 2", "advanced", bulb_spin_layers((1, 3, 1, 3), brightness_order=2), scene_code=510),
    LayeredPreset(19, "Ribbon", "advanced", BULB_RIBBON, scene_code=509),
)
TEMPLATES = shared_look_templates(
    "h7029_looks",
    (
        spin_look(LAYERS[0], speeds=(150, 250, 248)),
        spin_look(LAYERS[1], speeds=(150, 250, 248)),
        ribbon_look(LAYERS[2], speeds=(150, 253, 202)),
    ),
    colours=(1, 8),
)
