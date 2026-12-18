"""Single-curtain catalogue playback."""

import pytest

from custom_components.ha_govee_led_ble.models.h70b1 import MODEL
from custom_components.ha_govee_led_ble.models.vocab import resolve
from custom_components.ha_govee_led_ble.protocol.transport import uploads
from custom_components.ha_govee_led_ble.runtime.intents import Scene, frames


@pytest.mark.parametrize(
    ("protocol", "key", "prefix", "selector"),
    [
        ((1, 1), "rainbow swirl", "53 db e4 ee 64 00 02", "33 05 04 32 1e"),
        ((2, 1), "fire", "54 0b 00 01 03 4e 01", "33 05 04 34 1d"),
    ],
)
def test_curtain_scene_replaces_catalogue_marker_before_activation(protocol, key, prefix, selector) -> None:
    model = resolve(MODEL, "1.00.28", "3.04.01", protocol)
    sent = frames(model, Scene(key))
    [(_, envelope)] = uploads(sent)
    assert envelope[2:].startswith(bytes.fromhex(prefix))
    assert sent[-1].startswith(bytes.fromhex(selector))
