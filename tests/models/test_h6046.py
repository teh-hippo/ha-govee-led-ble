"""H6046 scene selection."""

import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.runtime.intents import Scene, frames
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from tests.frames import frame
from tests.identified import resolve_for


@pytest.mark.parametrize("protocol", ["1/1", "2/1", "2/2"])
def test_white_light_selects_without_uploading_the_parent_effect(protocol: str) -> None:
    model = resolve_for(MODELS["H6046"], protocol=protocol)
    assert frames(model, Scene("white light")) == [frame(0x33, 5, 4, 0x3F, 0x2C)]


@pytest.mark.parametrize(
    ("reply", "colour", "complete"),
    [
        ("03 2a 00 00", None, True),
        ("03 2a 01 01 0a141e 0a141e", (10, 20, 30), True),
        ("03 2a 00 01 000000 0a141e", (10, 20, 30), True),
        ("05 2a 01 0a141e 000000", (10, 20, 30), True),
        ("05 2a 01 0a141e 040506", None, False),
        ("06 2a 01 000000 000000", None, False),
    ],
)
def test_music_reports_a_colour_for_each_bar(reply: str, colour, complete: bool) -> None:
    model = resolve_for(MODELS["H6046"], protocol="1/1")
    decoded = decode(model, frame(0xAA, 5, 0x13, bytes.fromhex(reply)))
    assert isinstance(decoded, Reply) and (observed := decoded.inline_music)
    assert (observed.sensitivity, observed.colour, observed.complete) == (42, colour, complete)
