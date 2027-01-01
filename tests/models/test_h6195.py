"""H6195 whole-strip reports and controller selection."""

from dataclasses import replace

import pytest
from homeassistant.config_entries import ConfigEntryState

from custom_components.ha_govee_led_ble.models.product import Resolved
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import ACK, Control, Register
from custom_components.ha_govee_led_ble.protocol.advertisement import ProtocolId
from custom_components.ha_govee_led_ble.protocol.transport import xor_checksum
from custom_components.ha_govee_led_ble.runtime import status
from custom_components.ha_govee_led_ble.runtime.identity import Identity
from custom_components.ha_govee_led_ble.runtime.intents import (
    Brightness,
    Colour,
    ColourTemp,
    MusicIntent,
    Scene,
    SetRegister,
    evidence,
    frames,
)
from tests.conftest import call
from tests.fake_lamp import lamp_for
from tests.identified import resolve_for

MODEL = MODELS["H6195"]


def _strip(firmware: str, hardware: str, pair: tuple[int, int]) -> Resolved:
    return resolve_for(MODEL, firmware=firmware, hardware=hardware, protocol=str(ProtocolId(*pair)))


def _packet(prefix: str) -> bytes:
    body = bytes.fromhex(prefix).ljust(19, b"\x00")
    return body + bytes([xor_checksum(body)])


@pytest.mark.parametrize("pair", [(1, 1), (1, 2), (2, 1)])
def test_advertised_picker_sends_the_white_rgb_in_both_fields(pair: tuple[int, int]) -> None:
    model = _strip("1.07.01", "1.00.01", pair)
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
    identity.observe((2, 1), "Govee_H6195_EEFF")
    identity.update({"firmware": firmware, "hardware": hardware})
    model = identity.current
    assert frames(model, MusicIntent("soft", 37, colour=(17, 34, 51))) == [_packet("33 05 13 01 25 00 01 11 22 33")]
    reply = status.decode(model, _packet("aa 05 13 01 25 00 01 11 22 33"))
    assert isinstance(reply, status.Reply)
    assert reply.fields["mode"] == ("music", 1 if palette else 0)
    assert reply.inline_music == status.InlineMusicObservation(
        37, (17, 34, 51), style=int(palette), complete=True, zero_is_calm=False, forgets_colour=False
    )
    assert model.music is not None
    modes = [mode.slug for mode in model.music.modes]
    assert modes == (["dynamic", "soft", "bloom", "shiny"] if palette else ["dynamic", "soft"])
    if palette:
        upload, *rest = frames(model, MusicIntent("bloom", 37))
        assert upload.startswith(bytes.fromhex("a3 00 01 02 41 30"))
        assert rest[-1] == _packet("33 05 13 30 25")


def test_music_aliases_use_the_picker_layout_not_the_selector() -> None:
    fw_1_06_99 = _strip("1.06.99", "1.00.01", (1, 1))
    later = _strip("2.04.00", "2.01.00", (2, 1))
    for selector in ("03", "0c", "0e", "11", "13"):
        soft = status.decode(fw_1_06_99, _packet(f"aa 05 {selector} 01 25 01 11 22 33"))
        assert isinstance(soft, status.Reply)
        assert soft.inline_music == status.InlineMusicObservation(
            37, (17, 34, 51), complete=True, style=0, zero_is_calm=False, forgets_colour=False
        )
        unknown = status.decode(later, _packet(f"aa 05 {selector} ff 25 00 02 11 22 33"))
        assert isinstance(unknown, status.Reply)
        assert unknown.fields["mode"] == ("music", 255)
        assert unknown.inline_music == status.InlineMusicObservation(
            37, (17, 34, 51), style=255, complete=True, zero_is_calm=False, forgets_colour=False
        )


@pytest.mark.parametrize(
    ("lamp", "level"),
    [
        (replace(lamp_for("H6195"), advertised={0x8803: bytes.fromhex("ec 00 01 01")}), 254),
        (replace(lamp_for("H6195"), advertised={0x8803: bytes.fromhex("ec 00 02 01")}), 100),
    ],
    indirect=["lamp"],
)
async def test_advertised_controller_needs_no_protocol_query(hass, setup_entry, lamp, level) -> None:
    entry = await setup_entry(MODEL.sku)
    assert entry.state is ConfigEntryState.LOADED
    await entry.runtime_data.device.link.release()
    await call(hass, "light.govee_h6195", brightness=255)
    assert _packet("aa ef") not in lamp.written
    assert lamp.brightness == level


def test_advertised_brightness_uses_percentages_in_both_directions() -> None:
    model = _strip("2.04.00", "2.01.00", (2, 1))
    assert frames(model, Brightness(50)) == [_packet("33 04 32")]
    for prefix, expected in (("aa 04 32", 50), ("aa 04 00", 0), ("ee 20 00", 1), ("aa 04 ff", 100)):
        reply = status.decode(model, _packet(prefix))
        assert isinstance(reply, status.Reply) and reply.fields["brightness"] == expected


@pytest.mark.parametrize("pair", [(1, 1), (1, 2)])
@pytest.mark.parametrize(
    ("firmware", "hardware", "palette"),
    [("1.06.99", "1.00.01", False), ("1.07.00", "1.00.01", True), ("1.07.00", "2.00.00", False)],
)
def test_styled_music_reply_by_controller(pair, firmware, hardware, palette) -> None:
    model = _strip(firmware, hardware, pair)
    incomplete = status.InlineMusicObservation(
        37, None, complete=False, style=0, zero_is_calm=False, forgets_colour=False
    )
    soft = status.decode(model, _packet("aa 05 0e 01 25 01 11 22 33"))
    bloom = status.decode(model, _packet("aa 05 0e 30 25"))
    assert isinstance(soft, status.Reply) and isinstance(bloom, status.Reply)
    assert soft.inline_music == (
        incomplete
        if palette
        else status.InlineMusicObservation(
            37, (17, 34, 51), complete=True, style=0, zero_is_calm=False, forgets_colour=False
        )
    )
    assert bloom.inline_music == (incomplete if palette else None)


@pytest.mark.parametrize(
    ("firmware", "hardware", "pair", "gap"),
    [
        ("1.07.00", "1.00.01", (1, 1), 0.3),
        ("1.07.00", "1.00.01", (1, 2), 0.3),
        ("1.06.99", "1.00.01", (1, 1), 0.0),
        ("1.07.00", "2.00.00", (1, 2), 0.0),
        ("2.04.00", "2.01.00", (2, 1), 0.0),
        ("2.03.99", "2.01.00", (2, 1), 0.0),
    ],
)
def test_music_waits_before_each_write_only_on_the_name_listed_bloom_controller(firmware, hardware, pair, gap) -> None:
    music = _strip(firmware, hardware, pair).music_spec
    assert music is not None and music.before_write_interval == gap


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
    assert evidence(model, Colour((255, 0, 0))) is evidence(model, ColourTemp(9000)) == ACK


def test_scene_activation_changes_at_the_controller_boundary() -> None:
    for pair in ((1, 1), (2, 1)):
        assert frames(_strip("1.02.99", "1.00.01", pair), Scene("movie")) == [_packet("33 05 04 04 00")]
    with pytest.raises(ValueError, match="needs a scene format"):
        frames(_strip("1.02.99", "1.00.01", (1, 1)), Scene("dusk"))
    below_1_03_00_type_2 = _strip("1.02.99", "1.00.01", (2, 1))
    assert frames(below_1_03_00_type_2, Scene("sunrise")) == [_packet("33 05 04 00 00")]
    assert frames(below_1_03_00_type_2, Scene("dusk")) == [_packet("33 05 04 7b 00")]
    with pytest.raises(ValueError, match="scene"):
        frames(_strip("1.02.99", "1.00.01", (1, 1)), Scene("sunrise"))
    for firmware, pair in (("1.03.00", (1, 1)), ("1.02.99", (1, 2)), ("1.03.00", (2, 1))):
        model = _strip(firmware, "1.00.01", pair)
        upload, *rest = frames(model, Scene("dusk"))
        assert upload[:5] == bytes.fromhex("a3 00 01 02 01")
        assert rest[-1] == _packet("33 05 04 7b 00")


@pytest.mark.parametrize("pair", ["1/1", "1/2", "2/1"])
def test_no_power_on_behaviour(pair) -> None:
    model = resolve_for(MODEL, firmware="2.04.00", hardware="2.01.00", protocol=pair)
    assert Control.POWER_ON_BEHAVIOUR not in model.controls
    with pytest.raises(ValueError, match="power on behaviour"):
        frames(model, SetRegister(Register.POWER_ON_BEHAVIOUR, 0))
