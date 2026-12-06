"""Runtime behaviour against a fake H617A at the BLE boundary."""

import asyncio
from dataclasses import replace

import pytest
from bleak.exc import BleakCharacteristicNotFoundError, BleakError

from custom_components.ha_govee_led_ble.models.h617a import MODEL
from custom_components.ha_govee_led_ble.models.h6199 import MODEL as H6199
from custom_components.ha_govee_led_ble.models.vocab import Case, Pacing, Rule, When
from custom_components.ha_govee_led_ble.protocol.transport import A3_PREFIX, COMMAND_PREFIX, QUERY_PREFIX
from custom_components.ha_govee_led_ble.runtime.commands import MISSES_BEFORE_DROP, RejectedError
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents import (
    Brightness,
    Colour,
    PaletteDiy,
    Power,
    SegmentColourTemp,
)
from tests.fake_lamp import ADDRESS, SEGMENTS, Domain, Lamp, Speaks

FAST = replace(MODEL, pacing=Pacing(reply=0.05, read=0.1, state_poll=0, segment_poll=0))  # every poll reads all
SLOW = replace(MODEL, pacing=Pacing(reply=0.05, read=0.1))


@pytest.fixture
async def device(hass, lamp):
    device = Device(hass, ADDRESS, FAST)
    yield device
    await device.release()


def queries(lamp: Lamp, domain: int) -> int:
    return sum(data[:2] == bytes([QUERY_PREFIX, domain]) for data in lamp.written)


async def test_identity_and_baseline_survive_a_lost_link(hass, device, lamp) -> None:
    await device.refresh()
    await device.submit(SegmentColourTemp((1,), 3000))
    baseline = device.state.baseline
    assert baseline is not None and baseline["colour", 1] == 3000  # the delivered write keeps its Kelvin intent

    lamp.clients[-1].lost(lamp.clients[-1])  # the lamp ends the link
    await hass.async_block_till_done()
    assert not lamp.clients[-1].connected
    assert device.identity.missing == []
    assert device.state.baseline == baseline

    before = len(lamp.written)
    await device.submit(Power(True))
    assert lamp.written[before][:2] == bytes([QUERY_PREFIX, Domain.firmware])  # identity first on the new link


async def test_a_lamp_that_does_not_answer_its_hardware_version_is_not_ready(device, lamp) -> None:
    lamp.drop = {Domain.hardware: 99}  # hardware never answers
    with pytest.raises(TimeoutError, match="hardware"):
        await device.refresh()
    assert device.identity.missing == ["hardware version"]
    assert queries(lamp, Domain.power) == 0  # nothing after the versions is read before they are known


async def test_a_new_connection_reads_in_the_reference_order(device, lamp) -> None:
    await device.refresh()

    asked = list(dict.fromkeys(data[1] for data in lamp.written if data[0] == QUERY_PREFIX))
    order = [Domain.firmware, Domain.hardware, Domain.power, Domain.brightness, Domain.colour_mode, Domain.segments]
    assert asked == order


ONE_PAGE = 3  # segments: the default lamp's page holds three


async def test_the_baseline_takes_its_geometry_from_the_lamps_identity(hass, lamp) -> None:
    """A rule may give some lamps of a model fewer segments: the baseline waits only for this lamp's."""
    one_page = replace(FAST.commands, segments=ONE_PAGE)
    model = replace(
        FAST,
        rules=(
            *FAST.rules,
            Rule(
                "test: one page of segments below firmware 9.00.00",
                cases=(Case((When("9.00.00"),), {"commands": FAST.commands}),),
                otherwise={"commands": one_page},
            ),
        ),
    )
    device = Device(hass, ADDRESS, model)

    await device.refresh()

    baseline = device.state.baseline
    assert baseline is not None and ("colour", ONE_PAGE + 1) not in baseline
    await device.release()


STANDARD_PROTOCOL = {0x8803: bytes.fromhex("ec000201")}  # protocol 2/1, keyed as HA keys manufacturer data
H6199_LAMP = Speaks(
    H6199, "ihoment_H6199_EEFF", b"1.10.04", b"3.02.01", "segments", 4, STANDARD_PROTOCOL, wifi=(b"1.00.30", b"1.03.00")
)


def _h6199(hass, lamp: Lamp) -> Device:
    device = Device(hass, ADDRESS, replace(H6199, pacing=FAST.pacing))
    device.identity.advertisement(lamp.speaks.advertised)
    return device


@pytest.mark.parametrize("lamp", [H6199_LAMP], indirect=True)
async def test_a_lamp_that_never_answers_its_wifi_versions_is_ready(hass, lamp) -> None:
    device = _h6199(hass, lamp)
    lamp.drop = {Domain.wifi_firmware: 99, Domain.wifi_hardware: 99}

    await device.refresh()

    assert device.identity.missing == []
    assert (queries(lamp, Domain.wifi_firmware), queries(lamp, Domain.wifi_hardware)) == (1, 1)  # asked once
    assert device.identity.current.video_registers == frozenset()  # not offered without them
    assert device.state.field("power").observed is not None
    await device.release()


@pytest.mark.parametrize("lamp", [H6199_LAMP], indirect=True)
async def test_versions_are_read_again_on_every_new_connection(hass, lamp) -> None:
    device = _h6199(hass, lamp)
    await device.refresh()
    await device.release()
    lamp.versions[Domain.wifi_firmware] = b"1.00.31"  # updated while disconnected

    await device.refresh()

    assert device.identity.wifi_firmware == "1.00.31"
    await device.release()


@pytest.mark.parametrize(
    ("intent", "key", "requested", "pages"),
    [
        (Power(True), "power", True, 1),
        (Brightness(40), "brightness", 40, 1),
        (SegmentColourTemp((1, 2), 3000), ("colour", 2), 3000, 1),
    ],
    ids=["power", "brightness", "segment-kelvin"],
)
@pytest.mark.parametrize("applied", [True, False], ids=["confirm", "mismatch"])
async def test_confirmation_needs_matching_readback(device, lamp, intent, key, requested, pages, applied) -> None:
    await device.refresh()
    lamp.ignore_writes = not applied
    before = len(lamp.written)

    await device.submit(intent)

    item = device.state.field(key)
    assert (item.requested, item.confirmed) == (requested, applied)
    # One evidence read, plus one re-read after a mismatch.
    assert sum(data[0] == QUERY_PREFIX for data in lamp.written[before:]) == pages * (1 if applied else 2)
    if not applied:
        assert item.observed not in (None, requested)
        await device.refresh()
        item = device.state.field(key)
        assert (item.requested, item.confirmed) == (None, True)  # a routine read the device contradicts wins


async def test_whole_strip_colour_confirms_on_ack_and_a_later_poll_overrules_it(device, lamp) -> None:
    await device.refresh()
    lamp.ignore_writes = True  # acknowledges without applying
    before = len(lamp.written)

    await device.submit(Colour((255, 0, 0)))
    item = device.state.field(("colour", SEGMENTS))
    assert (item.requested, item.confirmed, item.stale) == ((255, 0, 0), True, True)
    assert not any(data[0] == QUERY_PREFIX for data in lamp.written[before:])  # no readback

    await device.refresh()
    item = device.state.field(("colour", SEGMENTS))
    assert not item.stale and item.observed != (255, 0, 0)  # the fresh page reading is what the light shows


async def test_ack_and_colour_mode_echo_do_not_confirm_segment_kelvin(device, lamp) -> None:
    await device.refresh()
    lamp.ignore_writes = True  # acknowledges, and the colour-mode reply echoes the Kelvin

    await device.submit(SegmentColourTemp((1,), 3000))
    assert not device.state.field(("colour", 1)).confirmed
    await device.refresh()

    assert device.state.field("mode").observed == ("static", 3000)
    item = device.state.field(("colour", 1))
    assert item.requested is None  # never confirmed by the echo; the pages contradicted it, so the device wins


async def test_a_held_poll_reads_power_until_power_changes_outside(hass, lamp) -> None:
    device = Device(hass, ADDRESS, SLOW)
    device.link.hold = True
    await device.refresh()
    lamp.written.clear()

    await device.refresh()
    assert [data[1] for data in lamp.written] == [Domain.power]

    lamp.power = not lamp.power  # a remote, the lamp's button or a schedule
    lamp.written.clear()
    await device.refresh()
    read = {data[1] for data in lamp.written}
    assert {Domain.power, Domain.brightness, Domain.colour_mode, Domain.segments} <= read
    await device.release()


async def test_a_held_poll_reads_the_segment_pages_when_their_clock_comes_round(hass, lamp) -> None:
    clock = 0.2
    device = Device(hass, ADDRESS, replace(SLOW, pacing=replace(SLOW.pacing, segment_poll=clock)))
    device.link.hold = True
    await device.refresh()
    lamp.written.clear()

    await device.refresh()
    assert Domain.segments not in {data[1] for data in lamp.written}
    await asyncio.sleep(clock)  # the clock itself is what the poll waits for
    await device.refresh()
    assert Domain.segments in {data[1] for data in lamp.written}
    await device.release()


@pytest.mark.parametrize(
    ("answer", "error"), [("refused", RejectedError), ("unanswered", TimeoutError)], ids=["refused", "unanswered"]
)
async def test_an_upload_the_lamp_does_not_accept_is_never_started(device, lamp, answer, error) -> None:
    await device.refresh()
    lamp.uploads = answer
    before = len(lamp.written)

    with pytest.raises(error):
        await device.submit(PaletteDiy(((0, 0),), 50, ((255, 0, 0),), combined=False, code=1))

    assert lamp.written[before][0] == A3_PREFIX
    assert not [data for data in lamp.written[before:] if data[0] == COMMAND_PREFIX]  # the selector never went out
    assert lamp.mode is None


async def test_latest_request_wins(device, lamp) -> None:
    await device.refresh()
    lamp.written.clear()

    await asyncio.gather(*(device.submit(Brightness(level)) for level in (10, 20, 30, 40)))

    assert [data[2] for data in lamp.written if data[:2] == b"\x33\x04"] == [10, 40]
    item = device.state.field("brightness")
    assert (item.requested, item.observed, item.confirmed) == (40, 40, True)


@pytest.mark.parametrize(
    ("where", "error"),
    [
        ("notify", BleakError("notify failed")),
        ("write", BleakError("write failed")),
        ("write", BleakCharacteristicNotFoundError("00010203-0405-0607-0809-0a0b0c0d2b11")),
        ("write", asyncio.CancelledError()),
    ],
    ids=["notify", "write", "stale-gatt", "cancelled"],
)
async def test_every_failure_closes_the_client(device, lamp, where, error) -> None:
    await device.refresh()
    await device.release()
    lamp.fail[where] = error

    with pytest.raises(type(error)):
        await device.submit(Power(True))

    client = lamp.clients[-1]
    assert not client.connected
    assert not device.link.connected
    assert client.cache_cleared == isinstance(error, BleakCharacteristicNotFoundError)
    assert device.state.field("power").requested is None  # nothing was delivered


async def test_an_unanswered_query_is_asked_again(device, lamp) -> None:
    lamp.drop = {Domain.brightness: MISSES_BEFORE_DROP}  # answered at the last try before the link would end

    await device.refresh()

    assert device.state.field("brightness").observed is not None
    assert device.link.connected


async def test_a_lamp_that_stops_answering_loses_its_link(device, lamp) -> None:
    lamp.drop = {Domain.brightness: MISSES_BEFORE_DROP + 1}

    with pytest.raises(TimeoutError, match="brightness"):
        await device.refresh()

    assert not device.link.connected
    assert not lamp.clients[-1].connected


async def test_later_reply_confirms_a_request_whose_evidence_was_lost(device, lamp) -> None:
    await device.refresh()
    lamp.drop = {Domain.brightness: MISSES_BEFORE_DROP + 1}  # the lamp applies the write, then stops answering

    await device.submit(Brightness(40))
    assert not device.state.field("brightness").confirmed
    assert not device.link.connected

    await device.refresh()
    item = device.state.field("brightness")
    assert (item.requested, item.confirmed) == (40, True)


async def test_an_idle_link_is_released_and_the_next_command_reconnects(hass, lamp) -> None:
    device = Device(hass, ADDRESS, replace(FAST, pacing=replace(FAST.pacing, idle_release=0.05)))
    await device.refresh()

    await asyncio.sleep(0.2)
    assert [client.connected for client in lamp.clients] == [False]  # released

    await device.submit(Brightness(40))
    assert device.link.connected
    assert device.state.field("brightness").confirmed
    await device.release()


async def test_a_reconnect_reads_identity_before_the_command_and_state_after(hass, device, lamp) -> None:
    await device.refresh()
    await device.release()
    lamp.versions[Domain.firmware] = b"1.09.00"  # updated while disconnected
    before = len(lamp.written)

    await device.submit(Power(True))

    sent = [data[:2].hex() for data in lamp.written[before:]]
    assert sent.index("aa06") < sent.index("3301")  # the lamp's identity is read before the command is built
    assert device.identity.firmware == "1.09.00"
    assert "aaa5" not in sent  # the call returned before state recovery finished
    await hass.async_block_till_done()
    sent = [data[:2].hex() for data in lamp.written[before:]]
    assert sent.index("3301") < sent.index("aaa5")  # state is read after the command
    assert sent.count("aa06") == 1  # identity is read once per connection


async def test_only_a_new_connection_reads_identity(device, lamp) -> None:
    await device.refresh()
    assert queries(lamp, Domain.firmware) == 1
    device.link.hold = True

    await device.refresh()  # the link is still open
    assert queries(lamp, Domain.firmware) == 1

    await device.release()
    await device.refresh()
    assert queries(lamp, Domain.firmware) == 2


async def test_recovery_waits_for_the_rest_of_the_call(hass, device, lamp) -> None:
    await device.refresh()
    await device.release()
    before = len(lamp.written)

    await device.submit(Power(True))  # one service call: power, then brightness
    await device.submit(Brightness(40))
    await hass.async_block_till_done()

    sent = [data[:2].hex() for data in lamp.written[before:]]
    assert sent.index("3304") < sent.index("aaa5")  # recovery runs after the call, not between its commands


async def test_an_unreadable_version_counts_as_no_answer(device, lamp) -> None:
    device.link.hold = True
    lamp.versions[Domain.firmware] = b"1.xx.00"
    with pytest.raises(TimeoutError, match="firmware"):
        await device.refresh()
    assert not device.link.connected  # the link ends, as after too many unanswered queries

    lamp.versions[Domain.firmware] = b"1.05.00"
    await device.refresh()
    assert device.identity.missing == []
