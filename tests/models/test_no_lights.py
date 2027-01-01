"""Lamps that say they have no lights keep working, with nothing to pick."""

import pytest
from homeassistant.exceptions import HomeAssistantError

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.studio.projection import catalogue
from tests.conftest import call
from tests.fake_lamp import Domain
from tests.identified import resolve_for


@pytest.mark.parametrize("reported", [0, -1])
@pytest.mark.parametrize(
    ("lamp", "sections"),
    [
        ("H1A42", 0),
        ("H1A43", 0),
        ("H1AB2", 0),
        ("H61E5", 0),
        ("H61F5", 0),
        ("H6097", 14),
        ("H705A", 0),
        ("H705F", 0),
    ],
    indirect=["lamp"],
)
async def test_a_lamp_without_lights_has_no_sections_or_paint(hass, setup_entry, lamp, sections, reported) -> None:
    lamp.versions[Domain.physical_ic_count] = reported.to_bytes(2, signed=True)
    entry = await setup_entry(lamp.speaks.model.sku)
    model = entry.runtime_data.resolved

    assert (model.lights, model.segments) == (0, sections)
    offered = catalogue(model)
    assert offered["painted"] is None
    assert "painted" not in offered["custom_kinds"]
    assert ("static_rgb" in offered["custom_kinds"]) is bool(sections)
    assert offered["music"]["modes"]
    [light] = [state.entity_id for state in hass.states.async_all("light") if "segment" not in state.entity_id]
    assert (await call(hass, light, "turn_on")).state == "on"
    if not sections:
        assert hass.states.get(light).attributes["color_mode"] == "unknown"
        with pytest.raises(HomeAssistantError, match="invalid or unsupported"):
            await call(hass, light, "turn_on", rgb_color=(255, 0, 0))
        effect = hass.states.get(light).attributes["effect_list"][1]
        assert (await call(hass, light, "turn_on", effect=effect)).attributes["effect"] == effect
        sent = len(lamp.written)
        with pytest.raises(HomeAssistantError, match="cannot be restored safely"):
            await call(hass, light, "turn_on", effect="Off")
        assert not [packet for packet in lamp.written[sent:] if packet[0] == 0x33]
    assert (await call(hass, light, "turn_off")).state == "off"


@pytest.mark.parametrize(("reported", "lights", "sections"), [(0, 20, 10), (-1, 0, 1)])
@pytest.mark.parametrize("lamp", ["H612A"], indirect=True)
async def test_h612a_ignores_zero_and_keeps_one_section(setup_entry, lamp, reported, lights, sections) -> None:
    lamp.versions[Domain.physical_ic_count] = reported.to_bytes(2, signed=True)
    model = (await setup_entry("H612A")).runtime_data.resolved
    assert (model.lights, model.segments) == (lights, sections)


def test_h6127_named_by_its_name_paints_only_the_lights_it_reports() -> None:
    named = {"protocol": None, "firmware": "1.06.00", "hardware": "1.00.03"}
    offered = catalogue(resolve_for(MODELS["H6127"], **named, lights=0))
    assert offered["painted"] is None
    assert "static_rgb" in offered["custom_kinds"]
    assert catalogue(resolve_for(MODELS["H6127"], **named))["painted"]["count"] == 50
