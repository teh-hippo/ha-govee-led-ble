"""Shared resolved editors for saved content and replay."""

from custom_components.ha_govee_led_ble.models.registry import MODELS

METEORS = next(product for product in MODELS.values() if product.layer_templates).resolve(lights=90)
