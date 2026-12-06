"""Fragmented replies apply atomically, and part flags are observations rather than setup defaults."""

from dataclasses import replace
from unittest.mock import patch

import pytest
from homeassistant.helpers import entity_registry as er

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import Read, Register
from custom_components.ha_govee_led_ble.protocol.transport import BulkAssembly
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents import Query, SetRegister, frames
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from tests.fake_lamp import ADDRESS, Speaks, bulk_frames, frame
from tests.lamps import BULK

LAMP = pytest.mark.parametrize(
    "lamp", [Speaks(BULK, "ihoment_HBULK_EEFF", b"1.00.00", b"1.00.00", "segments", 3)], indirect=True
)


@pytest.fixture(autouse=True)
def _registered():
    with patch.dict(MODELS, {BULK.sku: BULK}):
        yield


def test_bulk_queries_include_only_the_settings_the_identity_has() -> None:
    assert frames(BULK, Query(Read.COLOUR_MODE))[0].hex() == "ac030241300000000000000000000000000000dc"
    assert frames(BULK, Query(Read.PARTS))[0].hex() == "ac0301300000000000000000000000000000009e"
    assert frames(BULK, Query(Read.POWER_ON_BEHAVIOUR))[0].hex() == "ac030141000000000000000000000000000000ef"
    assert frames(replace(BULK, parts=(), power_on_behaviour=False), Query(Read.BULK_STATUS))[0].hex() == (
        "ac030000000000000000000000000000000000af"
    )


@LAMP
async def test_a_complete_bulk_reply_supplies_the_fields_it_actually_reports(hass, lamp) -> None:
    device = Device(hass, ADDRESS, BULK)
    lamp.power, lamp.report_parts_in_bulk = True, True
    lamp.parts = [False, True]
    await device.refresh()
    assert device.state.value("mode") == ("static", 0)
    assert device.state.value("brightness") == 100
    assert device.state.value(("part", 0)) is False
    assert device.state.value(("part", 1)) is True
    await device.release()


@LAMP
async def test_no_part_state_is_invented_when_setup_does_not_report_it(hass, lamp) -> None:
    device = Device(hass, ADDRESS, BULK)
    await device.refresh()
    assert all(device.state.value(("part", i)) is None for i in range(2))
    lamp.clients[-1].notify(frame(0xEE, 0x30, 1, 1, 1, 0))
    assert device.state.value(("part", 0)) is True
    assert device.state.value(("part", 1)) is False
    await device.release()


@LAMP
async def test_power_on_setting_round_trips_all_three_values(hass, lamp) -> None:
    device = Device(hass, ADDRESS, BULK)
    await device.refresh()
    for value in (1, 2, 0):
        await device.submit(SetRegister(Register.POWER_ON_BEHAVIOUR, value))
        assert device.state.field("power_on_behaviour").observed == value
        assert device.state.field("power_on_behaviour").confirmed
    await device.release()


def test_partial_duplicate_and_reordered_bulk_replies_never_publish_fields() -> None:

    replies = bulk_frames(bytes([4, 1, 50, 0x99, 15, *range(15)]))
    pending = BulkAssembly()
    assert decode(BULK, replies[0], pending) is None
    reply = decode(BULK, replies[1], pending)
    assert isinstance(reply, Reply) and reply.fields == {"brightness": 50}
    assert decode(BULK, replies[1], BulkAssembly()) is None
    duplicate = bulk_frames(bytes([4, 1, 10, 4, 1, 50]))
    assert decode(BULK, duplicate[0], BulkAssembly()) is None
    assert decode(BULK, replies[0], pending) is None
    corrupt = replies[1][:-1] + bytes([replies[1][-1] ^ 1])
    assert decode(BULK, corrupt, pending) is None
    assert decode(BULK, replies[1], pending) is None


@LAMP
async def test_power_on_select_keeps_its_registry_identity_and_three_options(hass, setup_entry, lamp) -> None:

    entry = await setup_entry(title="Govee HBULK", data={"model": BULK.sku})
    assert entry.state.value == "loaded", entry.reason
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id("select", DOMAIN, "aabbccddeeff_power_on_behaviour")
    assert entity_id is not None
    row = registry.async_get(entity_id)
    assert row is not None and row.hidden_by is er.RegistryEntryHider.INTEGRATION and row.disabled_by is None
    state = hass.states.get(entity_id)
    assert state.state == "previous"
    assert state.attributes["options"] == ["previous", "on", "off"]
    await hass.services.async_call("select", "select_option", {"entity_id": entity_id, "option": "off"}, blocking=True)
    assert lamp.bulk_settings[0x41] == bytes([2, 2])
    assert hass.states.get(entity_id).state == "off"


def test_bulk_segment_pages_can_repeat_the_domain_and_have_a_short_last_page() -> None:
    model = replace(BULK, commands=replace(BULK.commands, segments=4))
    data = bytes([0xA5, 13, 1, 10, 255, 0, 0, 20, 0, 255, 0, 30, 0, 0, 255, 0xA5, 5, 2, 40, 255, 255, 255])
    pending = BulkAssembly()
    results = [decode(model, f, pending) for f in bulk_frames(data)]
    reply = results[-1]
    assert all(r is None for r in results[:-1]) and isinstance(reply, Reply)
    assert reply.fields[("colour", 4)] == (255, 255, 255) and reply.fields[("level", 4)] == 40


def test_a_piece_arriving_after_we_stopped_waiting_answers_nothing() -> None:
    first, last = bulk_frames(bytes([4, 1, 50, 0x99, 15, *range(15)]))
    pending = BulkAssembly(asking=False)
    pending.ask(True)
    assert decode(BULK, first, pending) is None
    pending.ask(False)  # the wait ended
    assert decode(BULK, last, pending) is None
    pending.ask(True)  # the next question starts clean
    assert decode(BULK, last, pending) is None


def test_both_controllers_device_records_and_a_music_mode_without_submode_still_give_the_mode() -> None:
    [packet] = bulk_frames(bytes([7, 2, 0x10, 0, 7, 2, 0x11, 0, 5, 1, 0x13]))
    reply = decode(BULK, packet)
    assert isinstance(reply, Reply)
    assert reply.fields == {"mode": ("music", None)}


def test_whole_colour_is_observed_without_inventing_segment_levels() -> None:
    model = replace(BULK, commands=replace(BULK.commands, segments=1))
    [packet] = bulk_frames(bytes([5, 6, 0x0D, 255, 0, 0, 0, 0]))
    reply = decode(model, packet)
    assert isinstance(reply, Reply)
    assert reply.fields == {"mode": ("static", 0), ("colour", 1): (255, 0, 0)}


@LAMP
async def test_partial_bulk_data_does_not_cross_a_planned_reconnection(hass, lamp) -> None:
    device = Device(hass, ADDRESS, BULK)
    await device.refresh()
    replies = bulk_frames(bytes([4, 1, 10, 0x99, 15, *range(15)]))
    lamp.clients[-1].notify(replies[0])
    assert device.state.value("brightness") == 100
    await device.link.release()
    async with device.link.session():
        lamp.clients[-1].notify(replies[1])
    assert device.state.value("brightness") == 100
    await device.release()


@LAMP
async def test_a_bulk_reply_without_mode_does_not_finish_the_required_mode_read(hass, lamp) -> None:
    device = Device(hass, ADDRESS, BULK)
    lamp.bulk_mode_misses = 1
    await device.refresh()
    queries = [f for f in lamp.written if f[:3] == bytes([0xAC, 3, 2])]
    assert len(queries) == 2
    assert device.state.value("mode") == ("static", 0)
    await device.release()
