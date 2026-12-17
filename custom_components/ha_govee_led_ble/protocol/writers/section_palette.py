"""Single and dual section palette uploads."""

from dataclasses import dataclass
from typing import Any

from ..converters import Rgb
from ..frame import child, rgb_node, schema_root, serialize
from ..transport import fragment_byte_indexed
from .effect_bodies import Subtype

SectionPalette = schema_root("section_palette")


@dataclass(frozen=True)
class Section:
    family: int
    variant: int
    speed: int
    palette: tuple[Rgb, ...]
    secondary: tuple[Rgb, ...] = ()


def _palette(parent: Any, colours: tuple[Rgb, ...]) -> Any:
    palette = child(SectionPalette.Palette, parent)
    palette.num_colours = len(colours)
    palette.colours = [rgb_node(palette, value) for value in colours]
    return palette


def _settings(parent: Any, section: Section) -> Any:
    body = child(SectionPalette.Settings, parent, section.family)
    body.variant, body.speed = section.variant, section.speed
    body.primary = _palette(body, section.palette)
    if body.has_secondary != bool(section.secondary):
        raise ValueError("secondary palette does not match the section family")
    if body.has_secondary:
        body.secondary = _palette(body, section.secondary)
    return body


def upload(sections: tuple[Section, ...], *, paired: bool) -> list[bytes]:
    root = SectionPalette()
    if not 1 <= len(sections) <= (root.section_count if paired else 1):
        raise ValueError("invalid number of section palettes")
    root.padding = []
    root.family = SectionPalette.Layout.paired if paired else sections[0].family
    if paired:
        root.sections = []
        for index in range(root.section_count):
            record = child(SectionPalette.Section, root)
            if index < len(sections):
                record.family = sections[index].family
                record.body = _settings(record, sections[index])
                record.len_body = record.body.encoded_size
            else:
                record.family, record.len_body = 0, 0
            root.sections.append(record)
    else:
        root.single = _settings(root, sections[0])
    return fragment_byte_indexed(Subtype.section_palette, serialize(root, root.encoded_size))
