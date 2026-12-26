"""Palette effects for the string."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Any

from ...protocol.converters import Rgb
from ...protocol.frame import child, rgb_node, schema_root, serialize
from ...protocol.writers.effect_bodies import Subtype
from ..vocab import STANDARD_PALETTE, OwnPaletteFamily, PaletteFamily, PaletteSubstyle

_WIRE = schema_root("h70c2")
_RGB_SIZE = 3
_STRIKE_HEAD = 5  # family, speed, palette length and two brightness limits


@dataclass(frozen=True, kw_only=True)
class _Strike(OwnPaletteFamily):
    def studio(self) -> dict[str, Any]:
        return {}

    def body(self, variant: int, speed: int, palette: tuple[Rgb, ...], content: Mapping[str, Any]) -> bytes:
        root = _WIRE.PaletteDiy()
        root.family = self.code
        body = root.body = child(_WIRE.StrikeDiy, root)
        body.speed, body.len_palette = speed, _RGB_SIZE * len(palette)
        body.palette = child(_WIRE.DiyPalette, body)
        body.palette.colours = [rgb_node(body.palette, colour) for colour in palette]
        body.parameter_min, body.parameter_max = 20, 80
        body.padding = []
        return serialize(root, _STRIKE_HEAD + body.len_palette)


PALETTE = replace(STANDARD_PALETTE, basic_speed_min=0)

EXTENDED_PALETTE = replace(
    PALETTE,
    own_subtype=Subtype.palette_diy,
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
        _Strike(
            code=140,
            key="strike",
            label="Strike",
            substyles=(PaletteSubstyle(0, "default", "Default"),),
            supports_multi=False,
        ),
    ),
)
