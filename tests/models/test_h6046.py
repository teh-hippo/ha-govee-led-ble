"""H6046 scene selection."""

import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.runtime.intents import Scene, frames
from tests.frames import frame
from tests.identified import resolve_for


@pytest.mark.parametrize("protocol", ["1/1", "2/1", "2/2"])
def test_white_light_selects_without_uploading_the_parent_effect(protocol: str) -> None:
    model = resolve_for(MODELS["H6046"], protocol=protocol)
    assert frames(model, Scene("white light")) == [frame(0x33, 5, 4, 0x3F, 0x2C)]
