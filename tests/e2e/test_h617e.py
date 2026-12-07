"""An older H617E through HA: its section pages are never read, yet its controls still work."""

import pytest
from homeassistant.const import STATE_ON

from custom_components.ha_govee_led_ble.models.h617e import MODEL
from tests.fake_lamp import Domain, Speaks

ENTITY = "light.govee_h617e"
OLDER = Speaks(MODEL, "ihoment_H617E_EEFF", b"1.06.00", b"1.00.02", "segments", 3)


@pytest.mark.parametrize("lamp", [OLDER], indirect=True)
async def test_an_older_lamp_reads_its_sections_and_takes_colour(hass, setup_entry, lamp) -> None:
    entry = await setup_entry(title="Govee H617E", data={"model": MODEL.sku})
    assert entry.state.value == "loaded", entry.reason
    await hass.services.async_call("light", "turn_on", {"entity_id": ENTITY, "rgb_color": [255, 0, 0]}, blocking=True)
    await hass.async_block_till_done()
    state = hass.states.get(ENTITY)
    assert state.state == STATE_ON and tuple(state.attributes["rgb_color"]) == (255, 0, 0)
    assert all(rgb == (255, 0, 0) for _level, rgb in lamp.segments)
    assert [data for data in lamp.written if data[0] == 0xAA and data[1] == Domain.segments]  # as the reference does
    assert state.attributes["segment_state_source"] == "observed"
