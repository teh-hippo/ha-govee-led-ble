"""Energetic starts in plain red on the floor lamps' extended music page and automatic before it."""

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.templates import music_template
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.runtime.intents import MusicIntent, complete, frames
from custom_components.ha_govee_led_ble.studio.projection import catalogue
from tests.frames import frame
from tests.identified import resolve_for

AUTOMATIC = frame(bytes.fromhex("33050f006300"))
RED = frame(bytes.fromhex("33050f006301ff0000"))
RED_RGB = (255, 0, 0)


@pytest.mark.parametrize(
    ("sku", "protocol", "firmware", "start"),
    [
        ("H6072", "1/1", "1.02.99", None),
        ("H6072", "1/1", "1.03.00", RED_RGB),
        ("H6072", "2/1", "2.02.00", RED_RGB),
        ("H6076", "1/1", "1.01.99", None),
        ("H6076", "1/1", "1.02.00", RED_RGB),
        ("H6076", "2/1", "1.02.00", RED_RGB),
    ],
)
def test_energetic_start_colour(sku, protocol, firmware, start) -> None:
    model = resolve_for(MODELS[sku], protocol=protocol, firmware=firmware, hardware="1.00.01")
    assert frames(model, MusicIntent("energetic"))[-1] == (RED if start else AUTOMATIC)
    assert frames(model, MusicIntent("energetic", auto_colour=True))[-1] == AUTOMATIC
    assert frames(model, MusicIntent("bounce"))[-1] == frame(bytes.fromhex("33050f086300"))

    template = music_template(model, "energetic")
    assert template["colour"] == (list(start) if start else None)
    assert frames(model, compile_content(model, template).intent)[-1] == (RED if start else AUTOMATIC)
    assert catalogue(model)["music"]["settings"]["energetic"].get("colour_default") == (list(start) if start else None)


def test_a_saved_automatic_colour_replaces_the_red_start() -> None:
    model = resolve_for(MODELS["H6076"], protocol="2/1", firmware="1.02.00", hardware="1.00.01")
    saved = compile_content(model, {**music_template(model, "energetic"), "colour": None}).intent
    asked = complete(MusicIntent("energetic"), lambda _key: None, lambda _intent: saved)
    assert frames(model, asked)[-1] == AUTOMATIC
    green = complete(MusicIntent("energetic", colour=(0, 255, 0)), lambda _key: None, lambda _intent: saved)
    assert frames(model, green)[-1] == frame(bytes.fromhex("33050f00630100ff00"))
