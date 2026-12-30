"""Palette effects of the square ceiling light: the menu, each effect's settings and the body it uploads."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from ...protocol.converters import Rgb
from ...protocol.frame import rgb_node, schema_root, serialize
from ...protocol.writers.effect_bodies import Subtype
from ..authoring import SAME_FAMILIES
from ..editing import EffectError, integer, rgb
from ..music import (
    BLUE,
    CYAN,
    GREEN,
    ORANGE,
    RED,
    VIOLET,
    YELLOW,
)
from ..vocab import OwnPaletteFamily, PaletteSpec, PaletteSubstyle

MUSIC_PALETTE: tuple[Rgb, ...] = (RED, ORANGE, YELLOW, GREEN, BLUE, CYAN, VIOLET)

_WIRE = schema_root("h60a4")
_Effect = _WIRE.PaletteEffect
_Direction = _WIRE.PaletteDirection
_NEARLY_BLACK: Rgb = (1, 1, 1)
_BACKGROUND_QUANTITY = 10


@dataclass(frozen=True)
class _Choice:
    label: str
    default: int
    options: Mapping[int, str]  # consecutive values, lowest first

    def studio(self, name: str) -> dict[str, Any]:
        return {
            "name": name,
            "label": self.label,
            "min": min(self.options),
            "max": max(self.options),
            "default": self.default,
            "options": list(self.options.values()),
        }


@dataclass(frozen=True, kw_only=True)
class _CeilingFamily(OwnPaletteFamily):
    settings: Mapping[str, _Choice] = field(default_factory=dict)

    @property
    def controls(self) -> frozenset[str]:  # type: ignore[override]
        return frozenset(self.settings)

    def studio(self) -> dict[str, Any]:
        return {
            **({"settings": [choice.studio(name) for name, choice in self.settings.items()]} if self.settings else {}),
        }

    def body(self, style: int, speed: int, palette: tuple[Rgb, ...], content: Mapping[str, Any]) -> bytes:
        background = self._background(content)
        root = _WIRE.PaletteBody()
        root.effect, root.speed = _Effect(self.code), speed
        if root.has_style:
            root.style = style
        if root.has_direction:
            root.form = style
        for name, choice in self.settings.items():
            value = integer(content, name, min(choice.options), max(choice.options)) if name in content else None
            setattr(root, name, choice.default if value is None else value)
        if root.has_direction:
            root.direction = _Direction(root.direction)
        if background is not None:
            root.background = rgb_node(root, background)
            root.quantity = _BACKGROUND_QUANTITY
        root.num_colours = len(palette)
        root.colours = [rgb_node(root, colour) for colour in palette]
        root.len_body = root.body_size
        return serialize(root, root.encoded_size)

    def _background(self, content: Mapping[str, Any]) -> Rgb | None:
        if self.secondary_default is None:
            if "secondary" in content:
                raise EffectError(f"{self.label} has no background colour")
            return None
        colours = content.get("secondary", [self.secondary_default])
        if not isinstance(colours, list) or len(colours) != 1:
            raise EffectError(f"{self.label} requires one background colour")
        return rgb(colours[0], "secondary")


def _family(
    effect: Any,
    label: str,
    *styles: int,
    speed: int = 50,
    colours: tuple[Rgb, ...] = (),
    most_colours: int = 8,
    background: Rgb | None = None,
    settings: Mapping[str, _Choice] | None = None,
) -> _CeilingFamily:
    """`styles` are sent in menu order: the first is the effect's 1, the next its 2."""
    numbered = tuple(PaletteSubstyle(style, str(number), str(number)) for number, style in enumerate(styles, 1))
    substyles = numbered or (PaletteSubstyle(0, "default", "Default"),)
    return _CeilingFamily(
        int(effect),
        effect.name,
        label,
        substyles,
        start_style=substyles[0].code,
        supports_multi=False,
        speed_min=0,
        speed_max=100,
        speed_default=speed,
        rate="speed",
        palette_min=1,
        palette_max=most_colours,
        colours_default=colours,
        secondary_bounds=(1, 1) if background else None,
        secondary_default=background,
        secondary_label="Background color" if background else None,
        settings=settings or {},
        style_label="Style",
    )


_DIRECTION = _Choice(
    "Direction",
    int(_Direction.clockwise),
    {int(_Direction.counterclockwise): "Counterclockwise", int(_Direction.clockwise): "Clockwise"},
)
_LIGHT_STREAM = _Choice("Light stream", 2, {1: "1", 2: "2", 3: "3"})

PALETTE = PaletteSpec(
    own_subtype=Subtype.native_layers,
    families=(
        _family(_Effect.fade, "Fade", 1, 3),
        _family(_Effect.jumping, "Jumping", 1, 3),
        _family(_Effect.twinkle, "Twinkle", 1, 2, 3),
        _family(_Effect.marquee, "Marquee", 6, 7, 8),
        _family(_Effect.chasing, "Chasing", 5, 4),
        _family(_Effect.spin, "Spin", 5, 4, colours=(RED, YELLOW, GREEN, BLUE, VIOLET), most_colours=5),
        _family(_Effect.crossing, "Crossing", speed=100, colours=(RED, GREEN, BLUE), background=_NEARLY_BLACK),
        _family(
            _Effect.flowing_light,
            "Flowing Light",
            0,
            1,
            settings={"light_stream": _LIGHT_STREAM, "direction": _DIRECTION},
        ),
        _family(_Effect.starry_sky, "Starry Sky", background=BLUE),
        _family(_Effect.stacking, "Stacking", 0, 1, settings={"direction": _DIRECTION}),
    ),
    combined_speed_min=0,
    combined_speed_max=100,
    combined_max=1,
    default_colours=MUSIC_PALETTE,
    start_effect=1,
    combined_families=SAME_FAMILIES,
)
