"""Shared resolved editors for saved content and replay."""

from custom_components.ha_govee_led_ble.models.registry import MODELS
from tests.identified import resolve_for

METEORS = next(
    model
    for model in (resolve_for(product, lights=90) for product in MODELS.values())
    if any((preset.preset_id, preset.scene_code) == (19, 504) for preset in model.layered_presets)
)
