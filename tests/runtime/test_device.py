"""Runtime behaviour against a fake H617A at the BLE boundary."""

import asyncio
from dataclasses import replace
from functools import reduce
from typing import Any
from unittest.mock import patch

import pytest
from bleak.exc import BleakError
from homeassistant.components.bluetooth import BluetoothServiceInfo
from pytest_homeassistant.components.bluetooth import MockBleakClient, inject_bluetooth_service_info

from custom_components.ha_govee_led_ble.models.h617a import MODEL
from custom_components.ha_govee_led_ble.models.vocab import Pacing
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents import (
    Brightness,
    Colour,
    Power,
    SegmentColourTemp,
)

ADDRESS = "AA:BB:CC:DD:EE:FF"
FAST = replace(MODEL, pacing=Pacing(reply=0.05, read=0.1))
WHITE = (255, 255, 255)


def frame(*parts: int | bytes) -> bytes:
    body = b"".join(bytes([part]) if isinstance(part, int) else part for part in parts).ljust(19, b"\0")
    return body + bytes([reduce(lambda a, b: a ^ b, body)])


class Lamp:
    """Acknowledges writes and answers queries from its own state, with scriptable faults."""

    def __init__(self) -> None:
        self.power, self.brightness, self.kelvin = False, 100, 0
        self.segments: list[tuple[int, tuple[int, ...]]] = [(100, WHITE)] * 15
        self.versions = {0x06: b"1.06.10", 0x07: b"\x031.00.05"}
        self.delay: dict[int, float] = {}  # query domain -> reply delay
        self.drop: dict[int, int] = {}  # query domain -> replies to drop
        self.ignore_writes = False  # acknowledge, update only the colour-mode echo
        self.fail: dict[str, BaseException] = {}  # "notify" or "write" -> error
        self.clients: list[FakeClient] = []
        self.written: list[bytes] = []

    def handle(self, client: FakeClient, data: bytes) -> None:
        self.written.append(data)
        if data[0] == 0x33:
            self._apply(data)
            return client.notify(frame(0x33, data[1]))
        domain = data[1]
        if self.drop.get(domain):
            self.drop[domain] -= 1
            return None
        reply = self._reply(domain, data[2])
        asyncio.get_running_loop().call_later(self.delay.get(domain, 0), client.notify, reply)
        return None

    def _apply(self, data: bytes) -> None:
        if data[1:4] == b"\x05\x15\x01":
            self.kelvin = int.from_bytes(data[7:9])
        if self.ignore_writes:
            return
        mask = int.from_bytes(data[12:14] if data[3] == 1 else data[5:7], "little")
        hit = [n for n in range(15) if mask >> n & 1]
        if data[1] == 0x01:
            self.power = bool(data[2])
        elif data[1] == 0x04:
            self.brightness = data[2]
        elif data[3] == 0x01:
            rgb = tuple(data[9:12] if self.kelvin else data[4:7])  # a Kelvin write stores its companion
            for n in hit:
                self.segments[n] = (self.segments[n][0], rgb)
        elif data[3] == 0x02:
            for n in hit:
                self.segments[n] = (data[4], self.segments[n][1])

    def _reply(self, domain: int, group: int) -> bytes:
        if domain == 0xA5:
            records = b"".join(bytes([level, *rgb]) for level, rgb in self.segments[(group - 1) * 3 : group * 3])
            return frame(0xAA, 0xA5, group, records)
        values = {
            0x01: bytes([self.power]),
            0x04: bytes([self.brightness]),
            0x05: b"\x15\x01" + self.kelvin.to_bytes(2),
        }
        return frame(0xAA, domain, values.get(domain) or self.versions[domain])


class FakeClient(MockBleakClient):  # type: ignore[misc]
    lamp: Lamp

    def __init__(self, device, *args, disconnected_callback=None, **kwargs) -> None:
        # Skip the platform backend; this client only talks to the fake lamp.
        self.lost = disconnected_callback
        self.connected, self.cache_cleared = True, False
        self.callback: Any = None
        self.lamp.clients.append(self)

    @property
    def is_connected(self) -> bool:
        return self.connected

    async def disconnect(self, *args, **kwargs) -> None:
        self.connected = False

    async def clear_cache(self, *args, **kwargs) -> bool:
        self.cache_cleared = True
        return True

    async def start_notify(self, _uuid, callback, **kwargs) -> None:
        if error := self.lamp.fail.get("notify"):
            raise error
        self.callback = callback

    async def write_gatt_char(self, _uuid, data, response=False) -> None:
        if error := self.lamp.fail.get("write"):
            raise error
        self.lamp.handle(self, bytes(data))

    def notify(self, data: bytes) -> None:
        if self.connected:
            self.callback(None, bytearray(data))


@pytest.fixture
def lamp(hass, enable_bluetooth):
    inject_bluetooth_service_info(hass, BluetoothServiceInfo("lamp", ADDRESS, -60, {}, {}, [], "local"))
    lamp = Lamp()
    FakeClient.lamp = lamp
    with patch("custom_components.ha_govee_led_ble.runtime.ble_connection.BleakClientWithServiceCache", FakeClient):
        yield lamp


@pytest.fixture
async def device(hass, lamp):
    device = Device(hass, ADDRESS, FAST)
    yield device
    await device.release()


def queries(lamp: Lamp, domain: int) -> int:
    return sum(data[:2] == bytes([0xAA, domain]) for data in lamp.written)


@pytest.mark.parametrize(
    ("delay", "drop", "after_connect", "after_command"),
    [
        pytest.param({}, {}, "modern", "modern", id="prompt"),
        pytest.param({0x06: 0.3}, {}, "pending", "modern", id="late-firmware-after-hardware"),
        pytest.param({}, {0x07: 1}, "pending", "modern", id="split-across-operations"),
        pytest.param({}, {0x07: 99}, "pending", "pending", id="hardware-never-answers"),
    ],
)
async def test_identity_is_never_fatal(device, lamp, delay, drop, after_connect, after_command) -> None:
    lamp.delay, lamp.drop = delay, drop
    await device.refresh()
    assert device.identity.revision.name == after_connect
    assert device.state.field("power").observed is False  # state queries still ran

    await asyncio.sleep(0.3)
    await device.submit(Power(True))
    assert device.identity.revision.name == after_command
    assert device.state.field("power").confirmed  # controls work while identity is pending


@pytest.mark.parametrize(
    ("intent", "key", "requested", "pages"),
    [
        (Power(True), "power", True, 1),
        (Brightness(40), "brightness", 40, 1),
        (Colour((255, 0, 0)), ("colour", 15), (255, 0, 0), 5),
        (SegmentColourTemp((1, 2), 3000), ("colour", 2), 3000, 1),
    ],
    ids=["power", "brightness", "rgb", "segment-kelvin"],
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
        assert not device.state.field(key).confirmed


async def test_ack_and_colour_mode_echo_do_not_confirm_segment_kelvin(device, lamp) -> None:
    await device.refresh()
    lamp.ignore_writes = True  # acknowledges, and the colour-mode reply echoes the Kelvin

    await device.submit(SegmentColourTemp((1,), 3000))
    await device.refresh()

    assert device.state.field("mode").observed == ("static", 3000)
    assert not device.state.field(("colour", 1)).confirmed


async def test_latest_request_wins(device, lamp) -> None:
    await device.refresh()
    lamp.written.clear()

    await asyncio.gather(*(device.submit(Brightness(level)) for level in (10, 20, 30, 40)))

    assert [data[2] for data in lamp.written if data[:2] == b"\x33\x04"] == [10, 40]
    item = device.state.field("brightness")
    assert (item.requested, item.observed, item.confirmed) == (40, 40, True)


async def test_baseline_survives_planned_release_only(hass, device, lamp) -> None:
    await device.refresh()
    await device.submit(SegmentColourTemp((1,), 3000))
    baseline = device.state.baseline
    assert baseline is not None and baseline["colour", 1] == 3000  # the delivered write keeps its Kelvin intent

    await device.release()
    assert device.state.baseline == baseline

    await device.refresh()
    lamp.clients[-1].lost(lamp.clients[-1])
    await hass.async_block_till_done()
    assert device.state.baseline is None
    assert not lamp.clients[-1].connected


@pytest.mark.parametrize(
    ("where", "error"),
    [
        ("notify", BleakError("notify failed")),
        ("write", BleakError("write failed")),
        ("write", BleakError("org.bluez.Error.DoesNotExist: characteristic not found")),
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
    assert client.cache_cleared == ("DoesNotExist" in str(error))
    assert device.state.field("power").requested is None  # nothing was delivered
    assert device.state.baseline is None
