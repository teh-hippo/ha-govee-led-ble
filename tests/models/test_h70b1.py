"""Single-curtain catalogue playback."""

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.content import PALETTE_KIND
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.h70b1.scenes import upload
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.transport import uploads
from custom_components.ha_govee_led_ble.runtime.intents import ColourTemp, Scene, frames
from tests.fake_lamp import frame
from tests.identified import resolve_for


@pytest.mark.parametrize("protocol", ["1/1", "2/1"])
def test_curtain_picker_supplies_the_kelvin_colour(protocol) -> None:
    model = resolve_for(MODELS["H70B1"], firmware="1.00.28", hardware="3.04.01", protocol=protocol)
    assert frames(model, ColourTemp(5500)) == [frame(*bytes.fromhex("33 05 0d ff ee de 15 7c ff ee de"))]


@pytest.mark.parametrize(
    ("protocol", "key", "prefix", "selector"),
    [
        ("1/1", "rainbow swirl", "53 db e4 ee 64 00 02", "33 05 04 32 1e"),
        ("2/1", "fire", "54 0b 00 01 03 4e 01", "33 05 04 34 1d"),
    ],
)
def test_curtain_scene_replaces_catalogue_marker_before_activation(protocol, key, prefix, selector) -> None:
    model = resolve_for(MODELS["H70B1"], firmware="1.00.28", hardware="3.04.01", protocol=protocol)
    sent = frames(model, Scene(key))
    [(_, envelope)] = uploads(sent)
    assert envelope[2:].startswith(bytes.fromhex(prefix))
    assert sent[-1].startswith(bytes.fromhex(selector))


def test_empty_curtain_scene_is_refused() -> None:
    with pytest.raises(ValueError, match="empty curtain scene"):
        upload(b"\x01")


_RAINBOW = [[255, 0, 0], [255, 127, 0], [255, 255, 0], [0, 255, 0], [0, 0, 255], [0, 255, 255], [139, 0, 255]]


@pytest.mark.parametrize(
    ("variant", "speed", "body"),
    [
        (2, 50, "1b 00 07 02 32 01 02 07"),
        (1, 92, "19 00 07 01 5c 07"),
    ],
)
def test_smudge_uploads_the_body_of_the_matching_catalogue_scene(variant, speed, body) -> None:
    model = resolve_for(MODELS["H70B1"], firmware="1.00.28", hardware="3.04.01", protocol="1/1")
    content = {"kind": PALETTE_KIND, "family": 7, "variant": variant, "speed": speed, "palette": _RAINBOW}
    sent = frames(model, compile_content(model, content, diy_code=37).intent)
    [(_, envelope)] = uploads(sent)
    colours = bytes(value for colour in _RAINBOW for value in colour)
    assert envelope[2:].rstrip(b"\0") == b"\x54" + bytes.fromhex(body) + colours
    assert sent[-1][:5] == bytes.fromhex("33 05 0a 25 00")


def test_smudge_graffiti_has_no_cover_settings() -> None:
    model = resolve_for(MODELS["H70B1"], protocol="1/1")
    content = {"kind": PALETTE_KIND, "family": 7, "variant": 1, "speed": 50, "palette": _RAINBOW, "direction": 1}
    with pytest.raises(EffectError, match="no direction"):
        compile_content(model, content, diy_code=37)
