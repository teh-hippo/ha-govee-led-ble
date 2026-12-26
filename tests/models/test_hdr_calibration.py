"""The lamp chooses its own HDR saturation and colour levels, which are then read back."""

from dataclasses import replace

import pytest
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.models.vocab import Read
from custom_components.ha_govee_led_ble.runtime.intents import RunAction, frames
from tests.conftest import call
from tests.fake_lamp import ADDRESS, frame, lamp_for

START = frame(0x33, 0xA9, 0x0D)
RESULT = frame(0xAA, 0xA9, 0x0D)
HDR = replace(lamp_for("H8604"), wifi=(b"2.02.11", b"2.01.11"))
STANDARD = replace(lamp_for("H8604"), wifi=(b"2.02.10", b"2.01.11"))


def _button(hass) -> str | None:
    unique_id = f"{ADDRESS.replace(':', '').lower()}_calibrate_hdr"
    return er.async_get(hass).async_get_entity_id("button", DOMAIN, unique_id)


@pytest.mark.parametrize("lamp", [HDR], indirect=True)
async def test_calibration_reads_the_values_the_lamp_chose(hass, setup_entry, lamp) -> None:
    lamp.hdmi[0x0D] = bytes([73, 10, 20, 30, 40])
    device = (await setup_entry("H8604")).runtime_data.device
    assert RESULT not in lamp.written
    mark = len(lamp.written)

    await call(hass, _button(hass), "press", domain="button")

    assert lamp.written[mark:] == [START, RESULT]
    assert device.state.reported(Read.VIDEO_SATURATION.value) == 73
    assert device.state.reported(Read.COLOUR_CALIBRATION.value) == (10, 20, 30, 40)


@pytest.mark.parametrize("lamp", [HDR], indirect=True)
@pytest.mark.parametrize("answer", [None, 1], ids=["unanswered", "refused"])
async def test_failed_calibration_is_reported(hass, setup_entry, lamp, monkeypatch, answer) -> None:
    device = (await setup_entry("H8604")).runtime_data.device
    before = device.state.reported(Read.COLOUR_CALIBRATION.value)
    handle = lamp.handle

    def write(client, packet):
        if packet != START:
            handle(client, packet)
        elif answer is not None:
            client.notify(frame(0x33, 0xA9, answer))

    monkeypatch.setattr(lamp, "handle", write)
    with pytest.raises(HomeAssistantError):
        await call(hass, _button(hass), "press", domain="button")
    assert RESULT not in lamp.written
    assert device.state.reported(Read.COLOUR_CALIBRATION.value) == before


@pytest.mark.parametrize("lamp", [STANDARD], indirect=True)
async def test_calibration_needs_hdr_firmware(hass, setup_entry, lamp) -> None:
    model = (await setup_entry("H8604")).runtime_data.resolved
    entity_id = _button(hass)
    assert entity_id is None or hass.states.get(entity_id).state == "unavailable"
    with pytest.raises(ValueError, match="calibrate hdr"):
        frames(model, RunAction("calibrate_hdr"))
