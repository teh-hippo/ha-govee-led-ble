"""Bind declared design editors to their authoring data and upload families."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from .authoring import PaintSpec, PaletteSpec, resolve_palette
from .effects import EffectKind, NativeEffects, NativeFamily, NativePreset, SectionEditor
from .layered_presets import LayeredPreset

if TYPE_CHECKING:
    from .product import Menu, Resolved

type Layers = tuple[LayeredPreset, ...] | Callable[[int], tuple[LayeredPreset, ...]]  # the last for a light count
type Choices = PaintSpec | PaletteSpec | NativeEffects | Layers


@dataclass(frozen=True, slots=True)
class Editors:
    paint: PaintSpec | None = None
    palette: PaletteSpec | None = None
    layered_presets: tuple[LayeredPreset, ...] = ()
    native_presets: tuple[NativePreset, ...] = ()
    native_starts: tuple[NativePreset, ...] = ()
    section_editor: SectionEditor | None = None
    section_sources: Mapping[str, NativePreset] = field(default_factory=dict)  # by "first" and "second"
    native_families: Mapping[int, NativeFamily] = field(default_factory=dict)
    default_effect_families: frozenset[str] | None = None


def _layers(model: Resolved, editor: Menu) -> tuple[LayeredPreset, ...]:
    if isinstance(editor.choices, tuple):
        return editor.choices
    lights = model.lights
    return editor.choices(lights) if callable(editor.choices) and lights is not None else ()


def bind_designs(model: Resolved) -> Editors:
    """Bind only the editors admitted by the resolved product."""
    from .product import PaletteMenu  # noqa: PLC0415 - product imports the design binder.

    menus = [design.editor for design in model.designs]
    choices = [menu.choices for menu in menus if menu.paint_count != 0]  # nothing to paint on without lights
    native = [choice for choice in choices if isinstance(choice, NativeEffects)]
    layered = next(
        (_layers(model, design.editor) for design in model.designs if EffectKind.LAYERED in design.kinds), ()
    )
    edits_scenes = any(preset.scene_code is not None for preset in layered)
    if model.scenes and edits_scenes is (model.scenes.edited_start is None):
        raise ValueError(f"{model.sku} states how an edited scene starts when it offers scene layers, and only then")
    return Editors(
        paint=next((choice for choice in choices if isinstance(choice, PaintSpec)), None),
        palette=next(
            (resolve_palette(menu.choices) for menu in menus if isinstance(menu.choices, PaletteSpec)),
            None,
        ),
        layered_presets=layered,
        native_presets=tuple(preset for effects in native for preset in effects.presets),
        native_starts=tuple(
            preset for effects in native for preset in effects.presets if preset.preset_id == effects.start
        ),
        section_editor=next((effects.sections for effects in native if effects.sections), None),
        section_sources={
            end: preset
            for effects in native
            if effects.sections
            for preset in effects.presets
            for end, source in (("first", effects.sections.first), ("second", effects.sections.second))
            if preset.preset_id == source
        },
        native_families={code: family for effects in native for code, family in effects.families.items()},
        default_effect_families=next((menu.listed_families for menu in menus if isinstance(menu, PaletteMenu)), None),
    )
