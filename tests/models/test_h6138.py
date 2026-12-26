from dataclasses import replace

import pytest
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant.components.diagnostics import get_diagnostics_for_config_entry

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.models.capabilities import Capability
from custom_components.ha_govee_led_ble.models.product import Product, Resolved
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.status import Read
from custom_components.ha_govee_led_ble.protocol.advertisement import ProtocolId
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.identity import Identity
from custom_components.ha_govee_led_ble.runtime.intents import Brightness, Colour, Scene, frames
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from tests.fake_lamp import ADDRESS, Speaks, frame, lamp_for

RED = (255, 0, 0)
H6138 = MODELS["H6138"]
H6139 = MODELS["H6139"]


@pytest.mark.parametrize("sku", ["H613B", "H613C", "H613D", "H613E"])
def test_first_protocol_limits_scenes_before_firmware_upgrade(sku: str) -> None:
    declared = MODELS[sku]
    early = declared.resolve(firmware="1.02.99", hardware="1.00.01", protocol="10/1", advertised=True)
    original = declared.resolve(firmware="1.02.99", hardware="1.00.01", protocol="65535/255", advertised=True)
    for name, code in (("sunrise", 0), ("sunset", 1)):
        assert frames(early, Scene(name)) == [frame(0x33, 5, 4, code, 0)]
        with pytest.raises(ValueError, match=r"(?i)scene"):
            frames(original, Scene(name))
    assert frames(early, Scene("candlelight")) == [frame(0x33, 5, 4, b"\x09\x00")]
    with pytest.raises(ValueError, match=r"(?i)scene"):
        frames(early, Scene("karst cave"))
    for firmware, pair in (("1.03.00", "10/1"), ("1.02.99", "10/2")):
        model = declared.resolve(firmware=firmware, hardware="1.00.01", protocol=pair, advertised=True)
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
        ("1.02.99", "10/1", "karst cave", 1019, True),
        ("1.02.99", "10/2", "karst cave", 1019, True),
    ],
)
def test_scene_start_and_mode_readback(fw, pair, key, selector, upload) -> None:
    model = H6138.resolve(firmware=fw, hardware="1.00.01", protocol=pair, advertised=pair is not None)
    packets = frames(model, Scene(key))
    payload = selector.to_bytes(2, "little")
    assert packets[-1] == frame(0x33, 5, 4, payload)
    uploads = [p for p in packets if p[0] == 0xA3]
    assert bool(uploads) is upload
    assert model.evidence(Capability.SCENE) == Read.COLOUR_MODE
    observed = decode(model, frame(0xAA, 5, 4, payload))
    assert isinstance(observed, Reply) and observed.fields["mode"] == ("scene", selector)


@pytest.mark.parametrize("pair", [1, 2])
@pytest.mark.parametrize(
    "lamp",
    [
        Speaks(model.resolve(), f"GBK_{model.sku}_EEFF", b"1.02.99", b"1.00.01", "segments", 1, whole_colour=True)
        for model in (H6138, H6139)
    ],
    indirect=True,
)
async def test_fresh_truncated_record_cannot_issue_an_original_controller_write(hass, lamp, pair) -> None:
    device = Device(hass, ADDRESS, lamp.speaks.model.product)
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


def _observed(model: Product, pair: ProtocolId) -> Resolved:
    identity = Identity(model)
    identity.update({"firmware": "1.07.00", "hardware": "1.00.00"})
    identity.observe_advertisement(frozenset({pair}), f"GBK_{model.sku}_EEFF")
    return identity.current


@pytest.mark.parametrize("model", [H6138, H6139], ids=lambda model: model.sku)
@pytest.mark.parametrize("pair", [ProtocolId(1, 1), ProtocolId(10, 0), ProtocolId(11, 0), ProtocolId(9, 5)])
def test_a_type_or_code_below_10_1_runs_the_original_controller(model, pair) -> None:
    assert model.identity.protocol_ids == {ProtocolId(10, 1), ProtocolId(10, 2)}
    resolved = _observed(model, pair)
    assert resolved == model.resolve(firmware="1.07.00", hardware="1.00.00")
    assert frames(resolved, Colour(RED))[-1][:6] == bytes([0x33, 5, 0x02, 0xFF, 0x00, 0x00])
    reply = decode(resolved, frame(0xAA, 5, 0x02, 0xFF, 0x00, 0x00, 0x00, 0xFF, 0x8D, 0x0B))
    assert isinstance(reply, Reply) and reply.fields[("colour", 1)] == RED
    later = _observed(model, ProtocolId(10, 1))
    assert frames(later, Colour(RED))[-1][:3] == bytes([0x33, 5, 0x0D])


@pytest.mark.parametrize("model", [H6138, H6139], ids=lambda model: model.sku)
@pytest.mark.parametrize("pair", [ProtocolId(10, 3), ProtocolId(11, 1)])
def test_an_id_above_10_2_follows_the_newest_listed_rules(model, pair) -> None:
    assert _observed(model, pair) == _observed(model, ProtocolId(10, 2))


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
