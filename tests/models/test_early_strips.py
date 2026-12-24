"""Controller selection across the early RGBIC firmware boundary."""

import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.status import Read
from custom_components.ha_govee_led_ble.models.vocab import Register
from custom_components.ha_govee_led_ble.runtime import status
from custom_components.ha_govee_led_ble.runtime.intents import Brightness, MusicIntent, Query, SetRegister, frames
from tests.frames import frame


@pytest.mark.parametrize("sku", ["H6125", "H6127"])
@pytest.mark.parametrize(
    ("firmware", "pair", "hardware", "minimum", "raw"),
    [
        ("1.03.00", (10, 2), "2.01.00", 6, 128),
        ("1.03.00", (10, 3), "1.00.04", 6, 128),
        ("1.03.00", (10, 3), "2.01.00", 1, 50),
        ("1.03.01", (10, 1), "1.00.04", 6, 128),
        ("1.03.01", (10, 3), "1.00.04", 6, 128),
        ("1.03.01", (1, 1), "2.01.00", 1, 50),
        ("1.07.00", (1, 1), "1.00.04", 6, 128),
    ],
)
def test_brightness_scale(sku, firmware, pair, hardware, minimum, raw) -> None:
    model = MODELS[sku].resolve(firmware=firmware, hardware=hardware, protocol=f"{pair[0]}/{pair[1]}")
    assert frames(model, Query(Read.BRIGHTNESS)) == [frame(0xAA, 4)]
    assert frames(model, Brightness(1)) == [frame(0x33, 4, minimum)]
    assert frames(model, Brightness(50)) == [frame(0x33, 4, raw)]
    assert status.decode(model, frame(0xAA, 4, raw)) == status.Reply((Read.BRIGHTNESS, 0), {"brightness": 50})
    assert status.decode(model, frame(0xEE, 0x20, raw)) == status.Reply((status.REPORT, 0x20), {"brightness": 50})


@pytest.mark.parametrize("selector", [0x02, 0x0B, 0x0D, 0x15])
@pytest.mark.parametrize("kelvin", [-1, 0, 4000])
def test_early_10_3_whole_colour_uses_signed_kelvin(selector, kelvin) -> None:
    model = MODELS["H6127"].resolve(firmware="1.03.00", hardware="1.00.04", protocol="10/3")
    reply = status.decode(model, frame(0xAA, 5, selector, 0, kelvin.to_bytes(2, signed=True)))
    assert isinstance(reply, status.Reply)
    assert reply.fields["mode"] == ("colour_fallback" if selector == 0x0B else "static", kelvin)
    assert reply.fields.get(("colour", 1)) == (kelvin if kelvin > 0 else None)


def test_early_10_3_blending_keeps_one_section_and_original_music() -> None:
    model = MODELS["H6127"].resolve(firmware="1.03.00", hardware="1.00.04", protocol="10/3")
    assert model.segments == 1
    assert frames(model, Query(Read.COLOUR_MODE)) == [frame(0xAA, 5, 1)]
    assert frames(model, MusicIntent("energetic", sensitivity=50, power_on=False)) == [frame(0x33, 5, 1, 0, 50)]
    reply = status.decode(model, frame(0xAA, 5, 1, 0, 50))
    assert isinstance(reply, status.Reply) and reply.fields["mode"] == ("music", 0)
    assert Read.GRADUAL in model.setting_reads
    assert frames(model, Query(Read.GRADUAL)) == [frame(0xAA, 0xA3)]
    assert frames(model, SetRegister(Register.GRADUAL, 1)) == [frame(0x33, 0xA3, 1)]
    assert status.decode(model, frame(0xAA, 0xA3, 1)) == status.Reply((Read.GRADUAL, 0), {"gradual": 1})

    previous = MODELS["H6127"].resolve(firmware="1.03.00", hardware="2.01.00", protocol="10/2")
    assert Read.GRADUAL not in previous.setting_reads
    assert frames(previous, Brightness(50)) == [frame(0x33, 4, 128)]
    assert frames(previous, MusicIntent("energetic", sensitivity=50, power_on=False)) == [frame(0x33, 5, 1, 0, 50)]
