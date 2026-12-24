"""Use the strip with Studio editors for entry and WebSocket contracts."""

import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from tests.lamps import HVIDEO, PARTS
from tests.lamps.editors import STUDIO


@pytest.fixture(autouse=True)
def studio_product(monkeypatch):
    for product in (STUDIO, HVIDEO, PARTS):
        monkeypatch.setitem(MODELS, product.sku, product)
