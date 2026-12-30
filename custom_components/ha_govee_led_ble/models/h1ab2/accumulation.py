"""Colours that pile up along the strip, with an optional return."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, ClassVar

from ...protocol.converters import Rgb
from ...protocol.frame import rgb_node, schema_root, serialize
from .. import action_labels
from ..editing import EffectError, OwnBody, integer, rgb

if TYPE_CHECKING:
    from ..product import Resolved

_WIRE = schema_root("h1ab2")
_PERCENT = 100
_PALETTE_MAX = 8
_DIRECTIONS = {1: action_labels.CLOCKWISE, 2: action_labels.ANTICLOCKWISE}
_RGB_SIZE = 3
_HEAD_SIZE = 5  # effect, speed, direction, return and colour count


@dataclass(frozen=True)
class AccumulationBody(OwnBody):
    kind: ClassVar[str] = "accumulation"

    speed: int
    direction: int
    return_flag: bool
    palette: tuple[Rgb, ...]

    def encode(self) -> bytes:
        root = _WIRE.AccumulationBody()
        root.speed, root.direction, root.return_flag = self.speed, self.direction, int(self.return_flag)
        root.num_colours = len(self.palette)
        root.colours = [rgb_node(root, colour) for colour in self.palette]
        return serialize(root, _HEAD_SIZE + _RGB_SIZE * len(self.palette))

    def content(self) -> dict[str, Any]:
        return {
            "speed": self.speed,
            "direction": self.direction,
            "return_flag": self.return_flag,
            "palette": [list(colour) for colour in self.palette],
        }

    def studio(self) -> dict[str, Any]:
        return {
            "palette": [1, _PALETTE_MAX],
            "speed": [1, _PERCENT],
            "directions": [{"value": code, "label": name} for code, name in _DIRECTIONS.items()],
        }


def read(_model: Resolved, content: Mapping[str, Any]) -> AccumulationBody:
    if content.get("kind") != AccumulationBody.kind:
        raise EffectError("native family requires accumulation content")
    returning, colours = content.get("return_flag"), content.get("palette")
    if not isinstance(returning, bool):
        raise EffectError("return_flag must be a boolean")
    if not isinstance(colours, list) or not 1 <= len(colours) <= _PALETTE_MAX:
        raise EffectError(f"palette needs 1 to {_PALETTE_MAX} entries")
    return AccumulationBody(
        integer(content, "speed", 1, _PERCENT),
        integer(content, "direction", min(_DIRECTIONS), max(_DIRECTIONS)),
        returning,
        tuple(rgb(colour, "palette") for colour in colours),
    )
