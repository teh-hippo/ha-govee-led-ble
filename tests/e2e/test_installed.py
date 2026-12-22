"""A lamp that counts its installed lights: its segments follow the count it reports, and writes address them all."""

import asyncio
from dataclasses import replace
from unittest.mock import patch

import pytest
from homeassistant.components.light import ColorMode
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from custom_components.ha_govee_led_ble.const import (
    CONF_CONNECTION_MODE,
    CONNECTION_MODE_HOLD,
    DOMAIN,
    address_id,
)
from custom_components.ha_govee_led_ble.models import status
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import (
    SEGMENT_READS,
    VERSION_READS,
    ConnectRead,
    Control,
    Geometry,
    Read,
    SectionLayout,
    resolve,
)
from custom_components.ha_govee_led_ble.runtime.intents import SetLightCount
from tests.conftest import call, govee_entry, setup_loaded
from tests.e2e.test_parts import MAIN, NAME
from tests.fake_lamp import ADDRESS, Domain, Lamp, Speaks, lamp_for
from tests.lamps import PARTS, SYNTHETIC_MODELS

LIGHTS = 72  # 18 segments, past what two mask bytes address
COUNTED = replace(
    PARTS,
    parts=(),
    geometry=Geometry(SectionLayout(per_section=4, max_sections=56), lights=LIGHTS),
    controls=frozenset({Control.LIGHT_COUNT}),
    status=replace(
        PARTS.status,
        connect=(*VERSION_READS, ConnectRead(Read.PHYSICAL_IC_COUNT), *status.connection_reads, *SEGMENT_READS),
    ),
)
ADDR = address_id(ADDRESS)
COUNTING = sorted(
    sku for sku, model in MODELS.items() if Read.PHYSICAL_IC_COUNT in (*model.reads, *model.status.bulk_connect)
)


@pytest.fixture(autouse=True)
def _registered():
    with patch.dict(MODELS, {COUNTED.sku: COUNTED}):
        yield


@pytest.mark.parametrize("reads_count", [True, False])
def test_fixed_sections_report_nominal_lights_only_for_count_read(monkeypatch, reads_count: bool) -> None:
    model = replace(
        PARTS,
        geometry=Geometry(14, lights=50),
        status=COUNTED.status if reads_count else PARTS.status,
    )
    monkeypatch.setitem(SYNTHETIC_MODELS, model.sku, model)
    lamp = Lamp(lamp_for(model.sku))
    assert lamp.lights == (50 if reads_count else None)
    assert len(lamp.segments) == 14


@pytest.mark.parametrize(
    "lamp", [Speaks(COUNTED, NAME, b"1.00.00", b"1.00.00", "segments", 3, lights=LIGHTS)], indirect=True
)
async def test_segments_follow_the_installed_count(hass, setup_entry, lamp) -> None:
    lamp.power = True
    await setup_loaded(setup_entry, COUNTED)

    await call(hass, MAIN, rgb_color=(255, 0, 0))
    assert len(lamp.segments) == LIGHTS // 4
    assert {rgb for _level, rgb in lamp.segments} == {(255, 0, 0)}


async def _paint_during_expansion(hass, lamp, number_id: str) -> None:
    lamp.write_started, lamp.write_gate = asyncio.Event(), asyncio.Event()
    expansion = asyncio.create_task(
        hass.services.async_call("number", "set_value", {"entity_id": number_id, "value": LIGHTS}, blocking=True)
    )
    await asyncio.wait_for(lamp.write_started.wait(), 1)
    queued = asyncio.Event()

    async def paint_expanded_segment() -> None:
        queued.set()
        await call(hass, MAIN, "set_segment_color", domain=DOMAIN, segments=[10], color=[1, 2, 3])

    paint = asyncio.create_task(paint_expanded_segment())
    await asyncio.wait_for(queued.wait(), 1)
    lamp.write_gate.set()
    await asyncio.gather(expansion, paint)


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

    entry.runtime_data.device.state.observe({"physical_ic_count": None})
    entry.runtime_data.device.on_change()
    assert float(hass.states.get(number_id).state) == LIGHTS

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
    assert coordinator.resolved.segments == 3
    snapshot = coordinator.device.snapshot(static=True)
    assert snapshot is not None and snapshot.appearance is not None
    assert max(key[1] for key in snapshot.appearance if isinstance(key, tuple) and key[0] == "colour") == 3

    await _paint_during_expansion(hass, lamp, number_id)
    await hass.async_block_till_done()

    assert lamp.lights == LIGHTS
    assert len(lamp.segments) == LIGHTS // 4
    assert lamp.segments[9][1] == (1, 2, 3)
    assert lamp.clients[-1] is client and client.connected
    assert float(hass.states.get(number_id).state) == LIGHTS
    assert coordinator.resolved.segments == LIGHTS // 4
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
    assert entry.runtime_data.resolved.segments == 3


def test_installed_rounding_and_minimum_one_segment() -> None:
    floor_model = replace(
        COUNTED,
        geometry=Geometry(SectionLayout(per_section=4, max_sections=56, round_up=False), lights=LIGHTS),
    )
    assert resolve(COUNTED, "1.00.00", "1.00.00", lights=1).segments == 1
    assert resolve(COUNTED, "1.00.00", "1.00.00", lights=5).segments == 2
    assert resolve(floor_model, "1.00.00", "1.00.00", lights=1).segments == 1
    assert resolve(floor_model, "1.00.00", "1.00.00", lights=7).segments == 1
    assert resolve(floor_model, "1.00.00", "1.00.00", lights=8).segments == 2


@pytest.mark.parametrize("lamp", COUNTING, indirect=True)
@pytest.mark.parametrize("reported", [-1, 0, 0x7FFF])
async def test_an_odd_installed_count_does_not_block_setup(hass, setup_entry, lamp, quick_reads, reported) -> None:
    speaks = lamp.speaks
    expected = speaks.model.light_capacity if reported > 0 else speaks.lights
    sections = speaks.model.geometry.sections
    lamp.white_balance_position = b"\x01"  # the HDMI-free video lamps report a position before setup completes
    lamp.versions[Domain.physical_ic_count] = reported.to_bytes(2, signed=True)
    lamp.segments = lamp.segments[:1] * (
        sections.count(expected) if isinstance(sections, SectionLayout) else speaks.model.segments
    )

    entry = await setup_entry(speaks.model.sku)

    assert entry.state is ConfigEntryState.LOADED, entry.reason
    identity = entry.runtime_data.device.identity
    assert identity.physical_ic_count == expected
    assert reported > 0 or identity.factory_geometry().lights == expected


async def _counted_number(hass, setup_entry) -> tuple[ConfigEntry, str]:
    entry = await setup_entry(govee_entry(COUNTED.sku, title=f"Govee {COUNTED.sku}", data={"model": COUNTED.sku}))
    registry = er.async_get(hass)
    number_id = registry.async_get_entity_id("number", DOMAIN, f"{ADDR}_light_count")
    assert number_id is not None
    registry.async_update_entity(number_id, disabled_by=None)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    return entry, number_id


async def _reconnected_count_is_settled(hass, entry, number_id: str) -> None:
    """The number shows the count in use, and nothing is left unconfirmed."""
    await entry.runtime_data.device.link.release()
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert float(hass.states.get(number_id).state) == entry.runtime_data.device.identity.physical_ic_count
    light = hass.states.get(MAIN)
    assert not light.attributes.get("assumed_state") and "unconfirmed_state_fields" not in light.attributes


@pytest.mark.parametrize(("reported", "requested"), [(0, "normal"), (0x7FFF, "maximum")])
@pytest.mark.parametrize(
    "lamp", [Speaks(COUNTED, NAME, b"1.00.00", b"1.00.00", "segments", 3, lights=LIGHTS)], indirect=True
)
async def test_an_adjusted_count_never_confirms_a_calibration(hass, setup_entry, lamp, reported, requested) -> None:
    lamp.power = True
    entry, number_id = await _counted_number(hass, setup_entry)
    device = entry.runtime_data.device
    count = {"normal": LIGHTS, "maximum": device.identity.current.light_capacity}[requested]
    lamp.versions[Domain.physical_ic_count] = reported.to_bytes(2)
    lamp.light_count_reply = {4: "unanswered"}  # the lamp applies nothing, so only the readback could confirm it

    assert not await device.submit(SetLightCount(count))
    await _reconnected_count_is_settled(hass, entry, number_id)


@pytest.mark.parametrize("reported", [0, 0x7FFF])
@pytest.mark.parametrize(
    "lamp", [Speaks(COUNTED, NAME, b"1.00.00", b"1.00.00", "segments", 3, lights=LIGHTS)], indirect=True
)
async def test_an_odd_count_replaces_a_confirmed_calibration(hass, setup_entry, lamp, reported) -> None:
    lamp.power = True
    entry, number_id = await _counted_number(hass, setup_entry)
    await call(hass, MAIN)
    await hass.services.async_call("number", "set_value", {"entity_id": number_id, "value": 12}, blocking=True)
    assert float(hass.states.get(number_id).state) == 12

    lamp.versions[Domain.physical_ic_count] = reported.to_bytes(2)
    await _reconnected_count_is_settled(hass, entry, number_id)
    assert float(hass.states.get(number_id).state) != 12
