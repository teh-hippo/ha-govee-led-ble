"""A setting the lamp leaves unanswered never stops it loading; only blending is required."""

from collections import Counter

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import entity_registry as er

from custom_components.ha_govee_led_ble.const import CONF_CONNECTION_MODE, CONNECTION_MODE_HOLD
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.status import Read
from custom_components.ha_govee_led_ble.models.vocab import Control, Register
from custom_components.ha_govee_led_ble.protocol.transport import QUERY_PREFIX
from custom_components.ha_govee_led_ble.runtime.intents import Query, SetRegister, frames
from tests.fake_lamp import Domain, lamp_for
from tests.identified import resolve_for


def _settings_queries(sku: str) -> set[bytes]:
    """The standalone queries for every setting but blending, leaving out query domains a connect read uses."""
    model = lamp_for(sku).model
    needed = {
        frame[1]
        for step in model.connect_reads
        if step.read != Read.SEGMENTS
        for frame in frames(model, Query(step.read))
    }
    return {
        frame
        for step in model.recovery_settings
        if step.read != Read.GRADUAL
        for frame in frames(model, Query(step.read))
        if frame[0] == QUERY_PREFIX and frame[1] not in needed
    }


@pytest.mark.parametrize("lamp", [sku for sku in sorted(MODELS) if _settings_queries(sku)], indirect=True)
async def test_a_silent_setting_does_not_stop_the_light_loading(lamp, setup_entry, quick_reads) -> None:
    sku = lamp.speaks.model.sku
    silent = _settings_queries(sku)
    lamp.drop = {frame[1]: len(lamp.written) + 1_000 for frame in silent}

    entry = await setup_entry(sku)

    assert entry.state is ConfigEntryState.LOADED, entry.reason
    asked = Counter(data for data in lamp.written if data in silent)
    assert all(count == 1 for count in asked.values())  # none is asked again


@pytest.mark.parametrize("lamp", ["H6099"], indirect=True)
@pytest.mark.parametrize(("hold", "times"), [(True, 2), (False, 1)], ids=["hold", "release"])
async def test_only_a_held_link_asks_again_for_a_silent_setting(
    lamp, setup_entry, quick_reads, hold: bool, times: int
) -> None:
    (query,) = frames(lamp.speaks.model, Query(Read.STRIP_DIRECTION))
    lamp.drop = {query[1]: 1}
    options = {CONF_CONNECTION_MODE: CONNECTION_MODE_HOLD} if hold else {}

    await setup_entry("H6099", options=options)

    assert lamp.written.count(query) == times


@pytest.mark.parametrize(
    ("lamp", "title"),
    [("H6099", "Light strip installation direction"), ("H8604", "Strip Calibration")],
    indirect=["lamp"],
)
async def test_installation_direction_shows_the_title_its_lamp_states(hass, lamp, title, setup_entry) -> None:
    entry = await setup_entry(lamp.speaks.model.sku)
    rows = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    assert [row.original_name for row in rows if row.unique_id.endswith("_strip_direction")] == [title]


@pytest.mark.parametrize(
    ("sku", "protocol", "titles"),
    [
        ("H6020", "1/1", {"top": "light_body", "base": "base"}),
        ("H60B0", "1/2", {"top": "ripple_light", "side": "sidelight", "bottom": "lower_light"}),
        ("H60B0", "1/3", {"top": "nebula_light", "side": "sidelight", "bottom": "lower_light"}),
        ("H60B2", "1/1", {"bottom": "bottom", "middle": "middle", "top": "top"}),
    ],
)
def test_light_parts_show_the_titles_their_lamp_states(sku, protocol, titles) -> None:
    assert {part.key: part.title for part in resolve_for(MODELS[sku], protocol=protocol).parts} == titles


@pytest.mark.parametrize("lamp", ["H6097", "H6099", "H66A0", "H8604"], indirect=True)
async def test_backlights_set_and_confirm_every_installation_diagram(lamp, setup_entry) -> None:
    device = (await setup_entry(lamp.speaks.model.sku)).runtime_data.device
    spec = lamp.speaks.model.control_spec(Control.STRIP_DIRECTION)
    assert dict(spec.options) == {"diagram_1": 3, "diagram_2": 4, "diagram_3": 2, "diagram_4": 5}
    for _, value in spec.options:
        assert await device.submit(SetRegister(Register.STRIP_DIRECTION, value))
        assert lamp.camera[Domain.strip_direction] == value


@pytest.mark.parametrize("lamp", ["H605C"], indirect=True)
async def test_the_second_tv_backlight_sets_its_diagrams_in_its_own_register(lamp, setup_entry) -> None:
    device = (await setup_entry("H605C")).runtime_data.device
    model = lamp.speaks.model
    assert dict(model.control_spec(Control.STRIP_DIRECTION).options) == {
        "diagram_1": 0,
        "diagram_2": 1,
        "diagram_3": 2,
        "diagram_4": 3,
    }
    (query,) = frames(model, Query("installation_direction"))
    assert query == bytes.fromhex("aaa702000000000000000000000000000000000f")
    assert await device.submit(SetRegister(Register.STRIP_DIRECTION, 3))
    assert bytes.fromhex("33a7020300000000000000000000000000000095") in lamp.written
    assert device.state.fields[Register.STRIP_DIRECTION].observed == 3
