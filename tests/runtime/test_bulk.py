"""Fragmented replies apply atomically, and part flags are observations rather than setup defaults."""

from collections.abc import Iterator
from dataclasses import replace
from functools import partial

import pytest
from homeassistant.const import STATE_UNKNOWN
from homeassistant.helpers import entity_registry as er

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.models.product import (
    Declaration,
    Operations,
    Product,
    Reports,
    Specification,
    Unit,
    as_picked,
)
from custom_components.ha_govee_led_ble.models.put_back import BRIGHTNESS_NUMBER
from custom_components.ha_govee_led_ble.models.status import Read, exactly_one, not_zero
from custom_components.ha_govee_led_ble.models.vocab import Register
from custom_components.ha_govee_led_ble.protocol.transport import BulkAssembly
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents import Brightness, Query, SetRegister, frames
from custom_components.ha_govee_led_ble.runtime.status import UNKNOWN_MODE, Reply, decode
from tests.fake_lamp import ADDRESS, Domain, Speaks, bulk_frames, frame, heard
from tests.identified import resolve_for
from tests.lamps import BULK
from tests.lamps.colour import SECTIONED, WHOLE
from tests.lamps.settings import GRADUAL


def _gradual(
    unit: Unit, spec: Specification, via: Operations, read: Reports, *, strict: bool = False, sections: int = 15
) -> Iterator[Declaration]:
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    colour = WHOLE if sections == 1 else SECTIONED
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.brightness if strict else read.mode),
        rgb=colour,
        confirm_power=read.power,
        power_is_on=exactly_one,
        combined_power_is_on=not_zero,
        confirm_rgb=read.ack,
        confirm_white=None,
    )
    yield spec.sections(
        sections,
        rgb=colour,
        brightness=via.set_section_levels,
        lowest_brightness=1,
        unlit=(0, 0, 0),
        confirm=Read.SEGMENTS,
        confirm_brightness=Read.SEGMENTS,
        white_reach=as_picked,
        brightness_reach=as_picked,
        every_section=via.one_by_one,
    )
    yield spec.settings(
        via.gradual(
            GRADUAL, is_on=exactly_one, recover=True, required=True, readable=True, trusts_ack=False, ack_each=False
        )
    )
    yield spec.reports(read.mode, read.sections(3, colour_only=False, colour=None))
    yield spec.reports(read.bulk(Read.SEGMENTS, Read.GRADUAL, partial=not strict))
    state = (Read.BRIGHTNESS, Read.COLOUR_MODE) if strict else (Read.COLOUR_MODE,)
    yield spec.reports(
        read.on_connect(*((Read.POWER, *state) if strict else state)),
        read.polled(every_poll=(Read.POWER,), state=state, segments=()),
    )


def _lamp(product: Product) -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        "lamp",
        [Speaks(resolve_for(product), "ihoment_HBULK_EEFF", b"1.00.00", b"1.00.00", "segments", 3)],
        indirect=True,
    )


GRADUAL_BULK = replace(BULK, describe=_gradual)
STRICT_GRADUAL_BULK = replace(BULK, describe=partial(_gradual, strict=True))
LAMP = _lamp(BULK)
GRADUAL_LAMP = _lamp(GRADUAL_BULK)


def test_bulk_queries_include_only_the_settings_the_identity_has() -> None:
    assert frames(resolve_for(BULK), Query(Read.COLOUR_MODE))[0].hex() == "ac030241300000000000000000000000000000dc"
    assert frames(resolve_for(BULK), Query(Read.PARTS))[0].hex() == "ac0301300000000000000000000000000000009e"
    assert (
        frames(resolve_for(BULK), Query(Read.POWER_ON_BEHAVIOUR))[0].hex() == "ac030141000000000000000000000000000000ef"
    )
    assert (
        frames(resolve_for(GRADUAL_BULK), Query(Read.COLOUR_MODE))[0].hex()
        == "ac0302a5a30000000000000000000000000000ab"
    )


@GRADUAL_LAMP
@pytest.mark.parametrize("omitted", [None, 0x05, 0xA3, 0xA5])
async def test_combined_partial_reply_publishes_only_present_records_without_retry(hass, lamp, omitted) -> None:
    device = heard(Device(hass, ADDRESS, GRADUAL_BULK))
    lamp.camera[Domain.gradual] = 1
    if omitted is not None:
        lamp.bulk_omissions[omitted] = 20

    await device.refresh()

    requests = [packet for packet in lamp.written if packet[:5] == bytes([0xAC, 3, 2, 0xA5, 0xA3])]
    assert len(requests) == 1
    assert device.link.connected
    assert device.state.value("mode") == (None if omitted == 0x05 else ("static", 0))
    assert device.state.value("gradual") == (None if omitted == 0xA3 else 1)
    assert device.state.value(("colour", resolve_for(GRADUAL_BULK).segments)) == (
        None if omitted == 0xA5 else (255, 255, 255)
    )
    assert device.state.value("brightness") == 100
    assert not [packet for packet in lamp.written if packet[:4] == bytes([0xAC, 3, 1, 0xA3])]
    await device.link.release()


@GRADUAL_LAMP
async def test_partial_combined_reply_keeps_earlier_observations(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, GRADUAL_BULK))
    await device.refresh()
    lamp.camera[Domain.gradual] = 1
    lamp.segments[-1] = (30, (10, 20, 30))
    lamp.bulk_omissions.update({0xA3: 20, 0xA5: 20})
    lamp.written.clear()

    await device.link.release()
    await device.refresh()

    assert device.state.value("gradual") == 0
    assert device.state.value(("colour", resolve_for(GRADUAL_BULK).segments)) == (255, 255, 255)
    assert len([packet for packet in lamp.written if packet[0] == 0xAC]) == 1
    assert device.link.connected
    await device.link.release()


def test_combined_gradual_treats_nonstandard_flag_as_off() -> None:
    [packet] = bulk_frames(bytes([0xA3, 1, 2]))
    reply = decode(resolve_for(GRADUAL_BULK), packet)
    assert isinstance(reply, Reply) and reply.fields == {"gradual": 0}


def test_combined_gradual_rejects_an_empty_record() -> None:
    [packet] = bulk_frames(bytes([0xA3, 0]))
    assert decode(resolve_for(GRADUAL_BULK), packet) is None


@GRADUAL_LAMP
async def test_combined_gradual_confirms_a_write_from_a_fresh_reply(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, GRADUAL_BULK))
    await device.refresh()
    lamp.written.clear()

    assert await device.submit(SetRegister(Register.GRADUAL, 1))
    assert device.state.value("gradual") == 1
    assert [packet[:5] for packet in lamp.written if packet[0] == 0xAC] == [bytes([0xAC, 3, 2, 0xA5, 0xA3])]
    await device.link.release()


@GRADUAL_LAMP
async def test_partial_combined_reply_cannot_confirm_a_missing_write_value(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, GRADUAL_BULK))
    await device.refresh()
    lamp.written.clear()
    lamp.bulk_omissions[0xA3] = 2

    assert not await device.submit(SetRegister(Register.GRADUAL, 1))
    gradual = device.state.field("gradual")
    assert gradual.observed == 0 and not gradual.confirmed
    assert len([packet for packet in lamp.written if packet[:5] == bytes([0xAC, 3, 2, 0xA5, 0xA3])]) == 2
    assert device.link.connected

    await device.link.release()
    await device.refresh()
    refreshed = device.state.field("gradual")
    assert refreshed.observed == 1 and refreshed.confirmed
    await device.link.release()


@_lamp(STRICT_GRADUAL_BULK)
@pytest.mark.parametrize(("missing_domain", "mode_misses"), [(0x05, 1), (0xA3, 0), (0xA5, 0)])
async def test_strict_combined_reads_retry_each_required_value(hass, lamp, missing_domain, mode_misses) -> None:
    device = heard(Device(hass, ADDRESS, STRICT_GRADUAL_BULK))
    lamp.bulk_mode_misses = mode_misses
    if not mode_misses:
        lamp.bulk_omissions[missing_domain] = 1

    await device.refresh()

    queries = [packet for packet in lamp.written if packet[:5] == bytes([0xAC, 3, 2, 0xA5, 0xA3])]
    assert len(queries) == 2
    assert device.state.value("mode") == ("static", 0)
    assert device.state.value("gradual") == 0
    assert device.state.value(("colour", resolve_for(STRICT_GRADUAL_BULK).segments)) == (255, 255, 255)
    await device.link.release()


@GRADUAL_LAMP
@pytest.mark.parametrize(("missing_power", "stale_brightness"), [(True, False), (False, True)])
async def test_partial_setup_preserves_unknown_power_and_requires_fresh_brightness(
    hass, setup_entry, lamp, missing_power, stale_brightness
) -> None:
    lamp.brightness = 40
    if missing_power:
        lamp.bulk_omissions.update({1: 20, 4: 20})
    entry = await setup_entry(BULK.sku)
    assert entry.state.value == "loaded", entry.reason
    device = entry.runtime_data.device
    state = hass.states.get("light.govee_hbulk")
    assert state is not None
    if missing_power:
        assert state.state == STATE_UNKNOWN
        assert device.state.field("power").observed is None

    if stale_brightness:
        assert device.state.field("brightness").observed == 40
        lamp.bulk_omissions[4] = 20
    else:
        assert device.state.field("brightness").observed is None

    lamp.written.clear()
    assert not await device.submit(Brightness(40))
    brightness = device.state.field("brightness")
    assert not brightness.confirmed and brightness.requested == 40
    assert brightness.observed == (40 if stale_brightness else None)
    assert len([packet for packet in lamp.written if packet[:5] == bytes([0xAC, 3, 2, 0xA5, 0xA3])]) == 2
    await hass.async_block_till_done()
    state = hass.states.get("light.govee_hbulk")
    assert state is not None
    assert "brightness_pct" in state.attributes.get("unconfirmed_state_fields", [])
    assert device.link.connected

    lamp.bulk_omissions.clear()
    await device.link.release()
    await device.refresh()
    assert device.state.field("brightness").confirmed
    await hass.async_block_till_done()
    state = hass.states.get("light.govee_hbulk")
    assert state is not None
    assert "unconfirmed_state_fields" not in state.attributes


@LAMP
async def test_a_complete_bulk_reply_supplies_the_fields_it_actually_reports(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, BULK))
    lamp.power, lamp.report_parts_in_bulk = True, True
    lamp.parts = [False, True]
    await device.refresh()
    assert device.state.value("mode") == ("static", 0)
    assert device.state.value("brightness") == 100
    assert device.state.value(("part", 0)) is False
    assert device.state.value(("part", 1)) is True
    await device.link.release()


@LAMP
async def test_no_part_state_is_invented_when_setup_does_not_report_it(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, BULK))
    await device.refresh()
    assert all(device.state.value(("part", i)) is None for i in range(2))
    lamp.clients[-1].notify(frame(0xEE, 0x30, 1, 1, 1, 0))
    assert device.state.value(("part", 0)) is True
    assert device.state.value(("part", 1)) is False
    await device.link.release()


def test_partial_duplicate_and_reordered_bulk_replies_never_publish_fields() -> None:

    replies = bulk_frames(bytes([4, 1, 50, 0x99, 15, *range(15)]))
    pending = BulkAssembly()
    assert decode(resolve_for(BULK), replies[0], pending) is None
    reply = decode(resolve_for(BULK), replies[1], pending)
    assert isinstance(reply, Reply) and reply.fields == {"brightness": 50, BRIGHTNESS_NUMBER: 50}
    assert decode(resolve_for(BULK), replies[1], BulkAssembly()) is None
    duplicate = bulk_frames(bytes([4, 1, 10, 4, 1, 50]))
    assert decode(resolve_for(BULK), duplicate[0], BulkAssembly()) is None
    assert decode(resolve_for(BULK), replies[0], pending) is None
    corrupt = replies[1][:-1] + bytes([replies[1][-1] ^ 1])
    assert decode(resolve_for(BULK), corrupt, pending) is None
    assert decode(resolve_for(BULK), replies[1], pending) is None


@LAMP
@pytest.mark.parametrize(("option", "value"), [("on", 1), ("off", 2), ("previous", 0)])
async def test_power_on_select_keeps_its_registry_identity_and_three_options(
    hass, setup_entry, lamp, option, value
) -> None:

    entry = await setup_entry(BULK.sku, title="Govee HBULK")
    assert entry.state.value == "loaded", entry.reason
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id("select", DOMAIN, "aabbccddeeff_power_on_behaviour")
    assert entity_id is not None
    row = registry.async_get(entity_id)
    assert row is not None and row.hidden_by is er.RegistryEntryHider.INTEGRATION and row.disabled_by is None
    state = hass.states.get(entity_id)
    assert state.state == "previous"
    assert state.attributes["options"] == ["previous", "on", "off"]
    await hass.services.async_call("select", "select_option", {"entity_id": entity_id, "option": option}, blocking=True)
    assert lamp.bulk_settings[0x41] == bytes([2, value])
    assert hass.states.get(entity_id).state == option


def test_bulk_segment_pages_can_repeat_the_domain_and_have_a_short_last_page() -> None:
    model = resolve_for(replace(BULK, describe=partial(_gradual, sections=4)))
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
    assert decode(resolve_for(BULK), first, pending) is None
    pending.ask(False)  # the wait ended
    assert decode(resolve_for(BULK), last, pending) is None
    pending.ask(True)  # the next question starts clean
    assert decode(resolve_for(BULK), last, pending) is None


def test_both_controllers_device_records_and_a_music_mode_without_submode_still_give_the_mode() -> None:
    [packet] = bulk_frames(bytes([7, 2, 0x10, 0, 7, 2, 0x11, 0, 5, 1, 0x13]))
    reply = decode(resolve_for(BULK), packet)
    assert isinstance(reply, Reply)
    assert reply.fields == {"mode": ("music", None)}


def test_whole_colour_is_observed_without_inventing_segment_levels() -> None:
    model = resolve_for(replace(BULK, describe=partial(_gradual, sections=1)))
    [packet] = bulk_frames(bytes([5, 6, 0x0D, 255, 0, 0, 0, 0]))
    reply = decode(model, packet)
    assert isinstance(reply, Reply)
    assert reply.fields == {"mode": ("static", 0), ("colour", 1): (255, 0, 0)}


@LAMP
async def test_partial_bulk_data_does_not_cross_a_planned_reconnection(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, BULK))
    await device.refresh()
    replies = bulk_frames(bytes([4, 1, 10, 0x99, 15, *range(15)]))
    lamp.clients[-1].notify(replies[0])
    assert device.state.value("brightness") == 100
    await device.link.release()
    await device.link.connect()
    lamp.clients[-1].notify(replies[1])
    assert device.state.value("brightness") == 100
    await device.link.release()


@pytest.mark.parametrize("bad", [bytes([0xA3, 0]), bytes([4, 1, 10, 4, 1, 50])], ids=["refused", "duplicate"])
def test_an_unlisted_mode_does_not_excuse_another_bad_record(bad: bytes) -> None:
    mode = bytes([5, 2, 0x7B, 1])
    [alone] = bulk_frames(mode)
    reply = decode(resolve_for(GRADUAL_BULK), alone)
    assert isinstance(reply, Reply) and reply.fields == {"mode": UNKNOWN_MODE}
    assert all(decode(resolve_for(GRADUAL_BULK), packet) is None for packet in bulk_frames(mode + bad))
