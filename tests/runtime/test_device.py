"""Runtime behaviour against a fake H617A at the BLE boundary."""

import asyncio
from dataclasses import replace

import pytest
from bleak.exc import BleakCharacteristicNotFoundError, BleakError

from custom_components.ha_govee_led_ble.models.h617a import MODEL
from custom_components.ha_govee_led_ble.models.vocab import Pacing
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents import (
    Brightness,
    Colour,
    Power,
    SegmentColourTemp,
)
from tests.fake_lamp import ADDRESS, Lamp

FAST = replace(MODEL, pacing=Pacing(reply=0.05, read=0.1, keep_alive=0.1))


@pytest.fixture
async def device(hass, lamp):
    device = Device(hass, ADDRESS, FAST)
    yield device
    await device.release()


def queries(lamp: Lamp, domain: int) -> int:
    return sum(data[:2] == bytes([0xAA, domain]) for data in lamp.written)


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
    assert lamp.written[before][:2] == b"\x33\x01"  # no identity reads ahead of the command


async def test_a_held_link_is_kept_alive(device, lamp) -> None:
    device.link.hold = True
    await device.refresh()
    before = queries(lamp, 0x01)

    await asyncio.sleep(0.35)

    assert queries(lamp, 0x01) >= before + 2  # the power query breaks every quiet spell
    assert device.link.connected


async def test_a_released_link_is_not_kept_alive(device, lamp) -> None:
    await device.refresh()
    before = queries(lamp, 0x01)

    await asyncio.sleep(0.35)

    assert queries(lamp, 0x01) == before


async def test_nothing_is_sent_without_identity(device, lamp) -> None:
    lamp.drop = {0x07: 99}  # hardware never answers
    await device.refresh()
    before = len(lamp.written)

    with pytest.raises(ValueError, match="hardware version unknown"):
        await device.submit(Power(True))
    assert not any(data[:2] == bytes([0x33, 0x01]) for data in lamp.written[before:])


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
    assert sum(data[0] == 0xAA for data in lamp.written[before:]) == pages * (1 if applied else 2)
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
    item = device.state.field(("colour", 15))
    assert (item.requested, item.confirmed, item.stale) == ((255, 0, 0), True, True)
    assert not any(data[0] == 0xAA for data in lamp.written[before:])  # no readback

    await device.refresh()
    item = device.state.field(("colour", 15))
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


async def test_later_reply_confirms_a_request_whose_evidence_was_lost(device, lamp) -> None:
    await device.refresh()
    lamp.drop = {0x04: 2}  # the lamp applies the write, but both evidence reads go missing

    await device.submit(Brightness(40))
    assert not device.state.field("brightness").confirmed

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


async def test_a_reconnect_sends_the_command_first(hass, device, lamp) -> None:
    await device.refresh()
    await device.release()
    before = len(lamp.written)

    await device.submit(Power(True))

    sent = [data[:2].hex() for data in lamp.written[before:]]
    assert sent[0] == "3301"  # no identity reads ahead of the command
    assert "aaa5" not in sent  # the call returned before state recovery finished
    await hass.async_block_till_done()
    sent = [data[:2].hex() for data in lamp.written[before:]]
    assert "aa06" not in sent and "aa07" not in sent
    assert "aaa5" in sent  # state recovery follows the command
    assert device.identity.missing == []


async def test_the_poll_rereads_identity(device, lamp) -> None:
    await device.refresh()
    before = len(lamp.written)

    await device.refresh()

    sent = [data[:2].hex() for data in lamp.written[before:]]
    assert sent[:2] == ["aa06", "aa07"]


async def test_recovery_waits_for_the_rest_of_the_call(hass, device, lamp) -> None:
    await device.refresh()
    await device.release()
    before = len(lamp.written)

    await device.submit(Power(True))  # one service call: power, then brightness
    await device.submit(Brightness(40))
    await hass.async_block_till_done()

    sent = [data[:2].hex() for data in lamp.written[before:]]
    assert sent.index("3304") < sent.index("aaa5")  # recovery runs after the call, not between its commands
