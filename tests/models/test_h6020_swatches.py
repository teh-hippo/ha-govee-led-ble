import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.runtime.intents import Colour, ColourTemp, SegmentColour, frames
from custom_components.ha_govee_led_ble.runtime.operations import requested_fields
from tests.frames import frame
from tests.identified import resolve_for


@pytest.mark.parametrize("protocol", ["1/1", "1/2", "1/3"])
def test_section_swatches_keep_the_picked_companion_and_mask(protocol: str) -> None:
    model = resolve_for(MODELS["H6020"], protocol=protocol)
    warm = (255, 169, 87)
    outside = (255, 249, 253)
    whole = Colour(warm)
    assert frames(model, whole) == [frame(bytes.fromhex("33051501ffffff0a8cffa9573f"))]
    assert requested_fields(model, whole) == {("colour", n): 2700 for n in range(1, 7)}
    assert frames(model, ColourTemp(2700)) == [frame(bytes.fromhex("33051501ffffff0a8cffae543f"))]

    sections = SegmentColour((((1, 6), warm), ((3,), outside)))
    assert frames(model, sections) == [
        frame(bytes.fromhex("33051501ffffff0a8cffa95721")),
        frame(bytes.fromhex("33051501fff9fd000000000004")),
    ]
    assert requested_fields(model, sections) == {("colour", 1): 2700, ("colour", 6): 2700, ("colour", 3): outside}
