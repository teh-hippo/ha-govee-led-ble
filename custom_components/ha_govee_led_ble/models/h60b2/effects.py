"""Palette effects for the lamp heads."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from ...protocol.converters import Rgb
from ...protocol.frame import rgb_node, schema_root, serialize
from ...protocol.writers.effect_bodies import Subtype
from ..authoring import SAME_FAMILIES
from ..vocab import (
    OwnPaletteFamily,
    PaletteSpec,
    PaletteSubstyle,
)
from .music import MUSIC_PALETTE

_WIRE = schema_root("h60b2")
_STILL = (PaletteSubstyle(0, "default", "Default"),)
_MOVING = tuple(PaletteSubstyle(int(way), way.name, way.name.title()) for way in _WIRE.PaletteDirection)


@dataclass(frozen=True, kw_only=True)
class _HeadFamily(OwnPaletteFamily):
    def studio(self) -> dict[str, Any]:
        return {}

    def body(self, direction: int, speed: int, palette: tuple[Rgb, ...], content: Mapping[str, Any]) -> bytes:
        root = _WIRE.PaletteBody()
        root.effect, root.speed = _WIRE.PaletteEffect(self.code), speed
        if root.has_direction:
            root.direction = _WIRE.PaletteDirection(direction)
        root.num_colours = len(palette)
        root.colours = [rgb_node(root, colour) for colour in palette]
        root.len_body = root.body_size
        return serialize(root, root.encoded_size)


def _family(name: str, palette_min: int = 2, *, moving: bool = False) -> _HeadFamily:
    substyles = _MOVING if moving else _STILL
    return _HeadFamily(
        int(_WIRE.PaletteEffect[name]),
        name,
        name.title(),
        substyles,
        start_style=substyles[0].code,
        supports_multi=False,
        palette_min=palette_min,
        speed_min=1,
        speed_max=100,
        speed_default=50,
        rate="speed",
        palette_max=8,
        style_label="Style",
    )


PALETTE = PaletteSpec(
    own_subtype=Subtype.native_layers,
    families=(
        _family("gradient"),
        _family("breathe", 1),
        _family("jumping"),
        _family("twinkle", 1),
        _family("marquee", moving=True),
        _family("gleam"),
        _family("bloom", moving=True),
        _family("rainbow", moving=True),
        _family("graffiti"),
        _family("dripping", 1),
    ),
    combined_speed_min=0,
    combined_speed_max=100,
    combined_max=4,
    default_colours=MUSIC_PALETTE,
    start_effect=0,
    combined_families=SAME_FAMILIES,
)
