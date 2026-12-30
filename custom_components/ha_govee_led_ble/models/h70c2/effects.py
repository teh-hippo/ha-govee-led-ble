"""Palette effects for the string."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Any

from ...protocol.converters import Rgb
from ...protocol.frame import child, rgb_node, schema_root, serialize
from ...protocol.writers.effect_bodies import Subtype
from ..authoring import SAME_FAMILIES
from ..vocab import (
    OwnPaletteFamily,
    PaletteFamily,
    PaletteSpec,
    PaletteSubstyle,
)
from .music import MUSIC_PALETTE

_WIRE = schema_root("h70c2")
_RGB_SIZE = 3
_STRIKE_HEAD = 5  # family, speed, palette length and two brightness limits


@dataclass(frozen=True, kw_only=True)
class _Strike(OwnPaletteFamily):
    def studio(self) -> dict[str, Any]:
        return {}

    def body(self, substyle: int, speed: int, palette: tuple[Rgb, ...], content: Mapping[str, Any]) -> bytes:
        root = _WIRE.PaletteDiy()
        root.family = self.code
        body = root.body = child(_WIRE.StrikeDiy, root)
        body.speed, body.len_palette = speed, _RGB_SIZE * len(palette)
        body.palette = child(_WIRE.DiyPalette, body)
        body.palette.colours = [rgb_node(body.palette, colour) for colour in palette]
        body.parameter_min, body.parameter_max = 20, 80
        body.padding = []
        return serialize(root, _STRIKE_HEAD + body.len_palette)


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
_MUSIC = (
    PaletteSubstyle(8, "rhythm", "Rhythm"),
    PaletteSubstyle(6, "spectrum", "Spectrum"),
    PaletteSubstyle(7, "rolling", "Rolling"),
)

PALETTE = PaletteSpec(
    families=(
        PaletteFamily(
            0,
            "fade",
            "Fade",
            _SECTIONS,
            palette_max=8,
            supports_multi=True,
            palette_min=1,
            speed_default=50,
            rate="speed",
            start_style=0,
            style_label="Style",
            speed_min=0,
            speed_max=100,
        ),
        PaletteFamily(
            1,
            "jumping",
            "Jumping",
            (_WHOLE, _CYCLE),
            palette_max=8,
            supports_multi=True,
            palette_min=1,
            speed_default=50,
            rate="speed",
            start_style=0,
            style_label="Style",
            speed_min=0,
            speed_max=100,
        ),
        PaletteFamily(
            2,
            "blinking",
            "Twinkle",
            _SECTIONS,
            palette_max=8,
            supports_multi=True,
            palette_min=1,
            speed_default=50,
            rate="speed",
            start_style=0,
            style_label="Style",
            speed_min=0,
            speed_max=100,
        ),
        PaletteFamily(
            3,
            "marquee",
            "Marquee",
            _MARQUEE,
            palette_max=8,
            supports_multi=True,
            palette_min=1,
            speed_default=50,
            rate="speed",
            start_style=3,
            style_label="Style",
            speed_min=0,
            speed_max=100,
        ),
        PaletteFamily(
            8,
            "stream",
            "Chasing",
            _DIRECTIONS,
            palette_max=8,
            supports_multi=True,
            palette_min=1,
            speed_default=50,
            rate="speed",
            start_style=9,
            style_label="Style",
            speed_min=0,
            speed_max=100,
        ),
        PaletteFamily(
            9,
            "flow",
            "Rainbow",
            _DIRECTIONS,
            palette_max=8,
            supports_multi=True,
            palette_min=1,
            speed_default=50,
            rate="speed",
            start_style=9,
            style_label="Style",
            speed_min=0,
            speed_max=100,
        ),
        PaletteFamily(
            10,
            "chase",
            "Crossing",
            (PaletteSubstyle(0, "default", "Default"),),
            palette_max=3,
            supports_multi=False,
            palette_min=1,
            speed_default=50,
            rate="speed",
            start_style=0,
            style_label="Style",
            speed_min=0,
            speed_max=100,
        ),
        PaletteFamily(
            4,
            "music",
            "Music",
            _MUSIC,
            supports_multi=False,
            palette_max=8,
            palette_min=1,
            speed_default=50,
            rate="sensitivity",
            start_style=8,
            style_label="Style",
            speed_min=0,
            speed_max=100,
        ),
    ),
    combined_speed_min=0,
    combined_speed_max=100,
    combined_max=4,
    default_colours=MUSIC_PALETTE,
    start_effect=0,
    combined_families=SAME_FAMILIES,
)

PALETTE_WITH_STACKING_COLORFUL_AND_STRIKE = replace(
    PALETTE,
    own_subtype=Subtype.palette_diy,
    families=(
        *PALETTE.families,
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
            speed_max=100,
            palette_max=8,
            palette_min=1,
            speed_default=50,
            rate="speed",
            start_style=9,
            style_label="Style",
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
            speed_max=100,
            palette_max=8,
            palette_min=1,
            speed_default=50,
            rate="speed",
            start_style=9,
            style_label="Style",
        ),
        _Strike(
            code=140,
            key="strike",
            label="Strike",
            speed_min=0,
            speed_max=100,
            substyles=(PaletteSubstyle(0, "default", "Default"),),
            supports_multi=False,
            palette_min=1,
            palette_max=8,
            speed_default=50,
            rate="speed",
            start_style=0,
            style_label="Style",
        ),
    ),
)
