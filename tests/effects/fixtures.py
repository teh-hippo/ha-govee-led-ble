"""Shared resolved editors for saved content and replay."""

from custom_components.ha_govee_led_ble.models.registry import MODELS
from tests.identified import resolve_for

METEORS = resolve_for(next(product for product in MODELS.values() if product.layer_templates), lights=90)
