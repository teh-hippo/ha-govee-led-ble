"""Palette effects for the whole lamp and its sections."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ...protocol.converters import Rgb
from ...protocol.frame import child, rgb_node, schema_root, serialize
from ...protocol.writers.effect_bodies import Subtype
from ..editing import EffectError, integer, rgb
from ..vocab import (
    NO_COLOUR,
    PaletteDesign,
    PaletteFamily,
    PaletteSpec,
    PaletteSubstyle,
)
from .music import MUSIC_PALETTE

_WIRE = schema_root("h607c")
_SECTIONS = 2
_NONE = 0  # a section left without an effect
_DEFAULT_SPEED = 50


@dataclass(frozen=True)
class _Section:
    """One section's palette effect."""

    family: int
    style: int
    speed: int
    palette: tuple[Rgb, ...]
    secondary: tuple[Rgb, ...] = ()


_DEFAULT = (PaletteSubstyle(0, "default", "Default"),)

_NUMBERED_STYLES = (PaletteSubstyle(89, "first", "1"), PaletteSubstyle(88, "second", "2"))

_STREAM = (PaletteSubstyle(13, "first", "1"), PaletteSubstyle(14, "second", "2"))

_LAVA = PaletteFamily(
    114,
    "lava",
    "Lava",
    _DEFAULT,
    palette_min=3,
    palette_max=8,
    supports_multi=True,
    speed_default=50,
    rate="speed",
    start_style=0,
    style_label="Style",
    speed_min=1,
    speed_max=100,
)

_WALL = PaletteFamily(
    109,
    "colour_wall",
    "Graffiti",
    _DEFAULT,
    palette_min=2,
    palette_max=8,
    supports_multi=True,
    speed_default=50,
    rate="speed",
    start_style=0,
    style_label="Style",
    speed_min=1,
    speed_max=100,
)

_GLOW = PaletteFamily(
    110,
    "glow",
    "Gleam",
    _DEFAULT,
    secondary_bounds=(1, 1),
    secondary_default=NO_COLOUR,
    secondary_label="Background color",
    palette_max=8,
    supports_multi=True,
    palette_min=1,
    speed_default=50,
    rate="speed",
    start_style=0,
    style_label="Style",
    speed_min=1,
    speed_max=100,
)

_CHASE = PaletteFamily(
    111,
    "chase",
    "Crossing",
    _DEFAULT,
    palette_min=2,
    palette_max=8,
    supports_multi=True,
    speed_default=50,
    rate="speed",
    start_style=0,
    style_label="Style",
    speed_min=1,
    speed_max=100,
)


def _palette(parent: Any, colours: tuple[Rgb, ...]) -> Any:
    palette = child(_WIRE.Palette, parent)
    palette.num_colours = len(colours)
    palette.colours = [rgb_node(palette, value) for value in colours]
    return palette


def _settings(parent: Any, section: _Section) -> Any:
    body = child(_WIRE.Settings, parent, section.family)
    body.style, body.speed = section.style, section.speed
    body.primary = _palette(body, section.palette)
    if body.has_secondary:
        body.secondary = _palette(body, section.secondary)
    return body


def _body(sections: tuple[_Section | None, ...], paired: bool) -> bytes:
    root = _WIRE.SectionPaletteBody()
    root.padding = []
    if not paired and (whole := sections[0]):
        root.family = whole.family
        root.single = _settings(root, whole)
        return serialize(root, root.encoded_size)
    root.family, root.sections = _WIRE.SectionLayout.paired, []
    for index in range(root.section_count):
        record = child(_WIRE.Section, root)
        record.family = record.len_body = 0
        if index < len(sections) and (section := sections[index]):
            record.family = section.family
            record.body = _settings(record, section)
            record.len_body = record.body.encoded_size
        root.sections.append(record)
    return serialize(root, root.encoded_size)


_WHOLE = (
    PaletteFamily(
        106,
        "fade",
        "Gradient",
        _NUMBERED_STYLES,
        palette_min=2,
        palette_max=8,
        supports_multi=True,
        speed_default=50,
        rate="speed",
        start_style=89,
        style_label="Style",
        speed_min=1,
        speed_max=100,
    ),
    PaletteFamily(
        107,
        "breathe",
        "Breathe",
        _NUMBERED_STYLES,
        palette_min=2,
        palette_max=8,
        supports_multi=True,
        speed_default=50,
        rate="speed",
        start_style=89,
        style_label="Style",
        speed_min=1,
        speed_max=100,
    ),
    PaletteFamily(
        108,
        "stream",
        "Rainbow",
        _STREAM,
        palette_min=2,
        palette_max=8,
        supports_multi=True,
        speed_default=50,
        rate="speed",
        start_style=13,
        style_label="Style",
        speed_min=1,
        speed_max=100,
    ),
    _LAVA,
    _WALL,
    PaletteFamily(
        112,
        "shock",
        "Strike",
        _NUMBERED_STYLES,
        supports_multi=False,
        palette_max=8,
        palette_min=1,
        speed_default=50,
        rate="speed",
        start_style=89,
        style_label="Style",
        speed_min=1,
        speed_max=100,
    ),
    _GLOW,
    PaletteFamily(
        113,
        "drip",
        "Dripping",
        _DEFAULT,
        supports_multi=False,
        palette_min=2,
        secondary_bounds=(2, 8),
        secondary_default="palette",
        secondary_label="Moving color",
        fixed_speed=50,
        sent_speed=50,
        palette_max=8,
        speed_default=50,
        rate="speed",
        start_style=0,
        style_label="Style",
        speed_min=1,
        speed_max=100,
    ),
    _CHASE,
)
_COMBINED = (
    PaletteFamily(
        106,
        "fade",
        "Gradient",
        (PaletteSubstyle(89, "initial", "Initial"), *_DEFAULT),
        palette_min=2,
        palette_max=8,
        supports_multi=True,
        speed_default=50,
        rate="speed",
        start_style=89,
        style_label="Style",
        speed_min=1,
        speed_max=100,
    ),
    PaletteFamily(
        107,
        "breathe",
        "Breathe",
        _DEFAULT,
        palette_min=2,
        palette_max=8,
        supports_multi=True,
        speed_default=50,
        rate="speed",
        start_style=0,
        style_label="Style",
        speed_min=1,
        speed_max=100,
    ),
    PaletteFamily(
        108,
        "stream",
        "Rainbow",
        (*_STREAM, PaletteSubstyle(108, "third", "3"), PaletteSubstyle(107, "fourth", "4")),
        palette_min=2,
        palette_max=8,
        supports_multi=True,
        speed_default=50,
        rate="speed",
        start_style=13,
        style_label="Style",
        speed_min=1,
        speed_max=100,
    ),
    _LAVA,
    _WALL,
    _GLOW,
    _CHASE,
    PaletteFamily(
        _NONE,
        "none",
        "None",
        _DEFAULT,
        palette_max=8,
        supports_multi=True,
        palette_min=1,
        speed_default=50,
        rate="speed",
        start_style=0,
        style_label="Style",
        speed_min=1,
        speed_max=100,
    ),
)


def _section(
    data: Mapping[str, Any], families: tuple[PaletteFamily, ...], defaults: Mapping[str, Any]
) -> _Section | None:
    code = integer(data, "family", 0, 255)
    family = next((item for item in families if item.code == code), None)
    chosen = integer(data, "style", 0, 255)
    if family is None or not any(style.code == chosen for style in family.substyles):
        raise EffectError("unknown section palette effect or style")
    if code == _NONE:
        return None
    speed = integer(data if "speed" in data else defaults, "speed", 1, 100)
    if family.sent_speed is not None:
        speed = family.sent_speed
    colours = data.get("palette", defaults.get("palette"))
    if not isinstance(colours, list) or not family.palette_min <= len(colours) <= family.palette_max:
        raise EffectError("invalid section palette size")
    secondary = data.get("secondary", [])
    low, high = family.secondary_bounds or (0, 0)
    if not isinstance(secondary, list) or not low <= len(secondary) <= high:
        raise EffectError("invalid secondary palette size")
    return _Section(
        family.code,
        chosen,
        speed,
        tuple(rgb(value, "palette") for value in colours),
        tuple(rgb(value, "secondary") for value in secondary),
    )


def _encode(content: Mapping[str, Any], effects: Sequence[Any]) -> PaletteDesign:
    if not all(isinstance(effect, Mapping) for effect in effects):
        raise EffectError("a section palette takes a list of effects")
    combined = "effects" in content
    sections = tuple(_section(effect, _COMBINED if combined else _WHOLE, content) for effect in effects)
    lit = tuple(section for section in sections if section)
    if not lit:
        raise EffectError("a section palette needs an effect on at least one section")
    pairs = tuple((section.family, section.style) for section in lit)
    return PaletteDesign(pairs, lit[0].palette, _body(sections, combined))


def _templates() -> dict[str, dict[str, Any]]:
    colours = [list(colour) for colour in MUSIC_PALETTE]
    templates: dict[str, dict[str, Any]] = {}
    for family in _WHOLE:
        for style in family.substyles:
            content: dict[str, Any] = {
                "kind": "palette",
                "family": family.code,
                "style": style.code,
                "speed": family.fixed_speed or _DEFAULT_SPEED,
                "palette": colours[: family.palette_max],
            }
            if family.secondary_bounds:
                content["secondary"] = [list(NO_COLOUR)] if family.secondary_bounds[1] == 1 else colours.copy()
            templates[f"template:native:{family.code}:{style.code}"] = content
    first = _COMBINED[0]
    templates["template:native:paired"] = {
        "kind": "palette_combined",
        "speed": _DEFAULT_SPEED,
        "palette": colours,
        "effects": [{"family": first.code, "style": first.substyles[0].code} for _ in range(_SECTIONS)],
    }
    return templates


PALETTE = PaletteSpec(
    families=_WHOLE,
    combined_speed_min=1,
    combined_speed_max=100,
    combined_families=_COMBINED,
    combined_names=("Pole", "Base"),
    combined_max=_SECTIONS,
    encode=_encode,
    own_subtype=Subtype.section_palette,
    templates=_templates(),
    default_colours=MUSIC_PALETTE,
    start_effect=106,
    combined_start=106,
)
