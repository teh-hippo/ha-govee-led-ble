"""Lamps wait before each write of an upload that travels in large packets."""

import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.transport import Transfer
from custom_components.ha_govee_led_ble.runtime.intents import NativeEffect, Scene
from tests.identified import before_write_interval, resolve_for


@pytest.mark.parametrize("sku", ["H6020", "H60A6", "H7046"])
def test_large_packet_scenes_and_uploads_wait_before_each_write(sku: str) -> None:
    model = resolve_for(MODELS[sku])
    assert model.scenes is not None
    large = {code for code, family in model.native_families.items() if family.transfer is Transfer.WORD_INDEX}
    scene = next(key for key, each in model.scenes.by_name.items() if each.native_family in large)
    assert before_write_interval(model, Scene(scene)) == 0.015
    family = model.scenes.by_name[scene].native_family
    assert family is not None
    edited = NativeEffect(model.native_families[family].open_scene, 1, family, scene=True)
    assert before_write_interval(model, edited) == 0.015
    routes = [route for route in model.effects.values() if route.transfer is Transfer.WORD_INDEX]
    assert routes and all(route.before_write_interval == 0.015 for route in routes)
