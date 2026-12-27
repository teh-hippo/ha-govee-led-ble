"""H6006 scene and custom palette transitions at the BLE boundary."""

from itertools import pairwise
from time import monotonic

import pytest

from custom_components.ha_govee_led_ble.protocol.transport import BYTE_INDEX_UPLOAD_PREFIX, COMMAND_PREFIX, QUERY_PREFIX
from custom_components.ha_govee_led_ble.runtime.commands import RejectedError
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents import Colour, ColourTemp, PaletteDiy, Scene
from tests.fake_lamp import ADDRESS, frame, heard

LAMP_SKU = "H6006"


@pytest.fixture
async def device(hass, lamp):
    device = heard(Device(hass, ADDRESS, lamp.speaks.model.product))
    yield device
    await device.release()


@pytest.mark.parametrize("intent", [Colour((17, 34, 51)), ColourTemp(4000)])
async def test_static_colour_requires_matching_mode_readback(device, lamp, intent) -> None:
    await device.refresh()
    assert await device.submit(Scene("reading"))
    lamp.ignore_writes = True
    lamp.written.clear()
    assert not await device.submit(intent)
    assert lamp.mode == b"\x04\x0d\x00"
    assert any(packet[:3] == b"\xaa\x05\x01" for packet in lamp.written)


@pytest.mark.parametrize("accepted", [True, False])
async def test_scene_upload_verdict_controls_activation(device, lamp, monkeypatch, accepted) -> None:
    await device.refresh()
    lamp.written.clear()
    assert await device.submit(Scene("reading"))
    assert [packet for packet in lamp.written if packet[0] != QUERY_PREFIX] == [frame(0x33, 5, 4, 13, 0)]

    lamp.written.clear()
    writes = []
    handle = lamp.handle

    def record(client, packet: bytes) -> None:
        if packet[0] == BYTE_INDEX_UPLOAD_PREFIX:
            writes.append(monotonic())
        handle(client, packet)

    monkeypatch.setattr(lamp, "handle", record)
    lamp.uploads = "accepted" if accepted else "refused"
    if accepted:
        assert await device.submit(Scene("forest"))
        assert lamp.mode == b"\x04\x64\x00"
    else:
        with pytest.raises(RejectedError):
            await device.submit(Scene("forest"))
        assert lamp.mode == b"\x04\x0d\x00"
        assert not any(packet[0] == COMMAND_PREFIX for packet in lamp.written)
    assert len(writes) == 3
    assert all(later - earlier >= 0.125 for earlier, later in pairwise(writes))


@pytest.mark.parametrize(
    ("pairs", "family_body"),
    [
        (((5, 0),), bytes.fromhex("05 00 32 03 11 22 33")),
        (((0, 0), (5, 0)), bytes.fromhex("ff 00 32 03 11 22 33 04 00 00 05 00")),
    ],
)
async def test_custom_palette_uses_its_own_slot_and_returns_to_white(device, lamp, pairs, family_body) -> None:
    await device.refresh()
    assert await device.submit(Scene("reading"))
    lamp.written.clear()
    assert await device.submit(PaletteDiy(pairs, 50, ((17, 34, 51),), len(pairs) > 1, 23))
    assert [packet for packet in lamp.written if packet[0] != QUERY_PREFIX] == [
        frame(0xA3, 0, 1, 2, 4, family_body),
        frame(0xA3, 0xFF),
        frame(0x33, 5, 0x0A, 23),
    ]
    assert lamp.mode == b"\x0a\x17\x00"
    assert await device.submit(ColourTemp(4000))
    assert lamp.mode is None and lamp.kelvin == 4000
