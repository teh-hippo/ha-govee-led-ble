"""The basic editor derives section one; advanced sections are independent."""

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Any, ClassVar

from ...protocol.converters import Rgb
from ...protocol.frame import child, rgb_node, schema_root, serialize
from ..editing import EffectError, OwnBody, integer, rgb

if TYPE_CHECKING:
    from ..product import Resolved

KELVIN = (1000, 10000)
_BYTE = 0xFF
_PERCENT = 100
_PALETTE_MAX = 8
_FIELDS = {"effect", "speed", "palette", "parameter", "flag", "kelvin", "background"}
_WIRE = schema_root("h1771")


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
class DualBody(OwnBody):
    kind: ClassVar[str] = "dual_section"

    first: Section | None
    second: Section | None
    basic: bool = False

    def __post_init__(self) -> None:
        if self.basic and self.first is not None:
            raise ValueError("a basic effect derives its first section")
        if self.first is None and self.second is None:
            raise ValueError("enable at least one section")

    def encode(self) -> bytes:
        return _encode(self)

    def content(self) -> dict[str, Any]:
        return {"basic": self.basic, "first": _section_content(self.first), "second": _section_content(self.second)}

    def studio(self) -> dict[str, Any]:
        section = self.first or self.second
        assert section is not None
        return {
            "speed": [section.speed_min(first=self.first is not None), _PERCENT],
            "speed_label": "Breath Speed" if section.kelvin else "Speed",
            "kelvin": list(KELVIN),
            "palette": [1, _PALETTE_MAX],
            "brightness": [1, _PERCENT],
            "brightness_label": "Relative brightness",
        }


def _section(parent: Any, section: Section | None, *, first: bool) -> Any:
    node = child(_WIRE.Section, parent, first)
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


def _encode(content: DualBody) -> bytes:
    first, second = content.first, content.second
    if content.basic and second is not None:
        first = basic_first(second)
    root = _WIRE.DualSectionBody()
    body = root.body = child(_WIRE.Sections, root)
    body.tail = b""
    body.first = _section(body, first, first=True)
    body.second = _section(body, second, first=False)
    body.len_first, body.len_second = body.first.encoded_size, body.second.encoded_size
    root.len_body = body.encoded_size
    return serialize(root, root.encoded_size)


def _section_content(section: Section | None) -> dict[str, Any] | None:
    if section is None:
        return None
    return {
        **asdict(section),
        "palette": [list(colour) for colour in section.palette],
        "background": list(section.background) if section.background is not None else None,
    }


def read(model: Resolved, content: Mapping[str, Any]) -> DualBody:
    basic = content.get("basic")
    if (
        content.get("kind") != DualBody.kind
        or set(content) != {"kind", "family", "basic", "first", "second"}
        or not isinstance(basic, bool)
        or (basic and content["first"] is not None)
        or (content["first"] is None and content["second"] is None)
    ):
        raise EffectError("invalid native section selection")
    return DualBody(
        _read_section(model, content["first"], first=True), _read_section(model, content["second"], first=False), basic
    )


def _read_section(model: Resolved, layer: object, *, first: bool) -> Section | None:
    if layer is None:
        return None
    if not isinstance(layer, Mapping) or set(layer) != _FIELDS:
        raise EffectError("invalid section fields")
    effect = integer(layer, "effect", 1, _BYTE)
    parameter = integer(layer, "parameter", 0, _BYTE)
    flag = integer(layer, "flag", 0, _BYTE)
    for preset in model.native_presets:
        assert isinstance(preset.body, DualBody)
        option = preset.body.first if first else preset.body.second
        if option is None or option.effect != effect or flag != option.flag:
            continue
        if option.kelvin:
            if layer["palette"] != [] or layer["background"] is not None:
                raise EffectError("a temperature section cannot take a palette")
            return Section(
                effect,
                integer(layer, "speed", 0, _PERCENT),
                parameter=integer(layer, "parameter", 1, _PERCENT),
                kelvin=integer(layer, "kelvin", *KELVIN),
            )
        if parameter != option.parameter:
            continue
        integer(layer, "kelvin", 0, 0)
        if (option.background is None) != (layer["background"] is None):
            raise EffectError("invalid section background")
        background = None if option.background is None else rgb(layer["background"], "background")
        colours = layer["palette"]
        if not isinstance(colours, list) or not 1 <= len(colours) <= _PALETTE_MAX:
            raise EffectError(f"palette needs 1 to {_PALETTE_MAX} colours")
        return Section(
            effect,
            integer(layer, "speed", option.speed_min(first=first), _PERCENT),
            tuple(rgb(colour, "palette") for colour in colours),
            parameter,
            flag,
            background=background,
        )
    raise EffectError("unsupported effect or style for this section")
