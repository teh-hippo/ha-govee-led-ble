"""H6159 identity boundaries and its reachable whole-light dialects."""

from dataclasses import replace

import pytest
from pytest_homeassistant.components.diagnostics import get_diagnostics_for_config_entry

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.models.product import Resolved
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.status import Read
from custom_components.ha_govee_led_ble.protocol.advertisement import ProtocolId
from custom_components.ha_govee_led_ble.protocol.transport import xor_checksum
from custom_components.ha_govee_led_ble.runtime import status
from custom_components.ha_govee_led_ble.runtime.identity import Identity
from custom_components.ha_govee_led_ble.runtime.intents import (
    Brightness,
    Colour,
    ColourTemp,
    MusicIntent,
    PaletteDiy,
    frames,
    leaves,
    resumed,
)
from custom_components.ha_govee_led_ble.runtime.state import DeviceState
from tests.fake_lamp import Domain, lamp_for
from tests.identified import resolve_for

MODEL = MODELS["H6159"]


def _lamp(firmware: str, hardware: str, protocol: tuple[int, int] | None = None) -> Resolved:
    return resolve_for(
        MODEL, firmware=firmware, hardware=hardware, protocol=str(ProtocolId(*protocol)) if protocol else None
    )


@pytest.mark.parametrize(
    "lamp",
    [replace(lamp_for("H6159"), name="ihoment_H6159_EEFF", advertised={}, firmware=b"1.07.02", hardware=b"1.00.02")],
    indirect=True,
)
@pytest.mark.parametrize("misses", [0, 1, 3])
@pytest.mark.usefixtures("quick_reads")
async def test_name_chosen_firmware_recovery_preserves_scene_access(hass, lamp, setup_entry, misses: int) -> None:
    lamp.drop[Domain.firmware] = misses
    entry = await setup_entry("H6159", data={"model": "H6159"})
    identity = entry.runtime_data.device.identity
    assert identity.firmware == ("1.07.02" if misses < 2 else None)
    assert not identity.missing
    assert ("Fire" in hass.states.get("light.govee_h6159").attributes["effect_list"]) is (misses < 2)
    assert sum(frame[:2] == b"\xaa\x06" for frame in lamp.written) == (2 if misses else 1)
    if misses == 1:
        device = entry.runtime_data.device
        await device.link.release()
        lamp.drop[Domain.firmware] = 2
        await device.refresh()
        assert identity.firmware == "1.07.02"
        assert lamp.drop[Domain.firmware] == 1


@pytest.mark.parametrize(
    ("name", "protocol", "selector"),
    [
        ("ihoment_H6159_EEFF", ProtocolId(1, 1), 0x02),
        ("ihoment_H6159_EEFF", ProtocolId(2, 1), 0x02),
        ("GVH6159_EEFF", ProtocolId(2, 1), 0x02),
        ("GV6159_EEFF", ProtocolId(2, 1), 0x02),
        ("GV6159EEFF", ProtocolId(2, 1), 0x02),
        ("GV6159_ABC", ProtocolId(2, 1), 0x02),
        ("GBK_H6159_EEFF", ProtocolId(2, 1), 0x0D),
        ("GBK_H6159_EEFF", ProtocolId(1, 1), 0x02),
        ("GBK_H6159_EEFF", ProtocolId(3, 1), 0x02),
    ],
)
def test_only_a_gbk_name_supplies_the_protocol_id(name: str, protocol: ProtocolId, selector: int) -> None:
    identity = Identity(MODEL)
    identity.observe(protocol, name)
    identity.update({"firmware": "1.07.02", "hardware": "1.00.02"})
    assert not identity.missing
    assert frames(identity.current, Colour((0xFF, 0x61, 0x00)))[-1][:6] == bytes([0x33, 5, selector, 0xFF, 0x61, 0x00])


@pytest.mark.parametrize("name", ["GV6159A", "GV6159_A", "GV6159_AB"])
def test_a_truncated_compact_name_keeps_the_established_controller(name: str) -> None:
    identity = Identity(MODEL)
    identity.observe(ProtocolId(2, 1), "GBK_H6159_EEFF")
    identity.observe(None, name)
    identity.settle()
    assert identity.protocol_id == ProtocolId(2, 1)


@pytest.mark.parametrize(
    ("pair", "optional"), [(ProtocolId(1, 1), True), (ProtocolId(3, 1), True), (ProtocolId(2, 1), False)]
)
def test_an_unlisted_gbk_id_needs_firmware_only_as_the_name_chosen_controller_does(
    pair: ProtocolId, optional: bool
) -> None:
    identity = Identity(MODEL)
    identity.observe(pair, "GBK_H6159_EEFF")
    identity.hardware = "1.00.02"
    firmware_reads = [read for read in identity.identity_reads if read.read == Read.FIRMWARE]
    assert all(read.optional for read in firmware_reads) is optional
    assert (identity.missing == []) is optional


def _reply(model: Resolved, prefix: bytes) -> status.Reply:
    body = prefix.ljust(19, b"\x00")
    decoded = status.decode(model, body + bytes([xor_checksum(body)]))
    assert isinstance(decoded, status.Reply)
    return decoded


@pytest.mark.parametrize(
    ("protocol", "firmware", "style"),
    [(None, "1.06.99", 0), ((2, 1), "2.03.99", 2), ((2, 1), "2.04.00", 1)],
)
def test_styled_observation_is_independent_of_playback_catalogue(protocol, firmware, style) -> None:
    model = _lamp(firmware, "2.01.00", protocol)
    selector = 0x13 if protocol else 0x0E
    prefix = bytes((0xAA, 5, selector, 1, 255)) + (b"\x02" if protocol else b"") + bytes.fromhex("03 11 22 33")
    expected = status.InlineMusicObservation(
        255, (17, 34, 51), style=style, complete=True, zero_is_calm=False, forgets_colour=False
    )
    assert _reply(model, prefix).inline_music == expected
    music = model.music_spec
    assert music is not None
    without_music = replace(model, declarations=tuple(item for item in model.declarations if item is not music))
    assert _reply(without_music, prefix).inline_music == expected


@pytest.mark.parametrize("colour", [None, (17, 34, 51)])
def test_singleton_music_confirms_and_resumes_without_a_wire_mode_byte(colour: tuple[int, int, int] | None) -> None:
    model = _lamp("1.02.99", "1.00.00")
    intent = MusicIntent("dynamic", sensitivity=73, colour=colour)
    command = frames(model, intent)[-1]
    assert command[:5] == bytes([0x33, 5, 3, int(colour is not None), 73])
    reply = _reply(model, b"\xaa" + command[1:19])
    expected = leaves(model, intent)
    assert expected == ("music", 0)
    assert reply.fields["mode"] == expected
    state = DeviceState(lambda: model, section_pages_report_static_appearance_in_any_mode=False)
    assert state.matches("mode", expected, reply.fields["mode"])
    assert resumed(model, reply.fields["mode"], state.value) == MusicIntent("dynamic")


@pytest.mark.parametrize(
    ("protocol", "brightness", "selector"),
    [(None, 128, 0x02), ((2, 1), 50, 0x0D), ((1, 1), 128, 0x02)],
)
def test_brightness_and_picker_kelvin_follow_the_effective_identity(
    protocol: tuple[int, int] | None, brightness: int, selector: int
) -> None:
    model = _lamp("1.03.00", "1.00.00", protocol)
    assert frames(model, Brightness(50))[-1][2] == brightness
    assert frames(model, Colour((0xFF, 0x61, 0x00)))[-1][:6] == bytes([0x33, 5, selector, 0xFF, 0x61, 0x00])
    command = frames(model, ColourTemp(4000))[-1]
    companion = bytes.fromhex("ff d5 a1")
    assert command[:3] == bytes([0x33, 5, selector])
    if selector == 0x02:
        assert command[3:6] == b"\xff\xff\xff"
        assert command[6:10] == b"\x01" + companion
    else:
        assert command[3:6] == companion
        assert command[6:11] == (4000).to_bytes(2, "big", signed=True) + companion
    reply = bytes([0xAA, 5, selector]) + bytes.fromhex("01020307d0ff8d0b")
    assert _reply(model, reply).fields[("colour", 1)] == 2000
    rgb = frames(model, Colour((0xFF, 0x61, 0x00)))[-1]
    assert _reply(model, b"\xaa" + rgb[1:19]).fields[("colour", 1)] == (0xFF, 0x61, 0x00)


@pytest.mark.parametrize(
    ("protocol", "firmware", "hardware", "expanded"),
    [
        (None, "1.06.99", "1.00.00", False),
        (None, "1.07.00", "1.00.00", True),
        ((2, 1), "2.03.99", "2.01.00", False),
        ((2, 1), "2.04.00", "2.00.99", False),
        ((2, 1), "2.04.00", "2.01.00", True),
        ((2, 1), "2.04.00", "2.02.00", False),
        ((2, 1), "2.04.00", "3.00.00", True),
        ((2, 1), "2.04.00", "3.04.00", False),
        ((2, 1), "2.04.00", "3.05.00", True),
        ((2, 1), "2.04.00", "4.00.00", False),
    ],
)
def test_expanded_music_boundaries(
    protocol: tuple[int, int] | None, firmware: str, hardware: str, expanded: bool
) -> None:
    model = _lamp(firmware, hardware, protocol)
    assert model.music is not None
    assert ("bloom" in {mode.slug for mode in model.music.modes}) is expanded
    for code in (48, 49):
        prefix = bytes((0xAA, 5, 0x13 if protocol else 0x0E, code, 120, 1, 1, 17, 34, 51))
        expected = (
            status.InlineMusicObservation(120, None, complete=False, style=0, zero_is_calm=False, forgets_colour=False)
            if expanded
            else None
        )
        if protocol and not expanded:
            expected = status.InlineMusicObservation(
                120, (17, 34, 51), style=1, complete=True, zero_is_calm=False, forgets_colour=False
            )
        assert _reply(model, prefix).inline_music == expected
    if not expanded:
        with pytest.raises(ValueError, match="music mode bloom"):
            frames(model, MusicIntent("bloom"))
        return
    for slug, mode in (("bloom", 0x30), ("shiny", 0x31)):
        written = frames(model, MusicIntent(slug, sensitivity=73, calm=True))
        assert any(frame[0] == 0xA3 for frame in written)
        if slug == "bloom":
            defaults = frames(model, MusicIntent("bloom", sensitivity=99))
            assert [frame.hex() for frame in defaults if frame[0] == 0xA3] == [
                "a3000102413007ff0000ff7f00ffff0000ff0056",
                "a3ff0000ff00ffff8b00ff0a500000000000008d",
            ]
        assert written[-1][:5] == bytes([0x33, 5, 0x0E if protocol is None else 0x13, mode, 73])
        assert written[-1][5:19] == bytes(14)
        reply = _reply(model, b"\xaa" + written[-1][1:19])
        assert reply.fields["mode"] == ("music", mode)


@pytest.mark.parametrize(
    ("protocol", "hardware", "header"),
    [(None, "1.00.00", 0xA1), (None, "2.01.00", 0xA3), ((2, 1), "1.00.00", 0xA3)],
)
def test_palette_transport_and_destination(protocol: tuple[int, int] | None, hardware: str, header: int) -> None:
    model = _lamp("1.02.03", hardware, protocol)
    written = frames(model, PaletteDiy(((0, 0),), 50, ((255, 0, 0),), combined=False, code=17))
    assert written[0][0] == header
    assert written[-1][:5] == b"\x33\x05\x0a\x11\x00"
    if header == 0xA1:
        assert written[1][:4] == b"\xa1\x02\x01\xfe"
    else:
        assert written[0][4] == 4
    for code in (0, 241):
        with pytest.raises(ValueError, match="destination"):
            compile_content(
                model,
                {"kind": "palette", "family": 0, "style": 0, "speed": 50, "palette": [[255, 0, 0]]},
                diy_code=code,
            )


@pytest.mark.parametrize(
    ("protocol", "firmware", "mixed", "uploads"),
    [
        (None, "1.02.02", False, False),
        (None, "1.02.03", True, False),
        (None, "1.03.00", True, True),
        ((2, 1), "1.02.02", True, True),
    ],
)
def test_mixed_diy_and_scene_uploads_keep_their_own_cutoffs(
    protocol: tuple[int, int] | None, firmware: str, mixed: bool, uploads: bool
) -> None:
    model = _lamp(firmware, "1.00.00", protocol)
    assert model.scenes is not None
    assert model.scenes.uploads is uploads
    intent = PaletteDiy(((0, 0), (1, 0)), 50, ((255, 0, 0),), combined=True, code=17)
    if mixed:
        assert frames(model, intent)
    else:
        with pytest.raises(ValueError, match="palette"):
            frames(model, intent)


@pytest.mark.parametrize(
    "lamp",
    [replace(lamp_for("H6159"), name="GBK_H6159_EEFF", advertised={0x8803: bytes([0xEC, 0, 1, 1])})],
    indirect=True,
)
async def test_an_unlisted_gbk_id_runs_the_name_chosen_controller(hass, hass_client, lamp, setup_entry) -> None:
    entry = await setup_entry("H6159", data={"model": "H6159"})
    coordinator = (await get_diagnostics_for_config_entry(hass, hass_client, entry))["coordinator"]
    assert coordinator["advertised"]["pair"] == [1, 1]
    assert coordinator["decision"].startswith("NameChosen")
    assert coordinator["missing"] == []
    model = entry.runtime_data.device.identity.current
    assert frames(model, Colour((0xFF, 0x61, 0x00)))[-1][:3] == bytes([0x33, 5, 0x02])
