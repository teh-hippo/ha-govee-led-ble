"""Bind declared design editors to their authoring data and upload families."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from .authoring import PALETTE_MUSIC, STANDARD_PALETTE, PaintSpec, PaletteSpec, resolve_palette
from .effects import EffectKind, NativeEffects, NativeFamily, NativePreset
from .layer_patterns import rgbic_variants
from .layered_presets import LayeredPreset, rgbic_layered_presets
from .normal_presets import normal_presets

if TYPE_CHECKING:
    from .product import Menu, Resolved

type Choices = PaintSpec | PaletteSpec | NativeEffects | tuple[LayeredPreset, ...]


@dataclass(frozen=True, slots=True)
class Editors:
    paint: PaintSpec | None = None
    palette: PaletteSpec | None = None
    layered_presets: tuple[LayeredPreset, ...] = ()
    native_presets: tuple[NativePreset, ...] = ()
    native_families: Mapping[int, NativeFamily] = field(default_factory=dict)
    default_effect_families: frozenset[str] | None = None


def _layers(model: Resolved, editor: Menu) -> tuple[LayeredPreset, ...]:
    if isinstance(editor.choices, tuple):
        return editor.choices
    lights = model.lights
    if editor.name == "stock_layers" or lights is None or lights < 1:
        return ()
    if editor.name == "grouped_meteors_layers":
        templates = model.product.grouped_templates
        return templates.seeds(lights) if templates else ()
    if editor.name == "rgbic_layers" or editor.options.get("recipe") == "rgbic":
        presets = rgbic_layered_presets(lights)
        return rgbic_variants(presets, lights) if editor.options.get("variants") else presets
    return normal_presets(lights)


def _palette(editor: Menu) -> PaletteSpec:
    options = editor.options
    palette = editor.choices if isinstance(editor.choices, PaletteSpec) else STANDARD_PALETTE
    if options.get("combined_speed_min") == 1:
        palette = replace(palette, combined_speed_min=1)
    if options.get("hide_music_rate"):
        families = tuple(
            replace(family, fixed_speed=50) if family is PALETTE_MUSIC else family for family in palette.families
        )
        palette = replace(palette, families=families)
    return resolve_palette(palette)


def bind_designs(model: Resolved) -> Editors:
    """Bind only the editors admitted by the resolved product."""
    menus = [design.editor for design in model.designs]
    choices = [menu.choices for menu in menus]
    native = [choice for choice in choices if isinstance(choice, NativeEffects)]
    return Editors(
        paint=next((choice for choice in choices if isinstance(choice, PaintSpec)), None),
        palette=next((_palette(menu) for menu in menus if menu.name == "palettes"), None),
        layered_presets=next(
            (_layers(model, design.editor) for design in model.designs if EffectKind.LAYERED in design.kinds), ()
        ),
        native_presets=tuple(preset for effects in native for preset in effects.presets),
        native_families={code: family for effects in native for code, family in effects.families.items()},
        default_effect_families=frozenset({"video"}) if any(menu.options.get("video_only") for menu in menus) else None,
    )
