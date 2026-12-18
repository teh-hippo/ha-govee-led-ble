import pytest

from custom_components.ha_govee_led_ble.models.h613b import MODEL as H613B
from custom_components.ha_govee_led_ble.models.h6138 import MODEL as H6138
from custom_components.ha_govee_led_ble.models.h6139 import MODEL as H6139
from custom_components.ha_govee_led_ble.models.vocab import Capability, Read, resolve
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents import Brightness, MusicIntent, PutBack, Scene, frames
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from tests.fake_lamp import ADDRESS, Speaks, frame

RED = (255, 0, 0)


def test_h613b_first_protocol_limits_scenes_before_firmware_upgrade() -> None:
    early = resolve(H613B, "1.02.99", "1.00.01", (10, 1))
    assert frames(early, Scene("candlelight")) == [frame(0x33, 5, 4, b"\x09\x00")]
    with pytest.raises(ValueError, match=r"(?i)scene"):
        frames(early, Scene("karst cave"))
    for firmware, pair in (("1.03.00", (10, 1)), ("1.02.99", (10, 2))):
        model = resolve(H613B, firmware, "1.00.01", pair)
        packets = frames(model, Scene("karst cave"))
        assert packets[0][0] == 0xA3
        assert packets[-1] == frame(0x33, 5, 4, b"\xfb\x03")
        reply = decode(model, frame(0xAA, 5, 4, b"\xfb\x03"))
        assert isinstance(reply, Reply) and reply.fields["mode"] == ("scene", 1019)


@pytest.mark.parametrize(
    ("fw", "pair", "key", "selector", "upload"),
    [
        ("1.02.99", None, "candlelight", 9, False),
        ("1.03.00", None, "karst cave", 1019, True),
        ("1.02.99", (10, 1), "karst cave", 1019, True),
        ("1.02.99", (10, 2), "karst cave", 1019, True),
    ],
)
def test_scene_start_and_mode_readback(fw, pair, key, selector, upload) -> None:
    model = resolve(H6138, fw, "1.00.01", pair)
    packets = frames(model, Scene(key))
    payload = selector.to_bytes(2, "little")
    assert packets[-1] == frame(0x33, 5, 4, payload)
    uploads = [p for p in packets if p[0] == 0xA3]
    assert bool(uploads) is upload
    assert model.confirm[Capability.SCENE] is Read.COLOUR_MODE
    observed = decode(model, frame(0xAA, 5, 4, payload))
    assert isinstance(observed, Reply) and observed.fields["mode"] == ("scene", selector)


@pytest.mark.parametrize("pair", [1, 2])
@pytest.mark.parametrize(
    "lamp",
    [
        Speaks(model, f"GBK_{model.sku}_EEFF", b"1.02.99", b"1.00.01", "segments", 1, whole_colour=True)
        for model in (H6138, H6139)
    ],
    indirect=True,
)
async def test_fresh_truncated_record_cannot_issue_an_original_controller_write(hass, lamp, pair) -> None:
    device = Device(hass, ADDRESS, lamp.speaks.model)
    try:
        device.advertisement({0x8803: b"\xec"}, lamp.speaks.name)
        with pytest.raises(ValueError, match="protocol ID"):
            await device.submit(Brightness(50))
        assert not any(packet[0] == 0x33 for packet in lamp.written)
        device.advertisement({0x8803: bytes((0xEC, 0, 10, pair))}, lamp.speaks.name)
        device.advertisement({}, lamp.speaks.name)
        assert device.identity.protocol_id == (10, pair)
        assert await device.submit(Brightness(50))
        assert [p for p in lamp.written if p[0] == 0x33] == [frame(0x33, 4, b"\x32")]
    finally:
        await device.release()


@pytest.mark.parametrize(
    "lamp", [Speaks(H6138, "ihoment_H6138_EEFF", b"1.02.99", b"1.00.00", "segments", 1, early=True)], indirect=True
)
@pytest.mark.parametrize(
    ("observed", "expected"),
    [("03 02 25 12 34 56", "03 01 25 12 34 56"), ("03 00 2a 12 34 56", "03 00 2a")],
    ids=["fixed", "auto"],
)
async def test_h6138_put_back_restores_observed_music_without_power(
    hass, lamp, observed, expected, monkeypatch
) -> None:
    device = Device(hass, ADDRESS, H6138)
    device.advertisement({}, lamp.speaks.name)
    device.commands.saved = lambda _: MusicIntent("dynamic", sensitivity=88, colour=RED)
    lamp.mode = bytes.fromhex(observed)
    try:
        await device.refresh()
        snapshot = device.snapshot()
        assert snapshot is not None
        lamp.mode = bytes.fromhex("02 12 34 56 00")
        await device.refresh()
        lamp.written.clear()
        apply = lamp.apply_command

        def apply_single_music(command, data):
            if data.startswith(bytes.fromhex("33 05 03")):
                lamp.mode = data[2:-1]
            else:
                apply(command, data)

        monkeypatch.setattr(lamp, "apply_command", apply_single_music)
        assert await device.submit(PutBack(snapshot))
        assert [packet for packet in lamp.written if packet[0] == 0x33] == [frame(0x33, 0x05, bytes.fromhex(expected))]
    finally:
        await device.release()
