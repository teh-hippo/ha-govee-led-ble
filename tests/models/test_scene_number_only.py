"""Identities that are sent a scene's number where later firmware is sent the whole scene."""

import pytest

from custom_components.ha_govee_led_ble.models.catalogue import SceneType
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.runtime.intents import Scene, frames
from tests.identified import resolve_for

# sku, protocol, hardware, firmware, the whole scene catalogue is chosen by number
BOUNDARIES = [
    *(
        (sku, protocol, "1.00.03", firmware, by_number)
        for sku in ("H6102", "H6125", "H6127")
        for protocol, firmware, by_number in (
            ("10/1", "1.03.01", True),
            ("10/1", "1.03.99", True),
            ("10/1", "1.04.00", False),
            ("10/3", "1.03.01", True),
            ("10/3", "1.04.00", False),
            (None, "1.03.01", True),
            (None, "1.04.00", False),
            ("10/2", "1.03.99", False),
            ("1/2", "1.03.99", False),
        )
        if not (sku == "H6102" and protocol == "10/3")  # H6102 has no 10/3
    ),
    ("H6144", "2/1", "1.00.01", "1.03.99", True),
    ("H6144", "2/1", "2.01.00", "1.03.99", True),
    ("H6144", "2/1", "1.00.01", "1.04.00", False),
    ("H6144", "1/2", "1.00.01", "1.03.99", False),
    *(
        ("H6117", protocol, hardware, firmware, by_number)
        for protocol in ("1/1", "1/2", "2/1", "3/1", None)
        for hardware, firmware, by_number in (
            ("1.00.02", "1.03.99", True),
            ("1.00.02", "1.04.00", False),
        )
    ),
]


@pytest.mark.parametrize(("sku", "protocol", "hardware", "firmware", "by_number"), BOUNDARIES)
def test_the_whole_catalogue_is_chosen_by_number_below_the_boundary(
    sku, protocol, hardware, firmware, by_number
) -> None:
    model = resolve_for(MODELS[sku], protocol, name=f"ihoment_{sku}_AB12", firmware=firmware, hardware=hardware)
    assert model.scenes is not None
    assert model.scenes.selects_every_scene is by_number
    assert model.scenes.uploads is not by_number
    if not by_number:
        return
    key, layered = next(
        (key, scene) for key, scene in model.scenes.by_name.items() if scene.scene_type is SceneType.LAYERED
    )
    assert frames(model, Scene(key)) == [model.scenes.start(layered.code)]
