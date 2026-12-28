import asyncio

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.transport import uploads, xor_checksum
from custom_components.ha_govee_led_ble.runtime.commands import RejectedError
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents import MusicIntent, PartPower, Power, SegmentColour, frames
from custom_components.ha_govee_led_ble.runtime.status import UNKNOWN_MODE, Reply, decode
from tests.conftest import call, setup_loaded
from tests.fake_lamp import ADDRESS, Domain, Speaks, frame, heard
from tests.identified import resolve_for

PRODUCT = MODELS["H60B2"]


def _lamp(firmware: str, hardware: str) -> Speaks:
    model = resolve_for(PRODUCT, firmware=firmware, hardware=hardware, protocol="1/1")
    return Speaks(model, "synthetic", firmware.encode(), hardware.encode(), "segments", 3, music_reply_selector=0x0F)


DEFAULT = _lamp("1.00.00", "1.00.00")
MODEL = DEFAULT.model
LAMP = pytest.mark.parametrize("lamp", [DEFAULT], indirect=True)


@LAMP
@pytest.mark.parametrize("selector", [0x14, 0x15])
async def test_temperature_report_fills_heads_with_its_tint_at_full_level(hass, lamp, selector: int) -> None:
    device = heard(Device(hass, ADDRESS, PRODUCT))
    lamp.segments = [(20, (1, 2, 3)), (40, (4, 5, 6)), (60, (7, 8, 9))]
    try:
        for kelvin in (4000, 0):
            lamp.mode = bytes((selector, 1)) + kelvin.to_bytes(2)
            await device.refresh()
            lamp.clients[-1].notify(frame(0xAA, 5, lamp.mode))
            baseline = device.state.baseline
            assert baseline is not None
            for n, (level, rgb) in enumerate(lamp.segments, 1):
                expected = (255, 213, 161) if kelvin else rgb
                assert baseline["colour", n] == device.state.value(("colour", n)) == expected
                assert baseline["level", n] == device.state.value(("level", n)) == (100 if kelvin else level)
            if kelvin:
                lamp.clients[-1].notify(frame(0xAA, 5, selector, 1, (4001).to_bytes(2)))
                lamp.clients[-1].notify(frame(0xAA, Domain.segments, 1, bytes((10, 1, 2, 3)) * 3))
                assert device.state.value(("colour", 1)) is None
                assert device.state.value(("level", 1)) == 10
                assert device.state.baseline is None
                assert await device.submit(SegmentColour((((2,), (30, 40, 50)),)))
                assert device.state.field(("colour", 2)).observed == (30, 40, 50)
            await device.link.release()
    finally:
        await device.link.release()


@LAMP
async def test_only_bare_master_on_enables_siblings(hass, setup_entry, lamp) -> None:
    lamp.mode = bytes.fromhex("14 01 0c 80")
    lamp.power = False
    lamp.parts = [False] * 3
    await setup_loaded(setup_entry, PRODUCT)
    main = "light.govee_h60b2"
    lamp.written.clear()
    assert (await call(hass, f"{main}_middle")).state == "on"
    assert hass.states.get(main).state == "on"
    assert all(hass.states.get(f"{main}_{head}").state == "off" for head in ("bottom", "top"))
    assert [packet[:4] for packet in lamp.written if packet[0] == 0x33] == [b"\x33\x36\x01\x01"]
    lamp.written.clear()
    await call(hass, main, rgb_color=[255, 0, 0])
    await call(hass, main, brightness=128)
    assert not any(packet.startswith(b"\x33\x01") for packet in lamp.written)
    await call(hass, main)
    assert any(packet.startswith(b"\x33\x01\x01") for packet in lamp.written)


@pytest.mark.parametrize(
    ("family", "style", "header"),
    [
        *((family, 0, f"0900 {family:02x} 32") for family in (0, 1, 2, 3, 5, 8, 9)),
        *((family, way, f"0a00 {family:02x} {way:02x} 32") for family in (4, 6, 7) for way in (13, 14)),
    ],
)
def test_palette_effects_carry_their_length_and_direction(family: int, style: int, header: str) -> None:
    content = {"kind": "palette", "family": family, "style": style, "speed": 50, "palette": [[1, 2, 3], [4, 5, 6]]}
    sent = frames(MODEL, compile_content(MODEL, content, diy_code=37).intent)
    [(_, envelope)] = uploads(sent)
    assert envelope[2:].rstrip(b"\x00") == bytes.fromhex(f"58 {header} 02 010203 040506")
    assert sent[-1][:5] == bytes.fromhex("33 05 0a 25 00")


def test_palette_effects_keep_their_own_limits() -> None:
    content = {"kind": "palette", "family": 0, "style": 0, "speed": 50, "palette": [[1, 2, 3]] * 2}
    for change in (
        {"speed": 0},
        {"palette": [[1, 2, 3]]},
        {"palette": [[1, 2, 3]] * 9},
        {"style": 13},
        {"family": 4},
    ):
        with pytest.raises(EffectError):
            compile_content(MODEL, content | change, diy_code=37)


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("14 01 0c 80", ("static", 3200)),
        ("15 00 ff ff", ("static", 0)),
        ("16 34 12 58", ("music", None)),
        ("0f 4b ff", ("music", 0x4B)),
        ("13 4b 63 00 01 ff", ("music", 0x4B)),
        ("0f 83 ff 00 01 ff", ("music", 0x83)),
        ("7b 34 12 58", UNKNOWN_MODE),
    ],
)
def test_colour_mode_readback(body: str, expected: tuple[str, int | None]) -> None:
    payload = bytes.fromhex("aa 05 " + body).ljust(19, b"\x00")
    reply = decode(MODEL, payload + bytes([xor_checksum(payload)]))
    assert isinstance(reply, Reply)
    assert reply.fields["mode"] == expected


@LAMP
async def test_external_music_cannot_confirm_onboard_rhythm(hass, lamp) -> None:
    lamp.power = True
    lamp.mode = bytes.fromhex("16 4b 00 63")
    lamp.ignore_writes = True
    device = heard(Device(hass, ADDRESS, PRODUCT))
    try:
        await device.refresh()
        assert not await device.submit(MusicIntent("rhythm", sensitivity=99))
        assert not device.state.field("mode").confirmed
    finally:
        await device.link.release()


@pytest.mark.parametrize("lamp", [_lamp("1.00.07", "3.05.00")], indirect=True)
async def test_music_survives_reconnect_and_restores_colour(hass, setup_entry, lamp, quick_reads) -> None:
    lamp.power = True
    entry = await setup_entry(PRODUCT.sku)
    entity = "light.govee_h60b2"
    await call(hass, entity, rgb_color=[128, 0, 255], brightness=153)
    for name, code in (("Bloom", 0x43), ("Rhythm", 0x4B), ("Stippling", 0x83), ("Colorful", 0x63), ("Luminous", 0x51)):
        state = await call(hass, entity, effect=name)
        assert state.attributes["effect"] == name and not state.attributes.get("assumed_state")
        lamp.mode = bytes([0x0F, code, 0x63, 0, 1, 0xFF])
        await entry.runtime_data.device.link.release()
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()
        state = hass.states.get(entity)
        assert entry.runtime_data.last_update_success and state.state == "on"
        assert state.attributes["effect"] == name and not state.attributes.get("assumed_state")
    assert not entry.runtime_data.device.unexpected.seen
    state = await call(hass, entity, effect="off")
    assert state.attributes["effect"] == "off"
    assert state.attributes["rgb_color"] == (128, 0, 255)
    assert state.attributes["brightness"] == 153


@pytest.mark.parametrize("lamp", ["H60B2"], indirect=True)
async def test_music_follows_lamp_on_setup_poll_and_reload(hass, setup_entry, lamp) -> None:
    lamp.power = True
    lamp.segments = [(100, (128, 0, 255))] * 3
    lamp.mode = bytes.fromhex("0f 4b 63 00 01 ff")
    entry = await setup_entry(PRODUCT.sku)
    entity = "light.govee_h60b2"
    assert hass.states.get(entity).attributes["effect"] == "Rhythm"
    await entry.runtime_data.device.link.release()
    lamp.mode = bytes.fromhex("0f 83 63 00 01 ff")
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(entity).attributes["effect"] == "Stippling"
    lamp.mode = bytes.fromhex("0f 63 63 00 01 ff")
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(entity).attributes["effect"] == "Colorful"
    state = await call(hass, entity, effect="off")
    assert state.attributes["effect"] == "off"
    assert state.attributes["rgb_color"] == (128, 0, 255)
    assert lamp.mode is None


@LAMP
async def test_indexed_first_and_last_head_and_master_switch(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, PRODUCT))
    lamp.mode = bytes.fromhex("14 01 0c 80")
    lamp.power = False
    lamp.parts = [False] * 3
    await device.refresh()
    for key, on, master in (
        ("bottom", True, True),
        ("top", True, True),
        ("bottom", False, True),
        ("top", False, False),
    ):
        assert await device.submit(PartPower(key, on))
        assert device.state.value("power") is master
        assert not device.state.field("power").pending
    for on in (True, False):
        assert await device.submit(Power(on))
        assert [device.state.value(("part", n)) for n in range(3)] == [on] * 3
        assert not any(device.state.field(("part", n)).pending for n in range(3))
    await device.link.release()


@LAMP
async def test_rejected_head_off_keeps_master_ack_over_older_observation(hass, lamp, monkeypatch) -> None:
    device = heard(Device(hass, ADDRESS, PRODUCT))
    lamp.mode = bytes.fromhex("14 01 0c 80")
    lamp.power = False
    lamp.parts = [False] * 3
    await device.refresh()
    assert await device.submit(Power(True))
    handle = lamp.handle

    def refuse_bottom(client, packet) -> None:
        if packet[:4] == b"\x33\x36\x00\x00":
            client.notify(frame(0x33, 0x36, 1))
        else:
            handle(client, packet)

    monkeypatch.setattr(lamp, "handle", refuse_bottom)
    with pytest.raises(RejectedError):
        await device.submit(PartPower("bottom", False))
    for key in ("middle", "top"):
        assert await device.submit(PartPower(key, False))
    assert device.state.value("power") is True
    assert device.state.value(("part", 0)) is True
    assert device.state.field(("part", 0)).observed is False
    await device.link.release()


@LAMP
@pytest.mark.parametrize("report_first", [True, False])
async def test_master_ack_sets_all_heads_until_a_later_report(hass, lamp, monkeypatch, report_first) -> None:
    device = heard(Device(hass, ADDRESS, PRODUCT))
    lamp.mode = bytes.fromhex("14 01 0c 80")
    await device.refresh()
    handle = lamp.handle

    def respond(client, packet) -> None:
        if packet[:2] != b"\x33\x01":
            handle(client, packet)
            return
        report = frame(0xEE, 0x30, 0, 3)
        if report_first:
            client.notify(report)
        handle(client, packet)
        if not report_first:
            client.notify(report)

    monkeypatch.setattr(lamp, "handle", respond)
    assert await device.submit(Power(True))
    assert [device.state.value(("part", n)) for n in range(3)] == [True, report_first, report_first]
    assert device.state.field(("part", 1)).observed is False
    await device.link.release()


@LAMP
@pytest.mark.parametrize(
    ("body", "onboard"),
    [("0f 4b 64 01 01", 0x4B), ("0f 63 64", 0x63), ("0f 83 64", 0x83), ("16 4b 00 ff", None)],
)
async def test_music_survives_reconnect(hass, lamp, body: str, onboard: int | None) -> None:
    lamp.mode = bytes.fromhex(body)
    device = heard(Device(hass, ADDRESS, PRODUCT))
    try:
        for _ in range(2):
            async with asyncio.timeout(5):
                await device.refresh()
            assert device.state.value("mode") == ("music", onboard)
            await device.link.release()
    finally:
        await device.link.release()


@LAMP
async def test_hardware_read_blocks_on_silence_not_on_empty(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, PRODUCT))
    lamp.mode = bytes.fromhex("14 01 0c 80")
    lamp.drop[Domain.hardware] = 1
    for payload, expected in ((b"\0", None), (b"\x02 1.02.03\0tail", "1.02.03"), (b"\x03\0", "1.02.03")):
        lamp.versions[Domain.hardware] = payload
        async with asyncio.timeout(12):
            await device.refresh()
        assert device.identity.hardware == expected
        assert device.state.value("power") is not None
        await device.link.release()
    assert [packet[:3] for packet in lamp.written[:4]] == [
        b"\xaa\x06\0",
        b"\xaa\x07\x03",
        b"\xaa\x07\x03",
        b"\xaa\x01\0",
    ]


def test_hopping_starts_without_a_base_colour() -> None:
    [(_, envelope)] = uploads(frames(MODEL, MusicIntent("hopping")))
    assert bytes.fromhex("01 01 01 19") in envelope
