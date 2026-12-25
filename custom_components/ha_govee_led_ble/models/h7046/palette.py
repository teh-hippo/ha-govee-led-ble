"""Palette effects of the bulb string: the menu entry, its settings and the body it uploads."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, ClassVar

from ...protocol import load_generated_class
from ...protocol.converters import Rgb
from ...protocol.frame import parse, rgb_node, serialize
from ..editing import EffectError, integer, rgb
from ..vocab import BLUE, OwnPaletteFamily

ChromaticPalette = load_generated_class("chromatic_palette", "ChromaticPalette")
ChromaticScene = load_generated_class("chromatic_scene", "ChromaticScene")
Effect = ChromaticPalette.Effect
_RGB_SIZE = 3
_HEAD_SIZE = 3  # effect, speed and colour count


@dataclass(frozen=True, kw_only=True)
class ChromaticFamily(OwnPaletteFamily):
    """The editor distinguishes presets which share a wire effect but have different controls."""

    controls: ClassVar[frozenset[str]] = frozenset({"enabled", "line_width"})
    effect: int
    style: int = 0
    speed_min: int = 0
    speed_default: int = 50
    switch: str | None = None
    enabled: bool = False
    width: int = 2
    adjustable_width: bool = False

    def studio(self) -> dict[str, Any]:
        return {
            "rate_default": self.speed_default,
            **({"switch_label": self.switch, "switch_default": self.enabled} if self.switch else {}),
            **({"line_width": True} if self.adjustable_width else {}),
        }

    def body(self, variant: int, speed: int, palette: tuple[Rgb, ...], content: Mapping[str, Any]) -> bytes:
        enabled, width, background = self._settings(content)
        root = ChromaticPalette()
        root.family = Effect(self.effect)
        root.speed = speed
        size = _HEAD_SIZE + _RGB_SIZE * len(palette)
        if root.has_style:
            root.style = self.style
            size += 1
        if root.has_direction:
            root.direction = variant
            size += 1
        if root.has_switch:
            root.enabled = int(enabled)
            size += 1
        if root.family == Effect.dyeing:
            root.line_width = width
            size += 1
        if root.has_background:
            root.background = rgb_node(root, background)
            size += _RGB_SIZE
        if root.family == Effect.star_flash:
            root.density = variant
            size += 1
        root.num_colours = len(palette)
        root.colours = [rgb_node(root, colour) for colour in palette]
        return serialize(root, size)

    def _settings(self, content: Mapping[str, Any]) -> tuple[bool, int, Rgb]:
        if "enabled" in content and self.switch is None:
            raise EffectError("this bulb effect has no switch")
        if "line_width" in content and not self.adjustable_width:
            raise EffectError("this palette effect has no line width")
        if "secondary" in content and self.secondary_bounds is None:
            raise EffectError("this bulb effect has no secondary palette")
        enabled = content.get("enabled", self.enabled)
        if not isinstance(enabled, bool):
            raise EffectError("the bulb effect switch must be true or false")
        background = content.get("secondary", [self.secondary_default or BLUE])
        if not isinstance(background, list) or len(background) != 1:
            raise EffectError("this bulb effect requires one background colour")
        width = integer(content, "line_width", 1, 3) if "line_width" in content else self.width
        return enabled, width, rgb(background[0], "secondary")


def set_speed(data: bytes, speeds: tuple[int, ...]) -> bytes:
    """Set the one speed a catalogue scene has."""
    root = parse(ChromaticScene, data)
    (root.speed,) = speeds
    return serialize(root, len(data))
