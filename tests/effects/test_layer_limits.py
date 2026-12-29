"""Each lamp states how large a layered effect made or edited in Studio may be."""

from copy import deepcopy
from typing import Any

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.content import LAYERED_KIND, SCENE_LAYERED_KIND
from custom_components.ha_govee_led_ble.effects.layers import preset_layer_content
from custom_components.ha_govee_led_ble.effects.scenes import catalogue_content
from custom_components.ha_govee_led_ble.effects.templates import layered_template
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.product import Resolved
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import EffectKind
from tests.identified import resolve_for
from tests.lamps import HRGBIC
from tests.lamps.layered import BLANK_LAYER

RED = [255, 0, 0]


@pytest.mark.parametrize(
    ("layers", "colours", "patterns", "refused"),
    [
        (5, 6, 3, None),
        (6, 1, 1, "at most 5 layers"),
        (1, 7, 1, "at most 6 colours"),
        (1, 1, 4, "at most 3 brightness patterns"),
    ],
)
def test_an_authored_effect_keeps_to_the_limits(layers, colours, patterns, refused) -> None:
    layer = preset_layer_content(BLANK_LAYER)
    layer["palette"] = [RED] * colours
    layer["brightness_patterns"] = layer["brightness_patterns"][:1] * patterns
    content = {"kind": "layered", "layers": [deepcopy(layer) for _ in range(layers)]}
    if refused is None:
        compile_content(resolve_for(HRGBIC), content, draft=True)
        return
    with pytest.raises(EffectError, match=refused):
        compile_content(resolve_for(HRGBIC), content, draft=True)


def _over(layers) -> bool:
    return len(layers) > 5 or any(len(layer["palette"]) > 6 for layer in layers)


def _built_in(kind: str) -> tuple[Resolved, dict[str, Any]]:
    """The first built-in scene or template of this kind that is over the limits."""
    for product in MODELS.values():
        for model in product.variants:
            scenes = model.scenes.by_name.values() if kind == SCENE_LAYERED_KIND and model.scenes else ()
            presets = model.layered_presets if kind == LAYERED_KIND else ()
            for content in (
                *(catalogue_content(model, scene) for scene in scenes),
                *(layered_template(model, preset.preset_id) for preset in presets),
            ):
                if content["kind"] == kind and "grouped" not in content and _over(content["layers"]):
                    return model, content
    raise AssertionError(f"no {kind} is over the limits")


@pytest.mark.parametrize("kind", [SCENE_LAYERED_KIND, LAYERED_KIND])
def test_built_in_content_over_the_limits_can_be_edited_but_not_grown(kind) -> None:
    model, content = _built_in(kind)
    content["layers"][0]["colour_speed"] ^= 1
    compile_content(model, content, draft=True)
    longest = max(content["layers"], key=lambda layer: len(layer["palette"]))
    most = max(8 if kind == LAYERED_KIND else 6, len(longest["palette"]))
    longest["palette"] = [RED] * most
    compile_content(model, content, draft=True)
    longest["palette"].append(RED)
    with pytest.raises(EffectError, match="colours"):
        compile_content(model, content, draft=True)


def test_every_lamp_whose_layers_can_be_edited_states_its_limits() -> None:
    missing = set()
    by_layer_unlike = set()
    for sku, product in MODELS.items():
        for model in product.variants:
            scenes = model.scenes.by_name.values() if model.scenes else ()
            editable = EffectKind.LAYERED in model.effects or any(
                catalogue_content(model, scene)["kind"] == SCENE_LAYERED_KIND for scene in scenes
            )
            limits = model.layer_limits
            if editable and limits is None:
                missing.add(sku)
            by_layer = any("grouped" not in layered_template(model, it.preset_id) for it in model.layered_presets)
            stated = limits is not None and limits.template_colours is not None
            if EffectKind.LAYERED in model.effects and by_layer != stated:
                by_layer_unlike.add(sku)
    assert not missing
    assert not by_layer_unlike
