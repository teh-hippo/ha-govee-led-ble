"""Bind declared design editors to their authoring data and upload families."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from .authoring import PaintSpec, PaletteSpec, resolve_palette
from .effects import EffectKind, NativeEffects, NativeFamily, NativePreset
from .layered_presets import LayeredLayerSpec, LayeredPreset

if TYPE_CHECKING:
    from .product import Menu, Resolved

type Layers = tuple[LayeredPreset, ...] | Callable[[int], tuple[LayeredPreset, ...]]  # the last for a light count
type Choices = PaintSpec | PaletteSpec | NativeEffects | Layers


@dataclass(frozen=True, slots=True)
class Editors:
    paint: PaintSpec | None = None
    palette: PaletteSpec | None = None
    layered_presets: tuple[LayeredPreset, ...] = ()
    blank_layer: LayeredLayerSpec | None = None  # what a new layered effect starts with
    native_presets: tuple[NativePreset, ...] = ()
    native_families: Mapping[int, NativeFamily] = field(default_factory=dict)
    default_effect_families: frozenset[str] | None = None


def _layers(model: Resolved, editor: Menu) -> tuple[LayeredPreset, ...]:
    if isinstance(editor.choices, tuple):
        return editor.choices
    lights = model.lights
    return editor.choices(lights) if callable(editor.choices) and lights is not None and lights >= 1 else ()


def bind_designs(model: Resolved) -> Editors:
    """Bind only the editors admitted by the resolved product."""
    from .product import PaletteMenu  # noqa: PLC0415 - product imports the design binder.

    menus = [design.editor for design in model.designs]
    choices = [menu.choices for menu in menus]
    native = [choice for choice in choices if isinstance(choice, NativeEffects)]
    return Editors(
        paint=next((choice for choice in choices if isinstance(choice, PaintSpec)), None),
        palette=next(
            (resolve_palette(menu.choices) for menu in menus if isinstance(menu.choices, PaletteSpec)),
            None,
        ),
        layered_presets=next(
            (_layers(model, design.editor) for design in model.designs if EffectKind.LAYERED in design.kinds), ()
        ),
        blank_layer=next((menu.blank_layer for menu in menus if menu.blank_layer), None),
        native_presets=tuple(preset for effects in native for preset in effects.presets),
        native_families={code: family for effects in native for code, family in effects.families.items()},
        default_effect_families=frozenset({"video"})
        if any(isinstance(menu, PaletteMenu) and menu.for_video for menu in menus)
        else None,
    )
