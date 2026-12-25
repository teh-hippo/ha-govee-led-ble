"""Expand grouped template input; expanded layer records are never read back into this editor."""

from collections.abc import Mapping
from typing import Any

from ..models.editing import EffectError, integer, rgb
from ..models.grouped_layers import GroupedTemplates
from ..models.product import Resolved
from ..models.registry import MODELS
from ..models.vocab import Recipe
from .layers import preset_layer_content


def template(model: Resolved, preset_id: int) -> dict[str, Any] | None:
    templates = model.product.grouped_templates
    if model.layered_recipe is not Recipe.GROUPED_METEORS or templates is None or preset_id not in templates.menu:
        return None
    _, family, _ = templates.menu[preset_id]
    palettes = [[list(colour) for colour in group] for group in family.palettes]
    return {
        "kind": "layered",
        "preset_id": preset_id,
        "layers": [],
        "grouped": {
            "recipe": Recipe.GROUPED_METEORS.value,
            "lights": model.lights,
            "value": family.default,
            "palettes": palettes,
        },
        "editor": {
            "groups": family.groups,
            "control": family.control,
            "minimum": family.minimum,
        },
    }


def _saved_templates() -> GroupedTemplates:
    """Whose templates a draft uses when it is saved with no lamp chosen."""
    return next(product.grouped_templates for product in MODELS.values() if product.grouped_templates)


def materialise(content: Mapping[str, Any], model: Resolved | None = None) -> dict[str, Any]:
    """Store expanded records at the draft's geometry; require a matching grant before previewing it."""
    if content.get("kind") != "layered" or "grouped" not in content:
        return dict(content)
    draft = content["grouped"]
    if content.get("layers") != [] or not isinstance(draft, Mapping) or draft.get("recipe") != Recipe.GROUPED_METEORS:
        raise EffectError("expected a fresh grouped template without expanded layer records")
    templates = (model.product.grouped_templates if model else None) or _saved_templates()
    menu = templates.menu
    preset_id = integer(content, "preset_id", min(menu), max(menu))
    lights = integer(draft, "lights", 1, 0xFFFF)
    if model is not None and (model.layered_recipe is not Recipe.GROUPED_METEORS or lights != model.lights):
        raise EffectError("grouped template does not match the current lamp geometry or recipe")
    entry = menu.get(preset_id)
    if entry is None:
        raise EffectError("unknown grouped template")
    _, family, direction = entry
    if "direction" in draft and integer(draft, "direction", 0, family.directions - 1) != direction:
        raise EffectError("direction conflicts with the selected template")
    value = integer(draft, "value", family.minimum, 255)
    palettes = draft.get("palettes")
    if not isinstance(palettes, list) or len(palettes) != len(family.groups):
        raise EffectError("wrong number of template colour groups")
    presets = templates.seeds(lights) if model is None else model.layered_presets
    seed = next(p for p in presets if p.preset_id == preset_id)
    layers = [preset_layer_content(layer) for layer in seed.layers]
    for palette, (label, minimum), indices in zip(palettes, family.groups, family.targets, strict=True):
        if not isinstance(palette, list) or not minimum <= len(palette) <= templates.max_colours:
            raise EffectError(f"{label} needs {minimum} to {templates.max_colours} colours")
        colours = [list(rgb(colour, label)) for colour in palette]
        for offset, index in enumerate(indices):
            layers[index]["palette"] = colours[offset :: len(indices)]
    for layer in layers:
        if family.control == "Speed":
            layer["overall_movement"]["speed"] = value
        else:
            for pattern in layer["brightness_patterns"]:
                pattern["scope_high"] = value
                if family.set_low:
                    pattern["scope_low"] = value
    return {"kind": "layered", "preset_id": preset_id, "layers": layers}
