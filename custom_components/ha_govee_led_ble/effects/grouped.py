"""Expand a lamp's grouped layer templates; expanded records are never read back into that editor."""

from collections.abc import Mapping
from typing import Any

from ..models.editing import EffectError
from ..models.layered_presets import LayerTemplates
from ..models.product import Resolved
from ..models.registry import MODELS
from ..models.vocab import EffectKind
from .layers import preset_layer_content


def _templates(recipe: object, model: Resolved | None) -> LayerTemplates:
    """The templates a draft names; a draft can be saved with no lamp chosen."""
    products = list(MODELS.values()) if model is None else [model.product]
    granted = model is None or EffectKind.LAYERED in model.effects
    for templates in (product.layer_templates for product in products if granted):
        if templates is not None and templates.recipe == recipe:
            return templates
    raise EffectError("no lamp offers this template recipe")


def materialise(content: Mapping[str, Any], model: Resolved | None = None) -> dict[str, Any]:
    """Store expanded records at the draft's geometry; require a matching grant before previewing it."""
    if content.get("kind") != "layered" or "grouped" not in content:
        return dict(content)
    draft = content["grouped"]
    if content.get("layers") != [] or not isinstance(draft, Mapping):
        raise EffectError("expected a fresh grouped template without expanded layer records")
    layers = _templates(draft.get("recipe"), model).expand(content, model.lights if model else None)
    return {
        "kind": "layered",
        "preset_id": content["preset_id"],
        "layers": [preset_layer_content(layer) for layer in layers],
    }
