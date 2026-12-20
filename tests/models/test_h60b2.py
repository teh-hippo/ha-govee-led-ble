import asyncio

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.models.h60b2 import MODEL
from custom_components.ha_govee_led_ble.protocol.transport import xor_checksum
from custom_components.ha_govee_led_ble.runtime.commands import RejectedError
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents import PartPower, Power, frames
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from tests.conftest import call, setup_loaded
from tests.fake_lamp import ADDRESS, Domain, Speaks, frame

LAMP = pytest.mark.parametrize(
    "lamp", [Speaks(MODEL, "synthetic", b"1.00.00", b"1.00.00", "segments", 3)], indirect=True
)


@LAMP
async def test_only_bare_master_on_enables_siblings(hass, setup_entry, lamp) -> None:
    lamp.mode = bytes.fromhex("14 01 0c 80")
    lamp.parts = [False] * 3
    await setup_loaded(setup_entry, MODEL)
    main = "light.govee_h60b2"
    await call(hass, f"{main}_middle")
    lamp.written.clear()
    await call(hass, main, rgb_color=[255, 0, 0])
    await call(hass, main, brightness=128)
    assert not any(packet.startswith(b"\x33\x01") for packet in lamp.written)
    await call(hass, main)
    assert any(packet.startswith(b"\x33\x01\x01") for packet in lamp.written)


def test_sized_palette_activates_the_selected_destination() -> None:
    content = {"kind": "sized_palette", "family": 0, "variant": 0, "speed": 50, "palette": [[255, 0, 0], [0, 0, 255]]}
    sent = frames(MODEL, compile_content(MODEL, content, diy_code=37).intent)
    assert sent[0][4] == 0x58
    assert sent[-1][:5] == bytes.fromhex("33 05 0a 25 00")


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("14 01 0c 80", ("static", 3200)),
        ("15 00 ff ff", ("static", 0)),
        ("16 34 12 58", ("music", 0x1234)),
        ("13 34 12 58", None),
    ],
)
def test_colour_mode_readback(body: str, expected: tuple[str, int] | None) -> None:
    payload = bytes.fromhex("aa 05 " + body).ljust(19, b"\x00")
    reply = decode(MODEL, payload + bytes([xor_checksum(payload)]))
    if expected is None:
        assert reply is None
    else:
        assert isinstance(reply, Reply)
        assert reply.fields["mode"] == expected


@LAMP
async def test_indexed_first_and_last_head_and_master_switch(hass, lamp) -> None:
    device = Device(hass, ADDRESS, MODEL)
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
    for on in (True, False):
        assert await device.submit(Power(on))
        assert [device.state.value(("part", n)) for n in range(3)] == [on] * 3
    await device.release()


@LAMP
async def test_rejected_head_off_keeps_master_ack_over_older_observation(hass, lamp, monkeypatch) -> None:
    device = Device(hass, ADDRESS, MODEL)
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
    await device.release()


@LAMP
@pytest.mark.parametrize("report_first", [True, False])
async def test_master_ack_sets_all_heads_until_a_later_report(hass, lamp, monkeypatch, report_first) -> None:
    device = Device(hass, ADDRESS, MODEL)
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
    await device.release()


@LAMP
@pytest.mark.parametrize("body", ["0f 4b 64 01 01", "0f 63 64", "0f 83 64", "16 4b 00 ff"])
async def test_music_survives_reconnect(hass, lamp, body: str) -> None:
    lamp.mode = bytes.fromhex(body)
    for _ in range(2):
        device = Device(hass, ADDRESS, MODEL)
        async with asyncio.timeout(5):
            await device.refresh()
        assert device.state.value("mode") == ("music", lamp.mode[1])
        await device.release()


@LAMP
async def test_hardware_read_blocks_on_silence_not_on_empty(hass, lamp) -> None:
    device = Device(hass, ADDRESS, MODEL)
    lamp.mode = bytes.fromhex("14 01 0c 80")
    lamp.drop[Domain.hardware] = 1
    for payload, expected in ((b"\0", None), (b"\x02 1.02.03\0tail", "1.02.03"), (b"\x03\0", "1.02.03")):
        lamp.versions[Domain.hardware] = payload
        async with asyncio.timeout(12):
            await device.refresh()
        assert device.identity.hardware == expected
        assert device.state.value("power") is not None
        await device.release()
    assert [packet[:3] for packet in lamp.written[:4]] == [
        b"\xaa\x06\0",
        b"\xaa\x07\x03",
        b"\xaa\x07\x03",
        b"\xaa\x01\0",
    ]
