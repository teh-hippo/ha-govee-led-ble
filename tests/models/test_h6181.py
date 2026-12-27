from dataclasses import replace

import pytest
from homeassistant.components import bluetooth
from homeassistant.components.light import ColorMode
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant.components.bluetooth import inject_bluetooth_service_info

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.models.product import Resolved
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.static_colour import WHITE_WITHOUT_TEMPERATURE
from custom_components.ha_govee_led_ble.protocol.transport import xor_checksum
from custom_components.ha_govee_led_ble.runtime.commands import RejectedError
from custom_components.ha_govee_led_ble.runtime.exchange import DeviceCommandError
from custom_components.ha_govee_led_ble.runtime.identity import Identity
from custom_components.ha_govee_led_ble.runtime.intents import (
    Brightness,
    Colour,
    ColourTemp,
    MusicIntent,
    Scene,
    frames,
)
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from tests.conftest import call, govee_entry
from tests.fake_lamp import ADDRESS, lamp_for
from tests.identified import resolve_for
from tests.studio_client import saved, ws

MODEL = MODELS["H6181"]


def _lamp(
    name: str, protocol: tuple[int, int] = (10, 1), firmware: str = "1.03.00", hardware: str = "1.00.03"
) -> Resolved:
    identity = Identity(MODEL)
    identity.observe(protocol, f"{name}H6181_1234")
    identity.update({"firmware": firmware, "hardware": hardware})
    assert not identity.missing
    return identity.current


def _frame(payload: str) -> bytes:
    data = bytes.fromhex(payload).ljust(19, b"\x00")
    return data + bytes((xor_checksum(data),))


@pytest.mark.parametrize("protocol", [(10, 1), (10, 2)])
def test_advertised_brightness_preserves_zero_only_on_query(protocol: tuple[int, int]) -> None:
    model = _lamp("GBK_", protocol)
    assert decode(model, _frame("aa0400")) == Reply(("brightness", 0), {"brightness": 0})
    assert decode(model, _frame("ee2000")) == Reply(("report", 0x20), {"brightness": 1})


@pytest.mark.parametrize("tag", ["02", "0d"])
def test_original_static_tags_use_the_flagged_layout(tag: str) -> None:
    known_companion = _frame(f"aa05{tag}ffffff01ffeede")
    assert decode(resolve_for(MODEL, None), known_companion) == Reply(
        ("colour_mode", 0), {"mode": ("static", None), ("colour", 1): 5500}
    )
    model = _lamp("ihoment_")
    white = model.light.white
    assert white is not None
    light = replace(model.light, white=replace(white, kelvin=replace(white.kelvin, high=5000)))
    model = replace(model, declarations=tuple(light if item is model.light else item for item in model.declarations))
    assert decode(model, known_companion) == Reply(("colour_mode", 0), {"mode": ("static", None), ("colour", 1): 5500})
    assert decode(model, _frame(f"aa05{tag}ffffff01ffd1a3")) == Reply(
        ("colour_mode", 0), {"mode": ("static", None), ("colour", 1): 4000}
    )
    assert decode(model, _frame(f"aa05{tag}ffffff01")) == Reply(
        ("colour_mode", 0), {"mode": ("static", None), ("colour", 1): WHITE_WITHOUT_TEMPERATURE}
    )
    assert decode(model, _frame(f"aa05{tag}ffffff01010203")) == Reply(("colour_mode", 0), {"mode": ("static", None)})


@pytest.mark.parametrize("protocol", [(10, 1), (10, 2)])
def test_advertised_picker_repeats_the_kelvin_tint(protocol: tuple[int, int]) -> None:
    assert frames(_lamp("GBK_", protocol), ColourTemp(5500)) == [_frame("33050dffeede157cffeede")]


@pytest.mark.parametrize("tag", ["02", "0d"])
@pytest.mark.parametrize("protocol", [(10, 1), (10, 2)])
def test_advertised_id_selects_explicit_kelvin_for_either_static_tag(tag: str, protocol: tuple[int, int]) -> None:
    model = _lamp("GBK_", protocol)
    assert decode(model, _frame(f"aa05{tag}1122330fa0010203")) == Reply(
        ("colour_mode", 0), {"mode": ("static", 4000), ("colour", 1): 4000}
    )


@pytest.mark.parametrize(
    ("name", "protocol", "firmware", "hardware", "plain", "upload"),
    [
        ("ihoment_", (10, 2), "4.00.00", "1.99.99", None, False),
        ("ihoment_", (10, 2), "4.00.00", "2.00.00", "breathe", False),
        ("GBK_", (10, 2), "4.00.00", "1.99.99", None, False),
        ("GBK_", (10, 1), "1.02.99", "2.01.00", "breathe", False),
        ("GBK_", (10, 1), "1.03.00", "2.01.00", "breathe", True),
        ("GBK_", (10, 2), "1.02.99", "2.01.00", "breathe", True),
    ],
)
def test_plain_scene_and_upload_gates_are_independent(
    name: str, protocol: tuple[int, int], firmware: str, hardware: str, plain: str | None, upload: bool
) -> None:
    model = _lamp(name, protocol, firmware, hardware)
    if hardware == "1.99.99":
        assert frames(model, Scene("sunrise")) == [_frame("3305040000")]
    if plain is None:
        with pytest.raises(ValueError, match="scene"):
            frames(model, Scene("breathe"))
    else:
        assert frames(model, Scene(plain)) == [_frame("3305040a00")]
    if upload:
        assert frames(model, Scene("dusk")) == [
            bytes.fromhex("a3000102018301ffc8ff280002ff0000ff7f00be"),
            _frame("a3ff"),
            _frame("3305047b00"),
        ]
    elif plain is not None:
        assert frames(model, Scene("dusk")) == [_frame("3305047b00")]
    else:
        with pytest.raises(ValueError, match="scene"):
            frames(model, Scene("dusk"))


@pytest.mark.parametrize("name", ["GBK_", "ihoment_"])
@pytest.mark.parametrize("combined", [False, True])
def test_editor_upload_keeps_its_selected_code(name: str, combined: bool) -> None:
    model = _lamp(name, hardware="2.01.00" if name == "GBK_" else "1.00.03")
    family = {"family": 0, "variant": 0}
    shape = (
        {"kind": "palette_combined", "effects": [family, {"family": 1, "variant": 0}]}
        if combined
        else {"kind": "palette", **family}
    )
    content = {**shape, "speed": 50, "palette": [[255, 0, 0]]}
    sent = frames(model, compile_content(model, content, diy_code=7).intent)
    if name == "ihoment_":
        assert sent[1].startswith(bytes.fromhex("a10201fe") + bytes([255 if combined else 0]))
        assert sent[-1] == _frame("33050a0700")
        return
    expected = "a300010204ff003203ff00000400000100" if combined else "a30001020400003203ff0000"
    assert sent == [_frame(expected), _frame("a3ff"), _frame("33050a0700")]


def test_original_controller_has_no_inline_music_settings() -> None:
    reply = decode(_lamp("ihoment_"), _frame("aa051300250001112233"))
    assert isinstance(reply, Reply) and reply.inline_music is None


@pytest.mark.parametrize("protocol_id", [(10, 1), (10, 2)])
@pytest.mark.parametrize("firmware", ["2.03.99", "2.04.00"])
def test_gbk_dynamic_and_soft_use_onboard_rhythm_styles(protocol_id: tuple[int, int], firmware: str) -> None:
    model = _lamp("GBK_", protocol_id, firmware, "2.01.00")
    assert frames(model, MusicIntent("dynamic", 42, colour=(12, 34, 56), power_on=False)) == [
        _frame("330513002a00010c2238")
    ]
    assert frames(model, MusicIntent("soft", 50, power_on=False)) == [_frame("3305130132")]


@pytest.mark.parametrize(
    ("mode", "calm", "code", "tail"),
    [
        ("bloom", None, "30", "0a50"),
        ("bloom", True, "30", "0a14"),
        ("shiny", None, "31", "05640a"),
        ("shiny", True, "31", "14460a"),
    ],
)
def test_v24_effect_upload_has_the_reference_palette_and_style_before_start(
    mode: str, calm: bool | None, code: str, tail: str
) -> None:
    model = _lamp("GBK_", (10, 1), "2.04.00", "2.01.00")
    assert frames(model, MusicIntent(mode, calm=calm, power_on=False)) == [
        _frame(f"a300010241{code}07ff0000ff7f00ffff0000ff00"),
        _frame(f"a3ff0000ff00ffff8b00ff{tail}"),
        _frame(f"330513{code}63"),
    ]


@pytest.mark.parametrize(
    ("name", "firmware", "hardware", "brightness", "colour"),
    [
        ("ihoment_", "1.03.00", "1.00.03", "330488", "330502ff0000"),
        ("ihoment_", "1.03.01", "1.00.03", "330488", "330502ff0000"),
        ("ihoment_", "1.03.00", "1.00.04", "330488", "330502ff0000"),
        ("GBK_", "1.03.00", "1.00.03", "330432", "33050dff0000"),
    ],
)
def test_colour_command_follows_the_controller(name, firmware, hardware, brightness, colour) -> None:
    model = _lamp(name, firmware=firmware, hardware=hardware)
    assert frames(model, Brightness(50)) == [_frame(brightness)]
    assert frames(model, Colour((255, 0, 0))) == [_frame(colour)]


@pytest.mark.parametrize(
    "lamp",
    [
        replace(
            lamp_for("H6181"),
            name="GBK_H6181_EEFF",
            advertised={0x8803: bytes.fromhex("ec000a01")},
            firmware=b"2.04.00",
            hardware=b"2.01.00",
        )
    ],
    indirect=True,
)
async def test_music_follows_reports_across_reconnect_and_reload(hass, lamp, setup_entry) -> None:
    lamp.power = True
    lamp.mode = bytes.fromhex("13 00 25 00 01 11 22 33")
    entry = await setup_entry("H6181")
    entity = "light.govee_h6181"
    assert hass.states.get(entity).attributes["effect"] == "Dynamic"
    for code, name in ((1, "Soft"), (48, "Bloom"), (49, "Shiny")):
        lamp.mode = bytes((19, code, 37))
        await entry.runtime_data.device.link.release()
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()
        assert hass.states.get(entity).attributes["effect"] == name
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(entity).attributes["effect"] == "Shiny"


@pytest.mark.parametrize("lamp", ["H6181"], indirect=True)
async def test_device_picker_ack_then_conflicting_style_clears_saved_name(
    hass, lamp, setup_entry, hass_ws_client
) -> None:
    lamp.power = True
    lamp.mode = bytes.fromhex("13 01 32 00 00")
    await setup_entry("H6181")
    entity = "light.govee_h6181"
    assert hass.states.get(entity).attributes["effect"] == "Dynamic"
    client = await hass_ws_client(hass)
    await saved(client, "Gentle", {"kind": "music", "mode": "soft", "sensitivity": 50})
    lamp.written.clear()
    state = await call(hass, entity, effect="Gentle")
    assert lamp.written == [_frame("330101"), _frame("3305130132")]
    assert state.attributes["effect"] == "Gentle" and not state.attributes.get("assumed_state")
    lamp.clients[-1].notify(_frame("aa051300320100"))
    await hass.async_block_till_done()
    assert hass.states.get(entity).attributes["effect"] == "Gentle"
    lamp.clients[-1].notify(_frame("aa051301320000"))
    await hass.async_block_till_done()
    assert hass.states.get(entity).attributes["effect"] == "Dynamic"
    active = (await ws(client, "devices"))["result"]["devices"][0]["active_state"]
    assert active["active_effect"]["confidence"] == "unknown"


@pytest.mark.parametrize("lamp", ["H6181"], indirect=True)
@pytest.mark.parametrize("reconnect", [False, True])
async def test_rejected_style_keeps_the_last_accepted_selection(lamp, setup_entry, monkeypatch, reconnect) -> None:
    lamp.mode = bytes.fromhex("13 01 32 00 00")
    coordinator = (await setup_entry("H6181")).runtime_data
    state = coordinator.device.state
    assert await coordinator.submit(MusicIntent("soft", 50, power_on=False))
    if reconnect:
        await coordinator.device.link.release()
    handle = lamp.handle

    def reject(client, packet):
        if packet[:2] == b"\x33\x05":
            client.notify(_frame("330501"))
        else:
            handle(client, packet)

    monkeypatch.setattr(lamp, "handle", reject)
    with pytest.raises(RejectedError):
        await coordinator.submit(MusicIntent("dynamic", 50, power_on=False))
    assert state.value("mode") == ("music", 1)
    assert state.field("mode").observed == ("music", 0)
    revision = state.appearance_revision
    lamp.clients[-1].notify(_frame("aa051301320000"))
    assert state.value("mode") == ("music", 0)
    assert state.appearance_revision > revision


@pytest.mark.parametrize("lamp", ["H6181"], indirect=True)
@pytest.mark.parametrize("ack", [None, 1, 0])
async def test_style_report_before_music_ack_cannot_replace_it(
    lamp, setup_entry, quick_reads, monkeypatch, ack
) -> None:
    coordinator = (await setup_entry("H6181")).runtime_data
    lamp.written.clear()

    def respond(client, packet):
        lamp.written.append(packet)
        client.notify(_frame("aa051300320001112233"))
        if ack is not None:
            client.notify(_frame(f"3305{ack:02x}"))

    monkeypatch.setattr(lamp, "handle", respond)
    intent = MusicIntent("soft", 50, power_on=False)
    if ack == 1:
        with pytest.raises(RejectedError):
            await coordinator.submit(intent)
    else:
        assert await coordinator.submit(intent) is (ack == 0)
    assert lamp.written == [_frame("3305130132")]
    state = coordinator.device.state
    assert state.value("mode") == ("music", 0 if ack == 1 else 1)
    assert state.field("mode").confirmed is (ack is not None)


@pytest.mark.parametrize("lamp", [replace(lamp_for("H6181"), name="ihoment_H6181_EEFF", advertised={})], indirect=True)
async def test_unmeasured_white_replaces_old_colour_without_confirming_or_replaying_rgb(
    hass, lamp, setup_entry
) -> None:
    lamp.power = True
    entry = await setup_entry("H6181", data={"model": "H6181"})
    device = entry.runtime_data.device
    lamp.clients[-1].notify(_frame("aa0502ffffff01ffeede"))
    assert device.static_snapshot() is not None
    white = bytes.fromhex("aa0502ffffff0100000000000000000000000053")
    lamp.clients[-1].notify(white)
    await hass.async_block_till_done()
    attrs = hass.states.get("light.govee_h6181").attributes
    assert attrs["color_mode"] == ColorMode.COLOR_TEMP
    assert attrs.get("color_temp_kelvin") is None and attrs.get("rgb_color") is None
    assert device.static_snapshot() is None
    key = ("colour", 1)
    device.state.finish(device.state.request({key: (255, 255, 255)}))
    lamp.clients[-1].notify(white)
    assert not device.state.field(key).confirmed
    assert device.static_snapshot() is None


def test_a_pairless_gbk_name_neither_establishes_nor_replaces_a_controller() -> None:
    identity = Identity(MODEL)
    identity.observe(None, "GBK_H6181_ABCD")
    identity.settle()
    assert "missing protocol ID" in identity.missing
    identity.observe((10, 1), "GBK_H6181_ABCD")
    identity.observe(None, "GBK_H6181_ABCD")
    identity.settle()
    assert identity.protocol_id == (10, 1)


@pytest.mark.parametrize(
    "lamp",
    [replace(lamp_for("H6181"), advertised={0x8803: bytes((0xEC, 0, *pair))}) for pair in ((1, 1), (10, 3))],
    indirect=True,
)
@pytest.mark.parametrize("source", ["bluetooth", "user", "reconfigure", "existing"])
async def test_an_unlisted_advertised_pair_prevents_setup_without_connecting(hass, lamp, setup_entry, source) -> None:
    match source:
        case "bluetooth":
            info = bluetooth.async_last_service_info(hass, ADDRESS, connectable=True)
            result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": source}, data=info)
            assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "unsupported_protocol_id")
        case "user":
            flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": source})
            result = await hass.config_entries.flow.async_configure(
                flow["flow_id"], {"address": ADDRESS, "model": "H6181"}
            )
            assert result["errors"] == {"base": "unsupported_protocol_id"}
        case "reconfigure":
            entry = govee_entry("H6181", options={"connection_mode": "hold"})
            entry.add_to_hass(hass)
            flow = await hass.config_entries.flow.async_init(
                DOMAIN, context={"source": source, "entry_id": entry.entry_id}
            )
            result = await hass.config_entries.flow.async_configure(flow["flow_id"], {"model": "H6181"})
            assert result["errors"] == {"base": "unsupported_protocol_id"}
            assert (entry.data, entry.options) == ({"model": "H6181"}, {"connection_mode": "hold"})
        case _:
            entry = await setup_entry("H6181")
            assert entry.state is ConfigEntryState.SETUP_RETRY
            assert "unsupported protocol ID" in entry.reason
    assert not lamp.clients
    assert not lamp.written


@pytest.mark.parametrize(
    "lamp",
    [
        replace(lamp_for("H6181"), advertised={0x8803: bytes.fromhex("ec000a01")}),
        lamp_for("H6181"),
        replace(lamp_for("H6181"), name="ihoment_H6181_EEFF", advertised={0x8803: bytes.fromhex("ec000a03")}),
    ],
    indirect=True,
)
async def test_bluetooth_discovery_loads_the_listed_or_original_controller(hass, lamp) -> None:
    flows = hass.config_entries.flow
    await hass.async_block_till_done()
    info = bluetooth.async_last_service_info(hass, ADDRESS, connectable=True)
    if not flows.async_progress_by_handler(DOMAIN):
        await flows.async_init(DOMAIN, context={"source": "bluetooth"}, data=info)
    (discovery,) = flows.async_progress_by_handler(DOMAIN)
    assert discovery["step_id"] == "bluetooth_confirm"
    await flows.async_configure(discovery["flow_id"], {})
    result = await flows.async_configure(discovery["flow_id"], {"register_effect_studio": True})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = result["result"]
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    brightness = "330432" if lamp.speaks.name.startswith("GBK_") else "330488"
    assert frames(entry.runtime_data.resolved, Brightness(50)) == [_frame(brightness)]
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize(
    "lamp", [replace(lamp_for("H6181"), advertised={0x8803: bytes.fromhex("ec000a01")})], indirect=True
)
async def test_a_held_link_stops_commands_when_an_unlisted_pair_is_advertised(hass, lamp, setup_entry) -> None:
    entry = await setup_entry("H6181", options={"connection_mode": "hold"})
    assert entry.state is ConfigEntryState.LOADED
    (light,) = (state.entity_id for state in hass.states.async_all("light"))
    inject_bluetooth_service_info(
        hass,
        bluetooth.BluetoothServiceInfo(
            lamp.speaks.name, ADDRESS, -60, {0x8803: bytes.fromhex("ec000101")}, {}, [], "local"
        ),
    )
    await hass.async_block_till_done()
    written = len(lamp.written)
    assert hass.states.get(light).state == STATE_UNAVAILABLE
    with pytest.raises(DeviceCommandError, match="no supported protocol identity"):
        await entry.runtime_data.submit(Brightness(50))
    assert len(lamp.written) == written


@pytest.mark.parametrize(
    "lamp", [replace(lamp_for("H6181"), advertised={0x8803: bytes.fromhex("ec000a01")})], indirect=True
)
async def test_discovery_aborts_if_an_unlisted_pair_is_advertised_before_it_completes(hass, lamp) -> None:
    flows = hass.config_entries.flow
    await hass.async_block_till_done()
    info = bluetooth.async_last_service_info(hass, ADDRESS, connectable=True)
    if not flows.async_progress_by_handler(DOMAIN):
        await flows.async_init(DOMAIN, context={"source": "bluetooth"}, data=info)
    (flow,) = flows.async_progress_by_handler(DOMAIN)
    await flows.async_configure(flow["flow_id"], {})
    unlisted = {0x8803: bytes.fromhex("ec000101")}
    inject_bluetooth_service_info(
        hass, bluetooth.BluetoothServiceInfo(lamp.speaks.name, ADDRESS, -60, unlisted, {}, [], "local")
    )
    result = await flows.async_configure(flow["flow_id"], {"register_effect_studio": True})
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "unsupported_protocol_id")
    assert not hass.config_entries.async_entries(DOMAIN)
    assert not lamp.clients
