"""Bytes and waits taken from the app for choices several lamps make for themselves."""

import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.runtime.intents import (
    Colour,
    LayeredEffect,
    PaintDiy,
    Scene,
    before_write_interval,
    frames,
)
from tests.identified import resolve_for

TV_BACKLIGHTS = ("H6097", "H6099", "H605C", "H66A0", "H8604")
SWATCH = (255, 185, 105)  # 3000 K on the white table
PAINT = PaintDiy(0, 50, 100, (0, 0, 0), None, (((255, 0, 0), (0,)),), 1)
LAYERED = LayeredEffect((), 1)


@pytest.mark.parametrize("sku", [*TV_BACKLIGHTS, "H6199"])
def test_a_picked_white_is_sent_as_that_white(sku: str) -> None:
    protocol = "2/1" if sku == "H6199" else "1/1"
    sent = frames(resolve_for(MODELS[sku], protocol=protocol), Colour(SWATCH))[-1]
    assert sent[:12] == bytes.fromhex("33051501ffffff0bb8ffb969")


@pytest.mark.parametrize(
    ("colour", "sent"), [((255, 0, 0), "33050bff000007d0"), (SWATCH, "33050bffb9690bb8")], ids=["red", "white"]
)
def test_h6199_1_1_sends_a_temperature_with_every_picked_colour(colour: tuple[int, int, int], sent: str) -> None:
    packet = frames(resolve_for(MODELS["H6199"], protocol="1/1"), Colour(colour))[-1]
    assert packet[:8] == bytes.fromhex(sent)


@pytest.mark.parametrize("sku", TV_BACKLIGHTS)
@pytest.mark.parametrize(
    ("hardware", "scene", "drawn"),
    [("1.00.01", 0.12, 0.12), ("2.01.00", 0.12, 0.0), ("2.02.00", 0.0, 0.0), ("3.02.01", 0.0, 0.0)],
)
def test_tv_backlight_upload_waits(sku: str, hardware: str, scene: float, drawn: float) -> None:
    model = resolve_for(MODELS[sku], protocol="1/1", hardware=hardware)
    assert model.scenes is not None
    assert before_write_interval(model, Scene(next(iter(model.scenes.by_name)))) == scene
    assert (before_write_interval(model, LAYERED) or 0.0) == drawn
    assert (before_write_interval(model, PAINT) or 0.0) == (0.0 if sku == "H8604" else drawn)


def test_h605c_offers_no_camera_position() -> None:
    model = resolve_for(MODELS["H605C"])
    assert "camera_position" not in {getattr(each, "name", None) for each in model.settings}
