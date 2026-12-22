from dataclasses import replace

import pytest
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant.components.diagnostics import get_diagnostics_for_config_entry

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.models.h6138 import MODEL as H6138
from custom_components.ha_govee_led_ble.models.h6139 import MODEL as H6139
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import Capability, ProtocolId, Read, resolve
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents import Brightness, Colour, MusicIntent, PutBack, Scene, frames
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from tests.fake_lamp import ADDRESS, Speaks, frame, lamp_for

RED = (255, 0, 0)


@pytest.mark.parametrize("sku", ["H613B", "H613C", "H613D", "H613E"])
def test_first_protocol_limits_scenes_before_firmware_upgrade(sku: str) -> None:
    declared = MODELS[sku]
    early = resolve(declared, "1.02.99", "1.00.01", (10, 1))
    original = resolve(declared, "1.02.99", "1.00.01", (65535, 255))
    for name, code in (("sunrise", 0), ("sunset", 1)):
        assert frames(early, Scene(name)) == [frame(0x33, 5, 4, code, 0)]
        with pytest.raises(ValueError, match=r"(?i)scene"):
            frames(original, Scene(name))
    assert frames(early, Scene("candlelight")) == [frame(0x33, 5, 4, b"\x09\x00")]
    with pytest.raises(ValueError, match=r"(?i)scene"):
        frames(early, Scene("karst cave"))
    for firmware, pair in (("1.03.00", (10, 1)), ("1.02.99", (10, 2))):
        model = resolve(declared, firmware, "1.00.01", pair)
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


@pytest.mark.parametrize("model", [H6138, H6139], ids=lambda model: model.sku)
@pytest.mark.parametrize("pair", [ProtocolId(1, 1), ProtocolId(10, 0), ProtocolId(11, 0), ProtocolId(9, 5)])
def test_a_type_or_code_below_10_1_runs_the_original_controller(model, pair) -> None:
    assert model.protocol_ids == {ProtocolId(10, 1), ProtocolId(10, 2)}
    resolved = resolve(model, "1.07.00", "1.00.00", pair)
    assert resolved == resolve(model, "1.07.00", "1.00.00", None)
    assert frames(resolved, Colour(RED))[-1][:6] == bytes([0x33, 5, 0x02, 0xFF, 0x00, 0x00])
    reply = decode(resolved, frame(0xAA, 5, 0x02, 0xFF, 0x00, 0x00, 0x00, 0xFF, 0x8D, 0x0B))
    assert isinstance(reply, Reply) and reply.fields[("colour", 1)] == RED
    later = resolve(model, "1.07.00", "1.00.00", ProtocolId(10, 1))
    assert frames(later, Colour(RED))[-1][:3] == bytes([0x33, 5, 0x0D])


@pytest.mark.parametrize("model", [H6138, H6139], ids=lambda model: model.sku)
@pytest.mark.parametrize("pair", [ProtocolId(10, 3), ProtocolId(11, 1)])
def test_an_id_above_10_2_follows_the_newest_listed_rules(model, pair) -> None:
    assert resolve(model, "1.07.00", "1.00.00", pair) == resolve(model, "1.07.00", "1.00.00", ProtocolId(10, 2))


def _advertising(sku: str, pair: tuple[int, int]) -> Speaks:
    return replace(lamp_for(sku), name=f"GBK_{sku}_EEFF", advertised={0x8803: bytes([0xEC, 0, *pair])})


@pytest.mark.parametrize(
    ("lamp", "unlisted"),
    [
        (_advertising(sku, pair), unlisted)
        for sku in ("H6138", "H6139")
        for pair, unlisted in (((1, 1), False), ((10, 0), False), ((10, 3), True))
    ],
    indirect=["lamp"],
)
async def test_only_an_id_above_the_listed_ones_raises_the_unlisted_repair(
    hass, hass_client, lamp, setup_entry, unlisted
) -> None:
    sku = lamp.speaks.model.sku
    entry = await setup_entry(sku, data={"model": sku})
    coordinator = (await get_diagnostics_for_config_entry(hass, hass_client, entry))["coordinator"]
    assert coordinator["unlisted_protocol_id"] is unlisted
    issue = ir.async_get(hass).async_get_issue(DOMAIN, f"unlisted_protocol_id_{entry.entry_id}")
    assert (issue is not None) is unlisted
