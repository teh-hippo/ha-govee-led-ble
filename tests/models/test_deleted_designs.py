"""A deleted bulb design leaves its effects as they were, in warm white."""

from typing import Any

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.models.product import Resolved
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.studio import Studio
from custom_components.ha_govee_led_ble.studio.projection import catalogue
from tests.identified import resolve_for


def _h7046_drawing(model: Resolved, mode: str) -> dict[str, Any]:
    """Two layers, neither as a new drawing starts."""
    content = catalogue(model)["drawing"]["content"]
    layer = content["layers"][0]
    layer["role"] = "frame" if mode == "animation" else "overlay"
    layer["duration"] += 10
    layer["pixels"][54] = [1, 2, 3]
    return content | {"mode": mode, "brightness": 40, "layers": [layer, {**layer, "speed": 70}]}


@pytest.mark.parametrize("mode", ["overlay", "animation"])
async def test_a_deleted_drawing_changes_only_its_colours(hass, mode: str) -> None:
    studio = Studio(hass)
    await studio.load()
    model = resolve_for(MODELS["H7046"], firmware="1.01.26", hardware="3.07.01", protocol="1/3")
    drawing = _h7046_drawing(model, mode)
    design = await studio.saved.create("Stars", drawing, None)
    effect = await studio.saved.create(
        "Patio", {"kind": "grouped", "groups": [{"bulbs": [1], "design_id": design.id}]}, None
    )
    await studio.saved.delete(design.id, design.version, design.updated_at)
    content = studio.library.get(effect.id).content
    warm = [255, 214, 170]
    expected = drawing | {
        "background": warm,
        "layers": [
            {**layer, "pixels": [None if pixel is None else warm for pixel in layer["pixels"]]}
            for layer in drawing["layers"]
        ],
    }
    assert content["groups"][0]["child"] == expected
    assert compile_content(model, content, diy_code=23)


async def test_a_deleted_text_layer_keeps_its_words_in_warm_white(hass) -> None:
    studio = Studio(hass)
    await studio.load()
    text = {"value": "HI", "colour": [1, 2, 3], "size": "small", "position": "top"}
    layer = {"role": "overlay", "action": 3, "pixels": [], "text": text}
    drawing = {"kind": "drawing", "mode": "overlay", "background": [0, 0, 0], "brightness": 40, "layers": [layer]}
    design = await studio.saved.create("Words", drawing, None)
    effect = await studio.saved.create(
        "Patio", {"kind": "grouped", "groups": [{"bulbs": [1], "design_id": design.id}]}, None
    )
    await studio.saved.delete(design.id, design.version, design.updated_at)
    kept = studio.library.get(effect.id).content["groups"][0]["child"]["layers"][0]
    assert kept == layer | {"text": text | {"colour": [255, 214, 170]}}
