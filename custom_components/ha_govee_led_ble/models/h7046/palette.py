"""Palette effects of the bulb string: the menu entry, its settings and the body it uploads."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, ClassVar

from ...protocol.converters import Rgb
from ...protocol.frame import parse, rgb_node, schema_root, serialize
from ..editing import EffectError, integer, rgb
from ..vocab import BLUE, OwnPaletteFamily

_WIRE = schema_root("h7046")
Effect = _WIRE.Effect
_RGB_SIZE = 3
_HEAD_SIZE = 3  # effect, speed and colour count
_LINE_WIDTHS = {1: "Narrow", 2: "Medium", 3: "Wide"}


@dataclass(frozen=True, kw_only=True)
class ChromaticFamily(OwnPaletteFamily):
    """The editor distinguishes presets which share a wire effect but have different controls."""

    controls: ClassVar[frozenset[str]] = frozenset({"enabled", "line_width"})
    effect: int
    style: int = 0
    speed_min: int = 0
    switch: str | None = None
    enabled: bool = False
    width: int = 2
    adjustable_width: bool = False
    grouped: bool = False  # can be used in bulb groups

    def studio(self) -> dict[str, Any]:
        return {
            "grouped": self.grouped,
            "rate_default": self.speed_default,
            **({"switch_label": self.switch, "switch_default": self.enabled} if self.switch else {}),
            **(
                {
                    "style_label": "Direction",  # its styles are ways the smudge travels
                    "line_width": {
                        "options": [{"value": value, "label": label} for value, label in _LINE_WIDTHS.items()],
                        "default": self.width,
                    },
                }
                if self.adjustable_width
                else {}
            ),
        }

    def body(self, substyle: int, speed: int, palette: tuple[Rgb, ...], content: Mapping[str, Any]) -> bytes:
        enabled, width, background = self._settings(content)
        root = _WIRE.ChromaticPaletteBody()
        root.family = Effect(self.effect)
        root.speed = speed
        size = _HEAD_SIZE + _RGB_SIZE * len(palette)
        if root.has_style:
            root.style = self.style
            size += 1
        if root.has_direction:
            root.direction = substyle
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
            root.density = substyle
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
        width = (
            integer(content, "line_width", min(_LINE_WIDTHS), max(_LINE_WIDTHS))
            if "line_width" in content
            else self.width
        )
        return enabled, width, rgb(background[0], "secondary")


def set_speed(data: bytes, speeds: tuple[int, ...]) -> bytes:
    """Set the one speed a catalogue scene has."""
    root = parse(_WIRE.SceneSpeed, data)
    (root.speed,) = speeds
    return serialize(root, len(data))
