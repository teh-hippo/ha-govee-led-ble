"""An HSCENEFORMAT on its first scene format still reads its section pages through HA and accepts colour changes."""

import pytest
from homeassistant.const import STATE_ON

from tests.fake_lamp import Domain, Speaks
from tests.identified import resolve_for
from tests.lamps.scene_format import HSCENEFORMAT

ENTITY = "light.govee_hsceneformat"
HARDWARE_1_00_02 = Speaks(
    resolve_for(HSCENEFORMAT, firmware="1.06.00", hardware="1.00.02"),
    "ihoment_HSCENEFORMAT_EEFF",
    b"1.06.00",
    b"1.00.02",
    "segments",
    3,
)


@pytest.mark.parametrize("lamp", [HARDWARE_1_00_02], indirect=True)
async def test_hardware_1_00_02_reads_its_sections_and_takes_colour(hass, setup_entry, lamp) -> None:
    entry = await setup_entry(HSCENEFORMAT.sku, title="Govee HSCENEFORMAT")
    assert entry.state.value == "loaded", entry.reason
    await hass.services.async_call("light", "turn_on", {"entity_id": ENTITY, "rgb_color": [255, 0, 0]}, blocking=True)
    await hass.async_block_till_done()
    state = hass.states.get(ENTITY)
    assert state.state == STATE_ON and tuple(state.attributes["rgb_color"]) == (255, 0, 0)
    assert all(rgb == (255, 0, 0) for _level, rgb in lamp.segments)
    assert [data for data in lamp.written if data[0] == 0xAA and data[1] == Domain.segments]  # as the reference does
    assert state.attributes["segment_state_source"] == "observed"
