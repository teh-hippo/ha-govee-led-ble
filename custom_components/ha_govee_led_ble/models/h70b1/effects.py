"""Advanced effects the curtain builds from its own settings."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, ClassVar

from ...protocol.converters import Rgb
from ...protocol.frame import child, rgb_node, schema_root, serialize
from ...protocol.writers.effect_bodies import Subtype
from ..editing import EffectError, integer
from ..vocab import OwnPaletteFamily, PaletteSpec, PaletteSubstyle

_WIRE = schema_root("h70b1")
_RGB_SIZE = 3
_HEAD_SIZE = 5  # effect length, effect, variant and speed
_PALETTE_HEAD = 1


@dataclass(frozen=True)
class _Setting:
    label: str
    default: int
    low: int
    high: int
    variants: tuple[int, ...]  # the variants that have it
    choices: tuple[str, ...] = ()  # labels for low to high
    wire: Callable[[int], Any] = int

    def studio(self, name: str) -> dict[str, Any]:
        return {
            "name": name,
            "label": self.label,
            "min": self.low,
            "max": self.high,
            "default": self.default,
            "variants": list(self.variants),
            **({"options": list(self.choices)} if self.choices else {}),
        }


@dataclass(frozen=True, kw_only=True)
class _CurtainFamily(OwnPaletteFamily):
    controls: ClassVar[frozenset[str]] = frozenset({"colourful", "direction"})
    body_type: Any
    variant_type: Callable[[int], Any]
    settings: Mapping[str, _Setting] = field(default_factory=dict)

    def studio(self) -> dict[str, Any]:
        return {"settings": [spec.studio(name) for name, spec in self.settings.items()]} if self.settings else {}

    def body(self, variant: int, speed: int, palette: tuple[Rgb, ...], content: Mapping[str, Any]) -> bytes:
        offered = {name: spec for name, spec in self.settings.items() if variant in spec.variants}
        if extra := sorted(name for name in self.controls & content.keys() if name not in offered):
            raise EffectError(f"this {self.label} variant has no {', '.join(extra)}")
        root = _WIRE.CurtainEffect()
        root.effect = _WIRE.CurtainEffectType(self.code)
        body = root.settings = child(self.body_type, root)
        body.variant, body.speed = self.variant_type(variant), speed
        for name, spec in offered.items():
            value = integer(content, name, spec.low, spec.high) if name in content else spec.default
            setattr(body, name, spec.wire(value))
        body.palette = child(_WIRE.CurtainPalette, body)
        body.palette.num_colours = len(palette)
        body.palette.colours = [rgb_node(body.palette, colour) for colour in palette]
        size = _HEAD_SIZE + len(offered) + _PALETTE_HEAD + _RGB_SIZE * len(palette)
        root.len_effect = size - 2
        return serialize(root, size)


_GRAFFITI, _COVER = int(_WIRE.SmudgeVariant.graffiti), int(_WIRE.SmudgeVariant.cover)

_SMUDGE = _CurtainFamily(
    code=int(_WIRE.CurtainEffectType.smudge),
    key="smudge",
    label="Smudge",
    substyles=(PaletteSubstyle(_GRAFFITI, "graffiti", "Graffiti"), PaletteSubstyle(_COVER, "cover", "Cover")),
    supports_multi=False,
    speed_default=50,
    body_type=_WIRE.Smudge,
    variant_type=_WIRE.SmudgeVariant,
    settings={
        "colourful": _Setting("Colorful", 1, 0, 1, (_COVER,), ("Off", "On")),
        "direction": _Setting("Direction", 2, 1, 2, (_COVER,), ("Up", "Down"), _WIRE.CoverDirection),
    },
)

PALETTE = PaletteSpec(families=(_SMUDGE,), own_subtype=Subtype.curtain_animation)
