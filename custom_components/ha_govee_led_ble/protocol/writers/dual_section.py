"""The basic editor derives section one; advanced sections are independent."""

from dataclasses import dataclass
from typing import Any

from .. import load_generated_class
from ..converters import Rgb
from ..frame import child, rgb_node, serialize

Dual = load_generated_class("dual_section", "DualSection")


@dataclass(frozen=True)
class Section:
    effect: int
    speed: int = 50
    palette: tuple[Rgb, ...] = ()
    parameter: int = 0
    flag: int = 0
    kelvin: int = 0
    background: Rgb | None = None

    def speed_min(self, *, first: bool) -> int:
        return 0 if self.kelvin or (not first and self.effect in {1, 2, 11}) else 1


@dataclass(frozen=True)
class DualBody:
    first: Section | None
    second: Section | None
    basic: bool = False

    def __post_init__(self) -> None:
        if self.basic and self.first is not None:
            raise ValueError("a basic effect derives its first section")
        if self.first is None and self.second is None:
            raise ValueError("enable at least one section")


def _section(parent: Any, section: Section | None, *, first: bool) -> Any:
    node = child(Dual.Section, parent, first)
    node.tail = b""
    node.enabled = int(section is not None)
    if section is None:
        return node
    node.effect, node.speed = section.effect, section.speed
    node.parameter, node.flag = section.parameter, section.flag
    if node.temperature:
        node.kelvin = section.kelvin
        return node
    node.num_colours = len(section.palette)
    node.colours = [rgb_node(node, colour) for colour in section.palette]
    if node.has_background:
        if section.background is None:
            raise ValueError("the section needs a background")
        node.background = rgb_node(node, section.background)
    return node


def basic_first(second: Section) -> Section:
    if second.kelvin:
        return Section(1, second.speed, parameter=second.parameter, kelvin=second.kelvin)
    return Section(4, second.speed, second.palette)


def catalogue_body(content: DualBody) -> bytes:
    """Only the catalogue wraps the length-prefixed body in a marker."""
    return bytes(load_generated_class("native_layers", "NativeLayers").marker) + encode(content)


def encode(content: DualBody) -> bytes:
    first, second = content.first, content.second
    if content.basic and second is not None:
        first = basic_first(second)
    root = Dual()
    body = root.body = child(Dual.Sections, root)
    body.tail = b""
    body.first = _section(body, first, first=True)
    body.second = _section(body, second, first=False)
    body.len_first, body.len_second = body.first.encoded_size, body.second.encoded_size
    root.len_body = body.encoded_size
    return serialize(root, root.encoded_size)
