import pytest

from custom_components.ha_govee_led_ble.models.capabilities import Capability
from custom_components.ha_govee_led_ble.models.product import Product, Resolved
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.status import Read
from custom_components.ha_govee_led_ble.protocol.advertisement import ProtocolId
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.identity import Identity
from custom_components.ha_govee_led_ble.runtime.intents import Brightness, Colour, Scene, frames
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from tests.fake_lamp import ADDRESS, Speaks, frame, heard
from tests.identified import before_write_interval, protocol_ids, resolve_for

RED = (255, 0, 0)
H6138 = MODELS["H6138"]
H6139 = MODELS["H6139"]


@pytest.mark.parametrize("sku", ["H613B", "H613C", "H613D", "H613E"])
def test_first_protocol_selects_scenes_by_code_before_firmware_upgrade(sku: str) -> None:
    declared = MODELS[sku]
    below_1_03_00 = resolve_for(declared, firmware="1.02.99", hardware="1.00.01", protocol="10/1")
    reserved = resolve_for(declared, firmware="1.02.99", hardware="1.00.01", protocol="65535/255")
    for name, code in (("sunrise", 0), ("sunset", 1)):
        assert frames(below_1_03_00, Scene(name)) == [frame(0x33, 5, 4, code, 0)]
        with pytest.raises(ValueError, match=r"(?i)scene"):
            frames(reserved, Scene(name))
    assert frames(below_1_03_00, Scene("candlelight")) == [frame(0x33, 5, 4, b"\x09\x00")]
    assert frames(below_1_03_00, Scene("karst cave")) == [frame(0x33, 5, 4, b"\xfb\x03")]
    for firmware, pair in (("1.03.00", "10/1"), ("1.02.99", "10/2")):
        model = resolve_for(declared, firmware=firmware, hardware="1.00.01", protocol=pair)
        packets = frames(model, Scene("karst cave"))
        assert packets[0][0] == 0xA3
        assert packets[-1] == frame(0x33, 5, 4, b"\xfb\x03")
        reply = decode(model, frame(0xAA, 5, 4, b"\xfb\x03"))
        assert isinstance(reply, Reply) and reply.fields["mode"] == ("scene", 1019)


# Each lamp's route that sends a scene by code, and whether hardware 1.x takes it from the whole library.
_SCENES_BY_CODE = (
    *((sku, "10/1", "1.02.99", True) for sku in ("H613B", "H613C", "H613D", "H613E", "H6179")),
    ("H6181", "10/1", "1.02.99", False),
    ("H6181", None, "1.02.99", False),
    ("H6181", None, "3.00.00", False),
    ("H6182", "2/1", "1.02.99", False),
    ("H6182", None, "1.02.99", False),
    ("H6182", None, "3.00.00", False),
    ("H6195", "2/1", "1.02.99", True),
)


@pytest.mark.parametrize(("sku", "pair", "firmware", "library_on_1x"), _SCENES_BY_CODE)
@pytest.mark.parametrize("hardware", ["1.00.00", "1.99.99", "2.00.99", "2.01.00", "2.01.99", "2.02.00", "3.00.00"])
def test_a_scene_sent_by_code_from_the_library_waits_by_hardware(
    sku: str, pair: str | None, firmware: str, library_on_1x: bool, hardware: str
) -> None:
    model = resolve_for(MODELS[sku], firmware=firmware, hardware=hardware, protocol=pair)
    scene = Scene("candlelight")
    assert frames(model, scene) == [frame(0x33, 5, 4, b"\x09\x00")]
    waits = hardware.startswith("2.01.") or (library_on_1x and hardware.startswith("1."))
    assert before_write_interval(model, scene) == (0.12 if waits else 0.0)


@pytest.mark.parametrize(("sku", "pair"), [("H6179", "1/1"), ("H6195", "1/1")])
@pytest.mark.parametrize("hardware", ["1.00.00", "2.01.00"])
def test_a_short_fixed_scene_list_never_waits(sku: str, pair: str, hardware: str) -> None:
    model = resolve_for(MODELS[sku], firmware="1.02.99", hardware=hardware, protocol=pair)
    assert before_write_interval(model, Scene("candlelight")) == 0.0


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
    model = resolve_for(H6138, firmware=fw, hardware="1.00.01", protocol=pair)
    packets = frames(model, Scene(key))
    payload = selector.to_bytes(2, "little")
    assert packets[-1] == frame(0x33, 5, 4, payload)
    uploads = [p for p in packets if p[0] == 0xA3]
    assert bool(uploads) is upload
    assert model.evidence(Capability.SCENE) == Read.COLOUR_MODE
    observed = decode(model, frame(0xAA, 5, 4, payload))
    assert isinstance(observed, Reply) and observed.fields["mode"] == ("scene", selector)


@pytest.mark.parametrize("sku", ["H6138", "H6139", "H613B", "H613C", "H613D", "H613E", "H6159"])
@pytest.mark.parametrize(
    ("fw", "hw", "listed", "gap"),
    [
        ("1.07.00", "1.00.01", False, 0.3),
        ("1.06.99", "1.00.01", False, 0.0),
        ("1.07.00", "2.01.00", False, 0.0),
        ("2.04.00", "1.00.01", True, 0.0),
        ("2.04.00", "2.01.00", True, 0.0),
    ],
)
def test_music_waits_before_each_write_only_with_uploaded_effects_on_hardware_1x(sku, fw, hw, listed, gap) -> None:
    model = MODELS[sku]
    pair = model.protocols[0] if listed else None if model.name_chosen else model.protocols[-1]
    resolved = resolve_for(model, firmware=fw, hardware=hw, protocol=pair)
    assert resolved.music_spec is not None
    assert resolved.music_spec.before_write_interval == gap


@pytest.mark.parametrize("pair", [1, 2])
@pytest.mark.parametrize(
    "lamp",
    [
        Speaks(resolve_for(model), f"GBK_{model.sku}_EEFF", b"1.02.99", b"1.00.01", "segments", 1, whole_colour=True)
        for model in (H6138, H6139)
    ],
    indirect=True,
)
async def test_fresh_truncated_record_cannot_issue_a_name_chosen_controller_write(hass, lamp, pair) -> None:
    device = heard(Device(hass, ADDRESS, lamp.speaks.model.product))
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
        await device.link.release()


def _observed(model: Product, pair: ProtocolId) -> Resolved:
    identity = Identity(model)
    identity.update({"firmware": "1.07.00", "hardware": "1.00.00"})
    identity.observe(pair, f"GBK_{model.sku}_EEFF")
    return identity.current


@pytest.mark.parametrize("model", [H6138, H6139], ids=lambda model: model.sku)
@pytest.mark.parametrize("pair", [ProtocolId(1, 1), ProtocolId(10, 0), ProtocolId(11, 0), ProtocolId(9, 5)])
def test_a_type_or_code_below_10_1_runs_the_name_chosen_controller(model, pair) -> None:
    assert protocol_ids(model) == {ProtocolId(10, 1), ProtocolId(10, 2)}
    resolved = _observed(model, pair)
    assert resolved == resolve_for(model, firmware="1.07.00", hardware="1.00.00")
    assert frames(resolved, Colour(RED))[-1][:6] == bytes([0x33, 5, 0x02, 0xFF, 0x00, 0x00])
    reply = decode(resolved, frame(0xAA, 5, 0x02, 0xFF, 0x00, 0x00, 0x00, 0xFF, 0x8D, 0x0B))
    assert isinstance(reply, Reply) and reply.fields[("colour", 1)] == RED
    later = _observed(model, ProtocolId(10, 1))
    assert frames(later, Colour(RED))[-1][:3] == bytes([0x33, 5, 0x0D])


@pytest.mark.parametrize("model", [H6138, H6139], ids=lambda model: model.sku)
@pytest.mark.parametrize("pair", [ProtocolId(10, 3), ProtocolId(11, 1)])
def test_an_unlisted_type_ten_id_is_refused(model, pair) -> None:
    identity = Identity(model)
    identity.update({"firmware": "1.07.00", "hardware": "1.00.00"})
    identity.observe(pair, f"GBK_{model.sku}_EEFF")
    assert identity.missing == ["unsupported protocol ID"]
