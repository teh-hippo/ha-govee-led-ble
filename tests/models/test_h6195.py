"""H6195 whole-strip reports and controller selection."""

from dataclasses import replace

import pytest
from homeassistant.config_entries import ConfigEntryState
from pytest_homeassistant.components.diagnostics import get_diagnostics_for_config_entry

from custom_components.ha_govee_led_ble.models.product import Resolved
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import Read, Register
from custom_components.ha_govee_led_ble.protocol.advertisement import ProtocolId
from custom_components.ha_govee_led_ble.protocol.frame import RefusedFrameError, guard
from custom_components.ha_govee_led_ble.protocol.transport import xor_checksum
from custom_components.ha_govee_led_ble.runtime import status
from custom_components.ha_govee_led_ble.runtime.identity import Identity
from custom_components.ha_govee_led_ble.runtime.intents import (
    Brightness,
    Colour,
    ColourTemp,
    MusicIntent,
    PaletteDiy,
    Power,
    Query,
    Scene,
    SetRegister,
    evidence,
    frames,
)
from tests.conftest import call
from tests.fake_lamp import lamp_for

MODEL = MODELS["H6195"]


def _strip(firmware: str, hardware: str, pair: tuple[int, int], *, advertised: bool = False) -> Resolved:
    return MODEL.resolve(firmware=firmware, hardware=hardware, protocol=str(ProtocolId(*pair)), advertised=advertised)


def _packet(prefix: str) -> bytes:
    body = bytes.fromhex(prefix).ljust(19, b"\x00")
    return body + bytes([xor_checksum(body)])


@pytest.mark.parametrize("pair", [(1, 1), (1, 2), (2, 1)])
def test_query_only_wire_formats(pair: tuple[int, int]) -> None:
    model = _strip("1.07.01", "1.00.01", pair)
    assert frames(model, Power(False)) == [_packet("33 01 00")]
    assert frames(model, Power(True)) == [_packet("33 01 01")]
    assert frames(model, Brightness(1)) == [_packet("33 04 06")]
    assert frames(model, Brightness(100)) == [_packet("33 04 fe")]
    assert frames(model, MusicIntent("soft", 50, power_on=False)) == [_packet("33 05 0e 01 32")]
    assert model.music is not None
    assert [mode.slug for mode in model.music.modes] == ["dynamic", "soft", "bloom", "shiny"]
    assert frames(model, ColourTemp(9000)) == [_packet("33 05 0d ff ff ff 23 28 d9 e1 ff")]
    assert [frames(model, Query(read.read))[0] for read in model.connect_reads] == [
        _packet(prefix) for prefix in ("aa 06", "aa 07 03", "aa ef", "aa 01", "aa 04", "aa 05 01")
    ]


@pytest.mark.parametrize("pair", [(1, 1), (1, 2), (2, 1)])
def test_advertised_picker_repeats_the_kelvin_tint(pair: tuple[int, int]) -> None:
    model = _strip("1.07.01", "1.00.01", pair, advertised=True)
    assert frames(model, ColourTemp(9000)) == [_packet("33 05 0d d9 e1 ff 23 28 d9 e1 ff")]
    assert frames(model, Colour((17, 34, 51))) == [_packet("33 05 0d 11 22 33")]


@pytest.mark.parametrize(
    ("firmware", "hardware", "palette"),
    [
        ("1.07.01", "1.00.01", False),
        ("2.03.99", "2.01.00", False),
        ("2.04.00", "2.01.00", True),
        ("2.04.00", "2.02.00", False),
        ("2.04.00", "3.03.99", True),
        ("2.04.00", "3.04.00", False),
        ("2.04.00", "3.05.00", True),
    ],
)
def test_advertised_music_picker_uses_its_own_style_byte(firmware, hardware, palette) -> None:
    identity = Identity(MODEL)
    identity.observe_advertisement(frozenset({(2, 1)}), "Govee_H6195_EEFF")
    identity.update({"firmware": firmware, "hardware": hardware})
    model = identity.current
    assert frames(model, MusicIntent("soft", 37, colour=(17, 34, 51), power_on=False)) == [
        _packet("33 05 13 01 25 00 01 11 22 33")
    ]
    reply = status.decode(model, _packet("aa 05 13 01 25 00 01 11 22 33"))
    assert isinstance(reply, status.Reply)
    assert reply.fields["mode"] == ("music", 1 if palette else 0)
    assert reply.inline_music == status.InlineMusicObservation(37, (17, 34, 51), style=int(palette))
    assert model.music is not None
    modes = [mode.slug for mode in model.music.modes]
    assert modes == (["dynamic", "soft", "bloom", "shiny"] if palette else ["dynamic", "soft"])
    if palette:
        upload, *rest = frames(model, MusicIntent("bloom", 37, power_on=False))
        assert upload.startswith(bytes.fromhex("a3 00 01 02 41 30"))
        assert rest[-1] == _packet("33 05 13 30 25")


def test_music_aliases_use_the_picker_layout_not_the_selector() -> None:
    early = _strip("1.06.99", "1.00.01", (1, 1), advertised=True)
    later = _strip("2.04.00", "2.01.00", (2, 1), advertised=True)
    for selector in ("03", "0c", "0e", "11", "13"):
        soft = status.decode(early, _packet(f"aa 05 {selector} 01 25 01 11 22 33"))
        assert isinstance(soft, status.Reply)
        assert soft.inline_music == status.InlineMusicObservation(37, (17, 34, 51))
        unknown = status.decode(later, _packet(f"aa 05 {selector} ff 25 00 02 11 22 33"))
        assert isinstance(unknown, status.Reply)
        assert unknown.fields["mode"] == ("music", 255)
        assert unknown.inline_music == status.InlineMusicObservation(37, (17, 34, 51), style=255)


@pytest.mark.parametrize(
    ("lamp", "level"),
    [
        (replace(lamp_for("H6195"), advertised={0x8803: bytes.fromhex("ec 00 01 01")}), 254),
        (replace(lamp_for("H6195"), advertised={0x8803: bytes.fromhex("ec 00 02 01")}), 100),
    ],
    indirect=["lamp"],
)
async def test_advertised_controller_needs_no_protocol_query(hass, setup_entry, lamp, level) -> None:
    lamp.versions.pop(0xEF)
    entry = await setup_entry(MODEL.sku)
    assert entry.state is ConfigEntryState.LOADED
    await entry.runtime_data.device.link.release()
    await call(hass, "light.govee_h6195", brightness=255)
    assert _packet("aa ef") not in lamp.written
    assert lamp.brightness == level


def test_advertised_brightness_uses_percentages_in_both_directions() -> None:
    model = _strip("2.04.00", "2.01.00", (2, 1), advertised=True)
    assert frames(model, Brightness(50)) == [_packet("33 04 32")]
    for prefix, expected in (("aa 04 32", 50), ("aa 04 00", 0), ("ee 20 00", 1), ("aa 04 ff", 100)):
        reply = status.decode(model, _packet(prefix))
        assert isinstance(reply, status.Reply) and reply.fields["brightness"] == expected


@pytest.mark.parametrize("pair", [(1, 1), (1, 2), (2, 1)])
@pytest.mark.parametrize(
    ("firmware", "hardware", "palette"),
    [("1.06.99", "1.00.01", False), ("1.07.00", "1.00.01", True), ("1.07.00", "2.00.00", False)],
)
def test_styled_music_reply_by_controller(pair, firmware, hardware, palette) -> None:
    model = _strip(firmware, hardware, pair)
    incomplete = status.InlineMusicObservation(37, None, complete=False)
    soft = status.decode(model, _packet("aa 05 0e 01 25 01 11 22 33"))
    bloom = status.decode(model, _packet("aa 05 0e 30 25"))
    assert isinstance(soft, status.Reply) and isinstance(bloom, status.Reply)
    assert soft.inline_music == (incomplete if palette else status.InlineMusicObservation(37, (17, 34, 51)))
    assert bloom.inline_music == (incomplete if palette else None)


@pytest.mark.parametrize(("pair", "transfer"), [((1, 1), 0xA1), ((1, 2), 0xA1), ((2, 1), 0xA3)])
def test_pairless_discovery_uses_live_identity(pair: tuple[int, int], transfer: int) -> None:
    identity = Identity(MODEL)
    identity.observe_advertisement(frozenset(), "ihoment_H6195_EEFF")
    identity.update({"firmware": "1.07.01", "hardware": "1.00.01"})
    initial_protocol = identity.protocol_id
    assert identity.missing and initial_protocol is None
    reply = status.decode(identity.current, _packet(f"aa ef 00 {pair[0]:02x} {pair[1]:02x}"))
    assert isinstance(reply, status.Reply)
    identity.update(reply.identity)
    assert not identity.missing
    assert identity.protocol_id == pair
    fade = PaletteDiy(((0, 0),), 40, ((255, 0, 0), (0, 0, 255)), False, 7)
    first, *rest = frames(identity.current, fade)
    assert first[0] == transfer
    if transfer == 0xA1:
        assert rest[0][:4] == bytes.fromhex("a1 02 01 fe")
    assert rest[-1] == _packet("33 05 0a 07 00")


def test_observed_status() -> None:
    model = _strip("1.07.01", "1.00.01", (1, 1))
    for prefix, fields in (
        ("aa 01 01", {"power": True}),
        ("aa 04 ff", {"brightness": 100}),
        ("aa 05 0d ff 00 00 00 00 00 00 00", {("colour", 1): (255, 0, 0)}),
        ("aa 05 0d ff ff ff 23 28 d2 df ff", {("colour", 1): 9000}),
        ("aa 05 02 11 22 33", {("colour", 1): (17, 34, 51)}),
    ):
        reply = status.decode(model, _packet(prefix))
        assert isinstance(reply, status.Reply)
        assert all(reply.fields[key] == value for key, value in fields.items())
    assert frames(model, Colour((255, 0, 0))) == [_packet("33 05 0d ff 00 00")]
    assert evidence(model, Colour((255, 0, 0))) is evidence(model, ColourTemp(9000)) is Read.COLOUR_MODE


def test_scene_activation_changes_at_the_controller_boundary() -> None:
    for pair in ((1, 1), (2, 1)):
        early = _strip("1.02.99", "1.00.01", pair)
        assert frames(early, Scene("movie")) == [_packet("33 05 04 04 00")]
        with pytest.raises(ValueError, match="needs a scene format"):
            frames(early, Scene("dusk"))
    for firmware, pair in (("1.03.00", (1, 1)), ("1.02.99", (1, 2)), ("1.03.00", (2, 1))):
        model = _strip(firmware, "1.00.01", pair)
        upload, *rest = frames(model, Scene("dusk"))
        assert upload[:5] == bytes.fromhex("a3 00 01 02 01")
        assert rest[-1] == _packet("33 05 04 7b 00")


def test_power_on_behaviour_is_write_only() -> None:
    model = _strip("1.07.01", "1.00.01", (1, 1))
    for value in range(3):
        assert frames(model, SetRegister(Register.POWER_ON_BEHAVIOUR, value)) == [_packet(f"33 41 02 {value:02x}")]
    assert Read.POWER_ON_BEHAVIOUR not in model.reads
    with pytest.raises(RefusedFrameError):
        guard(model.schema, [_packet("33 41 02 03")])


@pytest.mark.parametrize("lamp", ["H6195"], indirect=True)
async def test_no_controller_reply_keeps_setup_waiting(setup_entry, lamp, quick_reads) -> None:
    lamp.versions.pop(0xEF)

    entry = await setup_entry(MODEL.sku)

    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert "protocol ID" in str(entry.reason)
    assert _packet("aa ef") in lamp.written
    assert all(frame[0] == 0xAA for frame in lamp.written)


@pytest.mark.parametrize("lamp", ["H6195"], indirect=True)
async def test_reconnect_queries_controller_before_write(hass, setup_entry, lamp) -> None:
    lamp.versions[0xEF] = bytes.fromhex("00 01 01")
    entry = await setup_entry(MODEL.sku)
    entity = "light.govee_h6195"
    await call(hass, entity, brightness=255)
    assert _packet("33 04 fe") in lamp.written

    await entry.runtime_data.device.link.release()
    lamp.written.clear()
    lamp.versions[0xEF] = bytes.fromhex("00 02 01")
    await call(hass, entity, brightness=255)

    assert lamp.written.index(_packet("aa ef")) < lamp.written.index(_packet("33 04 fe"))


@pytest.mark.parametrize("lamp", ["H6195"], indirect=True)
async def test_power_on_select_uses_ack_without_readback(hass, setup_entry, lamp) -> None:
    await setup_entry(MODEL.sku)
    entity = "select.govee_h6195_power_on_behaviour"
    assert hass.states.get(entity).state == "unknown"

    state = await call(hass, entity, "select_option", domain="select", option="off")

    assert state.state == "off"
    assert _packet("33 41 02 02") in lamp.written
    assert not any(frame[:2] == bytes.fromhex("aa 41") for frame in lamp.written)


@pytest.mark.parametrize("lamp", ["H6195"], indirect=True)
async def test_a_check_that_dies_during_identity_keeps_the_rules(
    hass, hass_client, setup_entry, lamp, quick_reads
) -> None:
    lamp.versions[0x06] = b"1.07.00"  # the firmware whose music menu has palettes
    entry = await setup_entry(MODEL.sku)
    coordinator, entity = entry.runtime_data, "light.govee_h6195"
    await call(hass, entity)
    await coordinator.device.link.release()
    protocol_id = lamp.versions.pop(0xEF)

    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(entity).state == "on"

    diagnostics = (await get_diagnostics_for_config_entry(hass, hass_client, entry))["coordinator"]
    assert diagnostics["protocol_ids"] == []
    assert diagnostics["queried_protocol_id"] == diagnostics["selected_protocol_id"] == list(protocol_id[-2:])

    lamp.versions[0xEF] = protocol_id
    effect = next(name for name in hass.states.get(entity).attributes["effect_list"] if "bloom" in name.lower())
    assert (await call(hass, entity, effect=effect)).attributes["effect"] == effect
