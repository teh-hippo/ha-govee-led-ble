"""Palette effects for the whole lamp and its sections."""

from typing import Any

from ...protocol.converters import Rgb
from ...protocol.frame import child, rgb_node, schema_root, serialize
from ...protocol.writers.effect_bodies import Subtype
from ..vocab import PaletteFamily, PaletteSpec, PaletteSubstyle, SectionPalette

_WIRE = schema_root("h607c")

_DEFAULT = (PaletteSubstyle(0, "default", "Default"),)

_VARIANTS = (PaletteSubstyle(89, "first", "1"), PaletteSubstyle(88, "second", "2"))

_STREAM = (PaletteSubstyle(13, "first", "1"), PaletteSubstyle(14, "second", "2"))

_LAVA = PaletteFamily(114, "lava", "Lava", _DEFAULT, palette_min=3)

_WALL = PaletteFamily(109, "colour_wall", "Colour Wall", _DEFAULT, palette_min=2)

_GLOW = PaletteFamily(110, "glow", "Glow", _DEFAULT, secondary_bounds=(1, 1))

_CHASE = PaletteFamily(111, "chase", "Chase", _DEFAULT, palette_min=2)


def _palette(parent: Any, colours: tuple[Rgb, ...]) -> Any:
    palette = child(_WIRE.Palette, parent)
    palette.num_colours = len(colours)
    palette.colours = [rgb_node(palette, value) for value in colours]
    return palette


def _settings(parent: Any, section: SectionPalette) -> Any:
    body = child(_WIRE.Settings, parent, section.family)
    body.variant, body.speed = section.variant, section.speed
    body.primary = _palette(body, section.palette)
    if body.has_secondary:
        body.secondary = _palette(body, section.secondary)
    return body


def _body(sections: tuple[SectionPalette, ...], paired: bool) -> bytes:
    root = _WIRE.SectionPaletteBody()
    root.padding = []
    if not paired:
        root.family = sections[0].family
        root.single = _settings(root, sections[0])
        return serialize(root, root.encoded_size)
    root.family, root.sections = _WIRE.SectionLayout.paired, []
    for index in range(root.section_count):
        record = child(_WIRE.Section, root)
        record.family = record.len_body = 0
        if index < len(sections):
            record.family = sections[index].family
            record.body = _settings(record, sections[index])
            record.len_body = record.body.encoded_size
        root.sections.append(record)
    return serialize(root, root.encoded_size)


PALETTE = PaletteSpec(
    families=(
        PaletteFamily(106, "fade", "Fade", _VARIANTS, palette_min=2),
        PaletteFamily(107, "breathe", "Breathe", _VARIANTS, palette_min=2),
        PaletteFamily(108, "stream", "Stream", _STREAM, palette_min=2),
        _LAVA,
        _WALL,
        PaletteFamily(112, "shock", "Shock", _VARIANTS, supports_multi=False),
        _GLOW,
        PaletteFamily(
            113,
            "drip",
            "Drip",
            _DEFAULT,
            supports_multi=False,
            palette_min=2,
            secondary_bounds=(2, 8),
            fixed_speed=50,
        ),
        _CHASE,
    ),
    combined_speed_min=1,
    section_body=_body,
    own_subtype=Subtype.section_palette,
    section_families=(
        PaletteFamily(106, "fade", "Fade", (PaletteSubstyle(89, "initial", "Initial"), *_DEFAULT), palette_min=2),
        PaletteFamily(107, "breathe", "Breathe", _DEFAULT, palette_min=2),
        PaletteFamily(
            108,
            "stream",
            "Stream",
            (*_STREAM, PaletteSubstyle(108, "third", "3"), PaletteSubstyle(107, "fourth", "4")),
            palette_min=2,
        ),
        _LAVA,
        _WALL,
        _GLOW,
        _CHASE,
    ),
)
