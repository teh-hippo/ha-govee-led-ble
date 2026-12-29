"""Every lamp under every identity that changes what it offers."""

from functools import cache

from custom_components.ha_govee_led_ble.models import registry
from custom_components.ha_govee_led_ble.models.product import Resolved


@cache
def variants() -> tuple[tuple[str, Resolved], ...]:
    """One of each distinct resolved lamp, named by its model."""
    return tuple((sku, model) for sku, product in registry.MODELS.items() for model in product.variants)
