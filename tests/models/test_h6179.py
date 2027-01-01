from dataclasses import replace

import pytest
from homeassistant.components import bluetooth
from homeassistant.data_entry_flow import FlowResultType

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.models.identity import AwaitAdvertisement, ProtocolRules
from custom_components.ha_govee_led_ble.models.product import Resolved
from custom_components.ha_govee_led_ble.models.put_back import BRIGHTNESS_NUMBER
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import Control
from custom_components.ha_govee_led_ble.protocol.advertisement import ProtocolId
from custom_components.ha_govee_led_ble.protocol.transport import xor_checksum
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.identity import Identity, IdentityUnresolvedError
from custom_components.ha_govee_led_ble.runtime.intents import (
    Brightness,
    ColourTemp,
    MusicIntent,
    Scene,
    frames,
)
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from tests.fake_lamp import ADDRESS, heard, lamp_for
from tests.frames import frame
from tests.identified import resolve_for

MODEL = MODELS["H6179"]


def _lamp(
    name: str, protocol: tuple[int, int] | None = (10, 1), firmware: str = "1.03.00", hardware: str = "1.00.03"
) -> Resolved:
    identity = Identity(MODEL)
    identity.observe(protocol and ProtocolId(*protocol), f"{name}H6179_1234")
    identity.settle()
    identity.update({"firmware": firmware, "hardware": hardware})
    assert not identity.missing
    return identity.current


@pytest.mark.parametrize("lamp", [lamp_for("H6179")], indirect=True)
@pytest.mark.parametrize(
    ("prefix", "pair"), [("GBK", (2, 1)), ("GBK", (1, 1)), ("ihoment", (9, 1)), ("Govee", (10, 1))]
)
async def test_setup_refuses_wrong_route(hass, lamp, prefix, pair) -> None:
    data = {0x8803: bytes((0xEC, 0, *pair))}
    info = bluetooth.BluetoothServiceInfo(f"{prefix}_H6179_ABCD", ADDRESS, -60, data, {}, [], "local")
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "bluetooth"}, data=info)
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "unsupported_protocol_id")
    assert not lamp.clients


@pytest.mark.parametrize("lamp", [replace(lamp_for("H6179"), advertised={})], indirect=True)
async def test_versions_alone_cannot_authorise_a_command(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, MODEL))
    try:
        device.identity.update({"firmware": "1.03.00", "hardware": "1.00.03"})
        device.advertisement({}, lamp.speaks.name)
        device.identity.settle()
        with pytest.raises(IdentityUnresolvedError, match="missing protocol ID"):
            await device.submit(Brightness(50))
        with pytest.raises(IdentityUnresolvedError):
            await device.refresh()
        assert not lamp.clients
        assert not lamp.written
        device.advertisement({0x8803: bytes.fromhex("ec000a01")}, lamp.speaks.name)
        assert await device.submit(Brightness(50))
    finally:
        await device.link.release()


def _frame(payload: str) -> bytes:
    data = bytes.fromhex(payload).ljust(19, b"\x00")
    return data + bytes((xor_checksum(data),))


@pytest.mark.parametrize("lamp", ["H6179"], indirect=True)
@pytest.mark.parametrize(("pair", "code", "detail"), [((10, 1), 0, "01 12 34 56"), ((10, 2), 1, "00")])
def test_advertised_music_reports_latest_inline_settings(listening_device, pair, code, detail) -> None:
    device, notify = listening_device
    device.identity.observe(pair, "GBK_H6179_EEFF")
    device.identity.update({"firmware": "2.04.00", "hardware": "2.01.00"})
    notify(_frame("aa 05 13 00 07 00 01 98 76 54"))
    body = f"05 13 {code:02x} 25 00 {detail}"
    notify(_frame(f"aa {body}"))
    assert device.state.reported("mode") == ("music", code)
    observation = device.state.inline_music
    assert observation is not None and observation.sensitivity == 37
    notify(_frame("aa 05 13 00 ff 00 00"))
    observed = device.state.inline_music
    assert observed is not None and observed.sensitivity == 255 and observed.colour is None
    notify(_frame("aa 05 13 30 20"))
    assert device.state.reported("mode") == ("music", 0x30)
    observed = device.state.inline_music
    assert observed is not None and observed.sensitivity == 32 and not observed.complete
    notify(_frame("aa 05 0e 01 20 00"))
    assert device.state.reported("mode") == ("music", 1)
    observed = device.state.inline_music
    assert observed is not None and observed.sensitivity == 32 and observed.colour is None


@pytest.mark.parametrize(("level", "expected"), [(98, 98), (100, 99), (255, 99)])
def test_protocol_1_1_music_caps_reported_sensitivity(level: int, expected: int) -> None:
    reply = decode(_lamp("ihoment_", (1, 1)), _frame(f"aa 05 0e 01 {level:02x} 01 12 34 56"))
    assert isinstance(reply, Reply) and reply.inline_music is not None
    assert reply.inline_music.sensitivity == expected
    assert reply.inline_music.colour == (0x12, 0x34, 0x56)


@pytest.mark.parametrize(
    "name", ["ihoment_H6179_ABCD", "Govee_H6179_ABCD", "Minger_H6179_ABCD", "GVH6179_ABCD", "GVH6179ABCD", "GV6179ABCD"]
)
def test_each_advertisement_reselects_the_rules(name: str) -> None:
    identity = Identity(MODEL)
    identity.advertisement({}, name)
    with pytest.raises(IdentityUnresolvedError, match=r"protocol ID \(from its advertisement\)"):
        _ = identity.current
    identity.settle()
    with pytest.raises(IdentityUnresolvedError, match="missing protocol ID"):
        _ = identity.current
    identity.advertisement({0x8803: bytes.fromhex("ec000101")}, name)
    assert identity.decision == ProtocolRules(ProtocolId(1, 1), "1/1")
    identity.advertisement({0x8803: bytes.fromhex("ec000a02")}, name)
    with pytest.raises(IdentityUnresolvedError, match="unsupported protocol ID"):
        _ = identity.current
    identity.advertisement({}, "GBK_H6179_ABCD")
    assert isinstance(identity.decision, AwaitAdvertisement)
    identity.advertisement({0x8803: bytes.fromhex("ec000a02")}, "GBK_H6179_ABCD")
    assert identity.decision == ProtocolRules(ProtocolId(10, 2), "10/2")
    identity.advertisement({0x8803: bytes.fromhex("ec000101")}, "GBK_H6179_ABCD")
    with pytest.raises(IdentityUnresolvedError, match="unsupported protocol ID"):
        _ = identity.current


@pytest.mark.parametrize(("name", "protocol"), [("ihoment_", (1, 1)), ("GBK_", (10, 1)), ("GBK_", (10, 2))])
def test_picker_supplies_the_kelvin_tint_on_both_controllers(name: str, protocol: tuple[int, int]) -> None:
    assert frames(_lamp(name, protocol), ColourTemp(5500)) == [_frame("33050dffeede157cffeede")]


@pytest.mark.parametrize(
    ("name", "protocol", "brightness", "music"),
    [("ihoment_", (1, 1), "330488", "33050e0132"), ("GBK_", (10, 1), "330432", "3305130132")],
)
def test_brightness_scale_and_music_selector_follow_the_controller(
    name: str, protocol: tuple[int, int], brightness: str, music: str
) -> None:
    model = _lamp(name, protocol)
    assert frames(model, Brightness(50)) == [_frame(brightness)]
    assert frames(model, MusicIntent("soft", 50)) == [_frame(music)]


@pytest.mark.parametrize(
    ("name", "protocol", "firmware", "plain", "upload"),
    [
        ("ihoment_", (1, 1), "1.03.00", False, False),
        ("GBK_", (10, 1), "1.02.99", True, False),
        ("GBK_", (10, 1), "1.03.00", True, True),
        ("GBK_", (10, 2), "1.02.99", True, True),
    ],
)
def test_scene_list_and_catalogue_gates_follow_protocol_and_firmware(
    name: str, protocol: tuple[int, int], firmware: str, plain: bool, upload: bool
) -> None:
    model = _lamp(name, protocol, firmware)
    assert frames(model, Scene("breathe")) == [_frame("3305040a00")]
    if plain:
        assert frames(model, Scene("sunrise")) == [_frame("3305040000")]
    else:
        with pytest.raises(ValueError, match="scene"):
            frames(model, Scene("sunrise"))
    if upload:
        assert frames(model, Scene("dusk")) == [
            bytes.fromhex("a3000102018301ffc8ff280002ff0000ff7f00be"),
            _frame("a3ff"),
            _frame("3305047b00"),
        ]
    elif plain and protocol == (10, 1):
        assert frames(model, Scene("dusk")) == [_frame("3305047b00")]
    else:
        with pytest.raises(ValueError, match="scene"):
            frames(model, Scene("dusk"))


@pytest.mark.parametrize(
    ("name", "protocol", "limit"), [("ihoment_", (1, 1), True), ("GBK_", (10, 1), False), ("GBK_", (10, 2), False)]
)
def test_current_limit_belongs_to_protocol_1_1(name: str, protocol: tuple[int, int], limit: bool) -> None:
    assert (Control.CURRENT_LIMIT in _lamp(name, protocol).controls) is limit


@pytest.mark.parametrize(
    ("firmware", "hardware", "palette"),
    [
        ("2.03.99", "2.01.00", False),
        ("2.04.00", "2.01.00", True),
        ("2.04.00", "2.02.00", False),
        ("2.04.00", "3.00.00", True),
        ("2.04.00", "3.03.99", True),
        ("2.04.00", "3.04.00", False),
        ("2.04.00", "3.05.00", True),
        ("2.04.00", "4.00.00", False),
    ],
)
def test_palette_music_needs_the_qualifying_firmware_and_board_on_the_advertised_controller(
    firmware: str, hardware: str, palette: bool
) -> None:
    music = _lamp("GBK_", (10, 2), firmware, hardware).music
    assert music is not None
    slugs = {mode.slug for mode in music.modes}
    assert slugs == ({"dynamic", "soft", "bloom", "shiny"} if palette else {"dynamic", "soft"})


def test_protocol_1_1_never_offers_palette_music() -> None:
    music = _lamp("ihoment_", (1, 1), "2.04.00", "2.01.00").music
    assert music is not None
    assert {mode.slug for mode in music.modes} == {"dynamic", "soft"}


def test_advertised_brightness_report_is_a_percentage() -> None:
    assert decode(_lamp("GBK_", (10, 1)), _frame("aa043200")) == Reply(
        ("brightness", 0), {"brightness": 50, BRIGHTNESS_NUMBER: 50}
    )


@pytest.mark.parametrize(
    ("name", "protocol", "protocol_1_1"),
    [("ihoment_", (1, 1), True), ("Govee_", (1, 1), True), ("GBK_", (10, 1), False), ("GBK_", (10, 2), False)],
)
@pytest.mark.parametrize("combined", [False, True])
def test_saved_palette_upload_and_activation_follow_the_controller(
    name: str, protocol: tuple[int, int] | None, protocol_1_1: bool, combined: bool
) -> None:
    model = _lamp(name, protocol)
    family = {"family": 0, "style": 0}
    shape = (
        {"kind": "palette_combined", "effects": [family, {"family": 1, "style": 0}]}
        if combined
        else {"kind": "palette", **family}
    )
    palette = [[18, 52, 86], [171, 137, 205], [101, 67, 33]] if combined else [[18, 52, 86]]
    content = {**shape, "speed": 37, "palette": palette}
    sent = frames(model, compile_content(model, content, diy_code=7).intent)
    if protocol_1_1:
        upload = (
            ["a1020002", "a10201feff002509123456ab89cd6543210400", "a10202000100"]
            if combined
            else ["a1020001", "a10201fe00002503123456"]
        )
        upload.append("a102ff")
    else:
        upload = (
            ["a300010204ff002509123456ab89cd65432104", "a3ff00000100"]
            if combined
            else ["a30001020400002503123456", "a3ff"]
        )
    assert sent == [_frame(payload) for payload in [*upload, "33050a0700"]]


@pytest.mark.parametrize(("code", "sensitivity"), [(0, 99), (1, 99), (2, None)])
def test_music_replies_cap_sensitivity_and_leave_other_effects_undescribed(code: int, sensitivity: int | None) -> None:
    reply = decode(resolve_for(MODEL, protocol="1/1"), frame(0xAA, 5, 0x0E, code, 100))
    assert isinstance(reply, Reply) and reply.fields["mode"] == ("music", code)
    assert (reply.inline_music and reply.inline_music.sensitivity) == sensitivity
