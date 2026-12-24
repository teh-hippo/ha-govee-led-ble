"""A lamp that counts its installed lights: its segments follow the count it reports, and writes address them all."""

import asyncio
from collections.abc import Iterator
from dataclasses import replace
from functools import partial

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
from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.models.identity import product_identity
from custom_components.ha_govee_led_ble.models.product import (
    Declaration,
    Operations,
    Product,
    Reports,
    Specification,
    Unit,
)
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import Read, SectionLayout
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.exchange import UnansweredError
from custom_components.ha_govee_led_ble.runtime.intents import (
    Brightness,
    Intent,
    PutBack,
    SegmentColour,
    SetLightCount,
    frames,
)
from custom_components.ha_govee_led_ble.runtime.state import DeviceState
from tests.conftest import call, govee_entry, setup_loaded
from tests.e2e.test_parts import MAIN, NAME
from tests.fake_lamp import ADDRESS, Domain, Lamp, Speaks, lamp_for
from tests.lamps import PARTS, SYNTHETIC_MODELS

LIGHTS = 72  # 18 segments, past what two mask bytes address


@pytest.mark.parametrize("sku", ["H605C", "H6097", "H6099", "H8604", "H66A0"])
def test_installed_count_sizes_paint_not_sections(sku: str) -> None:
    model = MODELS[sku].resolve(lights=17)
    assert model.paint_count == 17
    assert model.segments == 14


def _counted(
    unit: Unit, spec: Specification, via: Operations, read: Reports, *, round_up: bool = True
) -> Iterator[Declaration]:
    installation = via.light_count(1, LIGHTS, nominal=LIGHTS)
    yield spec.settings(installation)
    yield spec.layout(lights=installation.lights)
    white = via.kelvin(2700, 6500)
    yield spec.light(power=via.power, brightness=via.percent, rgb=via.rgb, white=white)
    yield spec.sections(
        installation.lights.groups(4, limit=56, round_up=round_up),
        rgb=via.rgb,
        white=white,
        brightness=via.relative_level,
    )
    yield spec.reports(read.mode, read.sections(3))


def _fixed(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.layout(lights=50)
    yield spec.light(power=via.power, rgb=via.rgb)
    yield spec.sections(14, rgb=via.rgb)
    yield spec.reports(read.mode, read.sections(3))


COUNTED = Product(PARTS.sku, product_identity(protocols=(), query="physical_ic_count"), _counted)
COUNTED_LAMP = Speaks(
    COUNTED.resolve(firmware="1.00.00", hardware="1.00.00"), NAME, b"1.00.00", b"1.00.00", "segments", 3, lights=LIGHTS
)
ADDR = address_id(ADDRESS)
COUNTING = sorted(sku for sku, model in MODELS.items() if Read.PHYSICAL_IC_COUNT in model.required_reads)


def test_expansion_does_not_restore_removed_sections_without_new_pages() -> None:
    model = COUNTED.resolve(lights=8)
    state = DeviceState(lambda: model, retained_palette=True)
    red = (255, 0, 0)
    state.observe(
        {("colour", 1): red, ("level", 1): 50, ("colour", 2): red, ("level", 2): 80, ("gradient", 2): (red, red, red)}
    )
    assert state.baseline is not None
    model = COUNTED.resolve(lights=4)
    state.observe({"physical_ic_count": 4})
    model = COUNTED.resolve(lights=8)
    state.observe({"physical_ic_count": 8})
    assert state.value(("colour", 1)) == red
    assert all(state.value((kind, 2)) is None for kind in ("colour", "level", "gradient"))
    assert state.baseline is None


@pytest.mark.parametrize("reads_count", [True, False])
def test_fixed_sections_report_nominal_lights_only_for_count_read(monkeypatch, reads_count: bool) -> None:
    model = replace(
        PARTS,
        describe=_fixed,
        identity=COUNTED.identity if reads_count else PARTS.identity,
    )
    monkeypatch.setitem(SYNTHETIC_MODELS, model.sku, model)
    lamp = Lamp(lamp_for(model.sku))
    assert lamp.lights == (50 if reads_count else None)
    assert len(lamp.segments) == 14


@pytest.mark.parametrize("lamp", [COUNTED_LAMP], indirect=True)
async def test_segments_follow_the_installed_count(hass, setup_entry, lamp) -> None:
    lamp.power = True
    await setup_loaded(setup_entry, COUNTED)

    await call(hass, MAIN, rgb_color=(255, 0, 0))
    assert len(lamp.segments) == LIGHTS // 4
    assert {rgb for _level, rgb in lamp.segments} == {(255, 0, 0)}


@pytest.mark.parametrize("lamp", ["H7046"], indirect=True)
async def test_missing_bulk_count_cannot_authorise_old_segments(hass, lamp) -> None:
    device = Device(hass, ADDRESS, MODELS["H7046"])
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    try:
        await device.refresh()
        await device.link.release()
        lamp.bulk_omissions[Domain.physical_ic_count] = 20
        lamp.written.clear()
        with pytest.raises(UnansweredError, match="installed light count"):
            await device.submit(SegmentColour((((20,), (1, 2, 3)),)))
        assert not any(packet[0] == 0x33 for packet in lamp.written)
        assert await device.submit(Brightness(70))
    finally:
        await device.release()


@pytest.mark.parametrize("lamp", ["H7046"], indirect=True)
@pytest.mark.parametrize("restore", [False, True])
async def test_count_change_stops_remaining_appearance_writes(hass, lamp, monkeypatch, restore) -> None:
    lamp.power, lamp.mode = True, bytes((0x15, 1, 0, 0))
    lamp.segments = [(100, (255, 0, 0))] * 20
    lamp.lower_colours = {2: ((0, 255, 0), (0, 0, 255))}
    device = Device(hass, ADDRESS, MODELS["H7046"])
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    try:
        await device.refresh()
        model = device.identity.current
        if restore:
            snapshot = device.static_snapshot()
            assert snapshot is not None
            intent: Intent = PutBack(snapshot)
            trigger = b"\x33"
        else:
            child = {"kind": "palette", "family": 114, "variant": 0, "speed": 0, "palette": [[1, 2, 3], [4, 5, 6]]}
            content = {"kind": "grouped", "groups": [{"bulbs": [2], "child": child}]}
            intent = compile_content(model, content, diy_code=23).intent
            trigger = frames(model, intent)[-2]
        handle = lamp.handle

        def shrink(client, data: bytes) -> None:
            handle(client, data)
            if data.startswith(trigger):
                device.identity.update({Read.PHYSICAL_IC_COUNT.value: "55"})

        monkeypatch.setattr(lamp, "handle", shrink)
        lamp.written.clear()
        with pytest.raises(UnansweredError, match="geometry changed"):
            await device.submit(intent)
        assert sum(packet[0] == 0x33 for packet in lamp.written) == int(restore)
    finally:
        await device.release()


async def _paint_during_expansion(hass, lamp, number_id: str) -> None:
    lamp.write_started, lamp.write_gate = asyncio.Event(), asyncio.Event()
    queued = asyncio.Event()

    async def paint_expanded_segment() -> None:
        queued.set()
        await call(hass, MAIN, "set_segment_color", domain=DOMAIN, segments=[10], color=[1, 2, 3])

    try:
        async with asyncio.TaskGroup() as tasks:
            tasks.create_task(
                hass.services.async_call(
                    "number", "set_value", {"entity_id": number_id, "value": LIGHTS}, blocking=True
                )
            )
            try:
                await asyncio.wait_for(lamp.write_started.wait(), 1)
                tasks.create_task(paint_expanded_segment())
                await asyncio.wait_for(queued.wait(), 1)
            finally:
                lamp.write_gate.set()
    finally:
        lamp.write_started = lamp.write_gate = None


@pytest.mark.parametrize("lamp", [COUNTED_LAMP], indirect=True)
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
    snapshot = coordinator.device.static_snapshot()
    assert snapshot is not None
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
@pytest.mark.parametrize("lamp", [COUNTED_LAMP], indirect=True)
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


@pytest.mark.parametrize("lamp", [COUNTED_LAMP], indirect=True)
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
    floor_model = replace(COUNTED, describe=partial(_counted, round_up=False))
    assert COUNTED.resolve(lights=1).segments == 1
    assert COUNTED.resolve(lights=5).segments == 2
    assert floor_model.resolve(lights=1).segments == 1
    assert floor_model.resolve(lights=7).segments == 1
    assert floor_model.resolve(lights=8).segments == 2


@pytest.mark.parametrize("lamp", COUNTING, indirect=True)
@pytest.mark.parametrize("reported", [-1, 0, 0x7FFF])
async def test_an_odd_installed_count_does_not_block_setup(hass, setup_entry, lamp, quick_reads, reported) -> None:
    speaks = lamp.speaks
    limit = 0x7FFF if speaks.model.sku == "H8604" else speaks.model.light_capacity
    expected = limit if reported > 0 else speaks.lights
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
@pytest.mark.parametrize("lamp", [COUNTED_LAMP], indirect=True)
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
@pytest.mark.parametrize("lamp", [COUNTED_LAMP], indirect=True)
async def test_an_odd_count_replaces_a_confirmed_calibration(hass, setup_entry, lamp, reported) -> None:
    lamp.power = True
    entry, number_id = await _counted_number(hass, setup_entry)
    await call(hass, MAIN)
    await hass.services.async_call("number", "set_value", {"entity_id": number_id, "value": 12}, blocking=True)
    assert float(hass.states.get(number_id).state) == 12

    lamp.versions[Domain.physical_ic_count] = reported.to_bytes(2)
    await _reconnected_count_is_settled(hass, entry, number_id)
    assert float(hass.states.get(number_id).state) != 12
