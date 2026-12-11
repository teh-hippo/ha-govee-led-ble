"""A lamp that counts its installed lights: its segments follow the count it reports, and writes address them all."""

from dataclasses import replace
from unittest.mock import patch

import pytest
from homeassistant.components.light import ColorMode
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from custom_components.ha_govee_led_ble.const import (
    CONF_CONNECTION_MODE,
    CONNECTION_MODE_HOLD,
    DOMAIN,
    address_id,
)
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import (
    SEGMENT_READS,
    STATE_READS,
    VERSION_READS,
    ConnectRead,
    Control,
    Read,
    SegmentLayout,
    resolve,
)
from tests.conftest import call, govee_entry, setup_loaded
from tests.e2e.test_parts import MAIN, NAME
from tests.fake_lamp import ADDRESS, Speaks
from tests.lamps import PARTS

LIGHTS = 72  # 18 segments, past what two mask bytes address
COUNTED = replace(
    PARTS,
    parts=(),
    lights=LIGHTS,
    segment_layout=SegmentLayout(lights_per_segment=4, max_segments=56),
    controls=frozenset({Control.LIGHT_COUNT}),
    status=replace(
        PARTS.status, connect=(*VERSION_READS, ConnectRead(Read.PHYSICAL_IC_COUNT), *STATE_READS, *SEGMENT_READS)
    ),
)
ADDR = address_id(ADDRESS)


@pytest.fixture(autouse=True)
def _registered():
    with patch.dict(MODELS, {COUNTED.sku: COUNTED}):
        yield


@pytest.mark.parametrize(
    "lamp", [Speaks(COUNTED, NAME, b"1.00.00", b"1.00.00", "segments", 3, lights=LIGHTS)], indirect=True
)
async def test_segments_follow_the_installed_count(hass, setup_entry, lamp) -> None:
    lamp.power = True
    await setup_loaded(setup_entry, COUNTED)

    await call(hass, MAIN, rgb_color=(255, 0, 0))
    assert len(lamp.segments) == LIGHTS // 4
    assert {rgb for _level, rgb in lamp.segments} == {(255, 0, 0)}


@pytest.mark.parametrize(
    "lamp", [Speaks(COUNTED, NAME, b"1.00.00", b"1.00.00", "segments", 3, lights=LIGHTS)], indirect=True
)
async def test_light_count_number_updates_segments_live_without_dropping_hold(hass, setup_entry, lamp) -> None:
    lamp.power = True
    entry = await setup_entry(
        govee_entry(
            COUNTED.sku,
            title=f"Govee {COUNTED.sku}",
            data={"model": COUNTED.sku},
            options={CONF_CONNECTION_MODE: CONNECTION_MODE_HOLD},
        )
    )

    registry = er.async_get(hass)
    number_id = registry.async_get_entity_id("number", DOMAIN, f"{ADDR}_light_count")
    assert number_id is not None
    row = registry.async_get(number_id)
    assert row is not None and row.disabled_by is er.RegistryEntryDisabler.INTEGRATION

    registry.async_update_entity(number_id, disabled_by=None)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get(number_id)
    assert state is not None
    assert float(state.state) == LIGHTS
    assert state.attributes["min"] == 1
    assert state.attributes["max"] == LIGHTS
    assert state.attributes["step"] == 1
    assert state.attributes["mode"] == "box"

    client = lamp.clients[-1]
    assert client.connected
    before = len(lamp.written)

    await hass.services.async_call("number", "set_value", {"entity_id": number_id, "value": 12}, blocking=True)
    await hass.async_block_till_done()

    calibration = [frame for frame in lamp.written[before:] if frame[:2] == b"\x33\x46"]
    assert [frame[2] for frame in calibration] == [0, 1, 4]
    assert int.from_bytes(calibration[1][4:6], "big") == 12
    assert any(frame[:2] == b"\xaa\x40" for frame in lamp.written[before:])
    assert lamp.lights == 12
    assert len(lamp.segments) == 3
    assert lamp.clients[-1] is client and client.connected
    assert float(hass.states.get(number_id).state) == 12
    coordinator = entry.runtime_data
    assert coordinator.resolved.lights == 12
    assert coordinator.resolved.light_capacity == LIGHTS
    assert coordinator.resolved.commands.segments == 3
    snapshot = coordinator.device.snapshot(static=True)
    assert snapshot is not None and snapshot.appearance is not None
    assert max(key[1] for key in snapshot.appearance if isinstance(key, tuple) and key[0] == "colour") == 3

    await hass.services.async_call("number", "set_value", {"entity_id": number_id, "value": LIGHTS}, blocking=True)
    await hass.async_block_till_done()

    assert lamp.lights == LIGHTS
    assert len(lamp.segments) == LIGHTS // 4
    assert lamp.clients[-1] is client and client.connected
    assert float(hass.states.get(number_id).state) == LIGHTS
    assert coordinator.resolved.commands.segments == LIGHTS // 4
    light_state = hass.states.get(MAIN)
    assert light_state is not None and light_state.attributes["color_mode"] != ColorMode.UNKNOWN


@pytest.mark.parametrize("fault", ["refused", "unanswered"])
@pytest.mark.parametrize(
    "lamp", [Speaks(COUNTED, NAME, b"1.00.00", b"1.00.00", "segments", 3, lights=LIGHTS)], indirect=True
)
async def test_light_count_mid_sequence_failure_cancels_without_confirm(hass, setup_entry, lamp, fault) -> None:
    lamp.power = True
    entry = await setup_entry(govee_entry(COUNTED.sku, title=f"Govee {COUNTED.sku}", data={"model": COUNTED.sku}))

    registry = er.async_get(hass)
    number_id = registry.async_get_entity_id("number", DOMAIN, f"{ADDR}_light_count")
    assert number_id is not None
    registry.async_update_entity(number_id, disabled_by=None)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    lamp.light_count_reply[1] = fault
    before = len(lamp.written)
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call("number", "set_value", {"entity_id": number_id, "value": 12}, blocking=True)

    calibration = [frame for frame in lamp.written[before:] if frame[:2] == b"\x33\x46"]
    assert [frame[2] for frame in calibration] == [0, 1, 3]
    assert lamp.lights == LIGHTS
    assert float(hass.states.get(number_id).state) == LIGHTS


@pytest.mark.parametrize(
    "lamp", [Speaks(COUNTED, NAME, b"1.00.00", b"1.00.00", "segments", 3, lights=LIGHTS)], indirect=True
)
async def test_light_count_start_refusal_skips_cancel_and_dropped_confirm_ack_recovers_via_readback(
    hass, setup_entry, lamp
) -> None:
    lamp.power = True
    entry = await setup_entry(govee_entry(COUNTED.sku, title=f"Govee {COUNTED.sku}", data={"model": COUNTED.sku}))
    registry = er.async_get(hass)
    number_id = registry.async_get_entity_id("number", DOMAIN, f"{ADDR}_light_count")
    assert number_id is not None
    registry.async_update_entity(number_id, disabled_by=None)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    lamp.light_count_reply[0] = "refused"
    before = len(lamp.written)
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call("number", "set_value", {"entity_id": number_id, "value": 12}, blocking=True)
    calibration = [frame for frame in lamp.written[before:] if frame[:2] == b"\x33\x46"]
    assert [frame[2] for frame in calibration] == [0]

    lamp.light_count_reply = {4: "applied_unanswered"}
    before = len(lamp.written)
    await hass.services.async_call("number", "set_value", {"entity_id": number_id, "value": 12}, blocking=True)
    await hass.async_block_till_done()
    calibration = [frame for frame in lamp.written[before:] if frame[:2] == b"\x33\x46"]
    assert [frame[2] for frame in calibration] == [0, 1, 4]
    assert float(hass.states.get(number_id).state) == 12
    assert entry.runtime_data.resolved.commands.segments == 3


def test_installed_rounding_and_minimum_one_segment() -> None:
    floor_model = replace(COUNTED, segment_layout=SegmentLayout(lights_per_segment=4, max_segments=56, round_up=False))
    assert resolve(COUNTED, "1.00.00", "1.00.00", lights=1).commands.segments == 1
    assert resolve(COUNTED, "1.00.00", "1.00.00", lights=5).commands.segments == 2
    assert resolve(floor_model, "1.00.00", "1.00.00", lights=1).commands.segments == 1
    assert resolve(floor_model, "1.00.00", "1.00.00", lights=7).commands.segments == 1
    assert resolve(floor_model, "1.00.00", "1.00.00", lights=8).commands.segments == 2
