"""Palette effects for the bulb string: its own settings and the bodies it uploads."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, ClassVar

from ...protocol.converters import Rgb
from ...protocol.frame import rgb_node, schema_root, serialize
from ...protocol.writers.effect_bodies import Subtype
from ..authoring import SAME_FAMILIES
from ..editing import EffectError, integer, rgb
from ..vocab import (
    BLUE,
    PALETTE_BLINKING,
    PALETTE_FADE,
    PALETTE_FLOW,
    PALETTE_JUMPING,
    PALETTE_MARQUEE,
    PALETTE_STREAM,
    OwnPaletteFamily,
    PaletteSpec,
    PaletteSubstyle,
    replace,
)
from .music import MUSIC_PALETTE

_WIRE = schema_root("h7025")
_RGB_SIZE = 3
_HEAD_SIZE = 4  # effect, speed, substyle and colour count


@dataclass(frozen=True)
class _Setting:
    label: str
    default: int
    low: int
    high: int
    choices: tuple[str, ...] = ()  # labels for low to high

    def studio(self, name: str) -> dict[str, Any]:
        return {
            "name": name,
            "label": self.label,
            "min": self.low,
            "max": self.high,
            "default": self.default,
            **({"options": list(self.choices)} if self.choices else {}),
        }


@dataclass(frozen=True, kw_only=True)
class _BulbFamily(OwnPaletteFamily):
    controls: ClassVar[frozenset[str]] = frozenset({"quantity", "density", "direction", "spray_width", "spray_gap"})
    settings: Mapping[str, _Setting] = field(default_factory=dict)
    substyle_setting: str | None = None  # sent in place of the substyle

    def studio(self) -> dict[str, Any]:
        return {"settings": [spec.studio(name) for name, spec in self.settings.items()]} if self.settings else {}

    def body(self, substyle: int, speed: int, palette: tuple[Rgb, ...], content: Mapping[str, Any]) -> bytes:
        settings = {
            name: integer(content, name, spec.low, spec.high) if name in content else spec.default
            for name, spec in self.settings.items()
        }
        root = _WIRE.BulbPaletteBody()
        root.family, root.speed = _WIRE.Effect(self.code), speed
        root.substyle = settings.pop(self.substyle_setting) if self.substyle_setting else substyle
        for name, value in settings.items():
            setattr(root, name, value)
        root.num_colours = len(palette)
        root.colours = [rgb_node(root, colour) for colour in palette]
        size = _HEAD_SIZE + len(settings) + _RGB_SIZE * len(palette)
        if (background := self._background(content)) is not None:
            root.background = rgb_node(root, background)
            size += _RGB_SIZE
        return serialize(root, size)

    def _background(self, content: Mapping[str, Any]) -> Rgb | None:
        if self.secondary_default is None:
            if "secondary" in content:
                raise EffectError("this bulb effect has no secondary palette")
            return None
        colours = content.get("secondary", [self.secondary_default])
        if not isinstance(colours, list) or len(colours) != 1:
            raise EffectError(f"{self.label} requires one secondary colour")
        return rgb(colours[0], "secondary")


def _family(
    code: int,
    key: str,
    label: str,
    *substyles: int,
    second_min: int = 1,
    substyle_setting: str | None = None,
    settings: Mapping[str, _Setting] | None = None,
) -> _BulbFamily:
    return _BulbFamily(
        code,
        key,
        label,
        tuple(
            PaletteSubstyle(value, str(index), str(index), 1 if index == 1 else second_min)
            for index, value in enumerate(substyles, 1)
        ),
        supports_multi=False,
        speed_min=0,
        speed_max=100,
        settings=settings or {},
        substyle_setting=substyle_setting,
        start_style=substyles[0],
        speed_default=50,
        rate="speed",
        palette_min=1,
        palette_max=8,
        style_label="Style",
    )


_DIRECTION = {"direction": _Setting("Direction", 1, 1, 2, ("Clockwise", "Counterclockwise"))}
_SPRAY = {
    "spray_width": _Setting("Lights per interval", 3, 1, 5),
    "spray_gap": _Setting("Number of intervals", 3, 2, 5),
}

PALETTE = PaletteSpec(
    own_subtype=Subtype.native_layers,
    families=(
        PALETTE_FADE.offer(
            "whole",
            "sections",
            "cycle",
            colours=(1, 8),
            combines=True,
            speed_default=50,
            start="whole",
            style_label="Style",
            speed_min=1,
            speed_max=100,
        ),
        PALETTE_JUMPING.offer(
            "whole",
            "cycle",
            colours=(1, 8),
            combines=True,
            speed_default=50,
            start="whole",
            style_label="Style",
            speed_min=1,
            speed_max=100,
        ),
        PALETTE_BLINKING.offer(
            "whole",
            "sections",
            "cycle",
            colours=(1, 8),
            combines=True,
            speed_default=50,
            start="whole",
            style_label="Style",
            speed_min=1,
            speed_max=100,
        ),
        PALETTE_MARQUEE.offer(
            "all",
            "gathered",
            "dispersive",
            colours=(1, 8),
            combines=True,
            speed_default=50,
            start="all",
            style_label="Style",
            speed_min=1,
            speed_max=100,
        ),
        PALETTE_FLOW.offer(
            "clockwise",
            "counter_clockwise",
            colours=(1, 8),
            combines=True,
            speed_default=50,
            start="clockwise",
            style_label="Style",
            speed_min=1,
            speed_max=100,
        ),
        PALETTE_STREAM.offer(
            "clockwise",
            "counter_clockwise",
            colours=(1, 8),
            combines=True,
            speed_default=50,
            start="clockwise",
            style_label="Style",
            speed_min=1,
            speed_max=100,
        ),
        _family(
            12,
            "retrace",
            "Reverse",
            5,
            substyle_setting="quantity",
            settings={"quantity": _Setting("Amount", 5, 1, 10)},
        ),
        _family(13, "spray", "Vibrate", 1, 2, settings=_SPRAY),
        _family(14, "streamer", "Flowing Light", 0, 1, second_min=2, settings=_DIRECTION),
        _family(
            15,
            "glimmer",
            "Gleam",
            1,
            substyle_setting="density",
            settings={"density": _Setting("Density", 1, 0, 2, ("Small", "Medium", "Large"))},
        ),
        replace(
            _family(16, "star_flash", "Star", 3),
            secondary_bounds=(1, 1),
            secondary_default=BLUE,
            secondary_label="Background color",
        ),
        _family(17, "pile_up", "Stacking", 0, 1, second_min=2, settings=_DIRECTION),
    ),
    combined_speed_min=0,
    combined_speed_max=100,
    combined_max=4,
    default_colours=MUSIC_PALETTE,
    start_effect=0,
    combined_families=SAME_FAMILIES,
)
