"""H6008 playback and static colour at the BLE boundary."""

from dataclasses import replace
from itertools import pairwise
from time import monotonic

import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.static_colour import send_section_rgb_and_kelvin
from custom_components.ha_govee_led_ble.protocol.transport import QUERY_PREFIX
from custom_components.ha_govee_led_ble.runtime.commands import RejectedError, UnansweredError
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents import Colour, ColourTemp, PaletteDiy, Power, Scene
from custom_components.ha_govee_led_ble.runtime.state import DeviceState
from tests.fake_lamp import ADDRESS, Domain, frame, heard
from tests.identified import resolve_for

LAMP_SKU = "H6008"


@pytest.fixture
async def device(hass, lamp, request):
    model = MODELS[LAMP_SKU]
    connection = replace(model.connection, pacing=replace(model.pacing, read=0.05))
    device = heard(Device(hass, ADDRESS, replace(model, connection=connection)))
    protocol = getattr(request, "param", 2)
    device.advertisement({0x8801: bytes((0xEC, 0, protocol, 1))}, lamp.speaks.name)
    yield device
    await device.release()


@pytest.mark.parametrize("device", [1, 2], indirect=True)
async def test_bulb_reports_external_music_before_returning_to_static_colour(device, lamp) -> None:
    lamp.mode = b"\x13\x05\x32"
    await device.refresh()
    assert device.state.reported("mode") == ("music", 5)
    assert await device.submit(Colour((17, 34, 51)))
    assert device.state.reported("mode") == ("static", 0)


@pytest.mark.parametrize(
    ("intent", "payload"),
    [
        (Colour((17, 34, 51)), bytes.fromhex("1122330000000000")),
        (Colour((255, 169, 87)), bytes.fromhex("ffa9570a8cffae54")),
        (Colour((255, 249, 251)), bytes.fromhex("fff9fb1964fff9fb")),
        (Colour((255, 249, 253)), bytes.fromhex("fff9fd0000000000")),
        (ColourTemp(2700), bytes.fromhex("ffffff0a8cffae54")),
        (ColourTemp(6500), bytes.fromhex("ffffff1964fff9fb")),
    ],
)
async def test_bulb_leaves_scene_only_with_matching_static_readback(device, lamp, intent, payload) -> None:
    await device.refresh()
    assert await device.submit(Scene("reading"))
    lamp.ignore_writes = True
    lamp.written.clear()
    assert not await device.submit(intent)
    assert lamp.mode == b"\x04\x0d\x00"
    assert frame(0x33, 5, 0x0D, payload) in lamp.written
    assert frame(QUERY_PREFIX, 5, 1) in lamp.written
    lamp.ignore_writes = False
    assert await device.submit(intent)


def test_kelvin_confirmation_does_not_follow_colour_writer() -> None:
    bulb = resolve_for(MODELS[LAMP_SKU])
    assert bulb.light.rgb is not None
    light = replace(bulb.light, rgb=replace(bulb.light.rgb, write=send_section_rgb_and_kelvin))
    model = replace(bulb, declarations=tuple(light if item is bulb.light else item for item in bulb.declarations))
    state = DeviceState(lambda: model, False)
    assert not state.matches(("colour", 1), 2700, model.commands.kelvin(2700)[1])
    assert state.matches(("colour", 1), 2700, 2700)


@pytest.mark.parametrize("device", [1, 2], indirect=True)
@pytest.mark.parametrize("reported_kelvin", [0, 2800, 2700])
async def test_bulb_white_picker_requires_numeric_kelvin_confirmation(device, lamp, reported_kelvin) -> None:
    await device.refresh()
    lamp.ignore_writes = True
    lamp.mode = b"\x0d\xff\xae\x54" + reported_kelvin.to_bytes(2, "big") + b"\xff\xae\x54"
    assert await device.submit(Colour((255, 169, 87))) is (reported_kelvin == 2700)


@pytest.mark.parametrize("device", [1, 2], indirect=True)
@pytest.mark.parametrize("prefix", [b"", b"\x03"])
async def test_bulb_reads_tagged_or_untagged_hardware(device, lamp, prefix) -> None:
    lamp.versions[Domain.hardware] = prefix + b"1.02.01"
    await device.refresh()
    assert device.identity.hardware == "1.02.01"
    assert frame(QUERY_PREFIX, Domain.hardware, 3) in lamp.written
    assert await device.submit(Power(True))


async def test_bulb_stays_unidentified_without_a_hardware_version(device, lamp) -> None:
    del lamp.versions[Domain.hardware]
    with pytest.raises(UnansweredError, match="hardware"):
        await device.submit(Power(True))
    assert device.identity.missing == ["hardware version"]
    assert frame(0x33, 1, 1) not in lamp.written


async def test_bulb_reads_an_empty_hardware_version_as_reported(device, lamp) -> None:
    lamp.versions[Domain.hardware] = b"\x03"
    assert await device.submit(Power(True))
    assert device.identity.hardware == ""
    assert frame(0x33, 1, 1) in lamp.written


async def test_bulb_selects_white_light_without_an_upload_but_forest_waits_for_the_ack(device, lamp) -> None:
    await device.refresh()
    lamp.written.clear()
    lamp.uploads = "refused"
    assert await device.submit(Scene("white light"))
    assert [packet for packet in lamp.written if packet[0] != QUERY_PREFIX] == [frame(0x33, 5, 4, 0xB1, 4)]
    lamp.written.clear()
    with pytest.raises(RejectedError):
        await device.submit(Scene("forest"))
    assert any(packet.startswith(b"\xa3\x00\x01") for packet in lamp.written)
    assert frame(0x33, 5, 4, 100) not in lamp.written
    assert lamp.mode == b"\x04\xb1\x04"


async def test_bulb_spaces_forest_fragments_and_activation(device, lamp, monkeypatch) -> None:
    await device.refresh()
    lamp.uploads = "accepted"
    times = []
    handle = lamp.handle

    def record(client, packet: bytes) -> None:
        if packet[0] == 0xA3 or packet == frame(0x33, 5, 4, 100):
            times.append(monotonic())
        handle(client, packet)

    monkeypatch.setattr(lamp, "handle", record)
    assert await device.submit(Scene("forest"))
    assert len(times) == 4
    assert all(later - earlier >= 0.115 for earlier, later in pairwise(times))


@pytest.mark.parametrize("verdict", ["accepted", "refused", "unanswered"])
async def test_bulb_palette_upload_verdict_gates_its_saved_slot(device, lamp, verdict) -> None:
    await device.refresh()
    assert await device.submit(Scene("reading"))
    lamp.written.clear()
    lamp.uploads = verdict
    intent = PaletteDiy(((0, 0), (5, 0)), 50, ((17, 34, 51),), True, 23)
    upload = [
        frame(0xA3, 0, 1, 2, 4, bytes.fromhex("ff0032031122330400000500")),
        frame(0xA3, 0xFF),
    ]
    if verdict == "accepted":
        assert await device.submit(intent)
        assert lamp.mode == b"\x0a\x17\x00"
        upload.append(frame(0x33, 5, 0x0A, 23))
    else:
        with pytest.raises(RejectedError if verdict == "refused" else UnansweredError):
            await device.submit(intent)
        assert lamp.mode == b"\x04\x0d\x00"
    writes = [packet for packet in lamp.written if packet[0] != QUERY_PREFIX]
    assert writes[:2] == upload[:2]
    assert set(writes) == set(upload)
