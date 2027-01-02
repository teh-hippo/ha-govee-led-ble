from dataclasses import replace

import pytest

from custom_components.ha_govee_led_ble.models.identity import NameChosen, discovery_sku
from custom_components.ha_govee_led_ble.models.product import Resolved
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.advertisement import ProtocolId
from custom_components.ha_govee_led_ble.protocol.transport import xor_checksum
from custom_components.ha_govee_led_ble.runtime import status
from custom_components.ha_govee_led_ble.runtime.identity import Identity, IdentityUnresolvedError
from custom_components.ha_govee_led_ble.runtime.intents import Brightness, ColourTemp, Scene, frames
from tests.fake_lamp import Domain, lamp_for

MODEL = MODELS["H6182"]


def _identity(name: str, protocol: ProtocolId | None, firmware: str = "2.04.00", hardware: str = "2.01.00") -> Identity:
    identity = Identity(MODEL)
    identity.observe(protocol, name)
    identity.settle()
    identity.update({"firmware": firmware, "hardware": hardware})
    return identity


def _lamp(name: str, protocol: ProtocolId | None, firmware: str = "2.04.00", hardware: str = "2.01.00") -> Resolved:
    identity = _identity(name, protocol, firmware, hardware)
    assert not identity.missing
    return identity.current


def _sent(model: Resolved, intent: Brightness | ColourTemp | Scene) -> list[str]:
    return [frame.hex() for frame in frames(model, intent)]


def _hex(payload: str) -> str:
    data = bytes.fromhex(payload).ljust(19, b"\x00")
    return (data + bytes((xor_checksum(data),))).hex()


@pytest.mark.parametrize(
    "name",
    [
        "ihoment_H6182_1234",
        "Govee_H6182_1234",
        "Minger_H6182_1234",
        "GVH6182_1234",
        "GV61821234",
        "GV6182_1234",
        "GV6182_ABC",
    ],
)
def test_a_non_gbk_name_opens_the_name_chosen_controller_whatever_id_it_advertises(name: str) -> None:
    model = _lamp(name, ProtocolId(2, 1))
    assert model.music is not None and [mode.slug for mode in model.music.modes] == ["dynamic"]
    assert model.scenes is not None and not model.scenes.uploads
    assert _sent(model, Scene("dusk")) == [_hex("3305047b")]


def test_only_a_gbk_name_supplies_the_protocol_id() -> None:
    model = _lamp("GBK_H6182_1234", ProtocolId(2, 1))
    assert model.music is not None and [mode.slug for mode in model.music.modes] == [
        "dynamic",
        "soft",
        "bloom",
        "shiny",
    ]


@pytest.mark.parametrize(
    ("name", "protocol"),
    [("GBK_H6182_1234", None), ("GVH_H6182_1234", ProtocolId(2, 1)), ("", ProtocolId(2, 1)), ("Govee_", None)],
)
def test_a_name_the_reference_would_not_admit_leaves_the_lamp_waiting(name: str, protocol: ProtocolId | None) -> None:
    assert _identity(name, protocol).missing


@pytest.mark.parametrize("pair", [ProtocolId(1, 1), ProtocolId(2, 0)])
def test_a_pair_below_the_minimum_cannot_select_a_gbk_controller(pair: ProtocolId) -> None:
    with pytest.raises(IdentityUnresolvedError, match="unsupported protocol ID"):
        _ = _identity("GBK_H6182_1234", pair).current
    assert _sent(_lamp("Govee_H6182_1234", pair, hardware="1.00.01"), Brightness(50)) == [_hex("330488")]


def test_the_2_1_controller_sends_a_percentage_even_on_a_telink_board() -> None:
    assert _sent(_lamp("GBK_H6182_1234", ProtocolId(2, 1), "1.03.00", "1.00.00"), Brightness(50)) == [_hex("330432")]
    assert _sent(_lamp("Govee_H6182_1234", None, "1.03.00", "1.00.00"), Brightness(50)) == [_hex("330488")]


def test_a_colour_temperature_carries_its_own_colour() -> None:
    model = _lamp("GBK_H6182_1234", ProtocolId(2, 1))
    assert _sent(model, ColourTemp(2000)) == [_hex("33050dff8d0b07d0ff8d0b")]


@pytest.mark.parametrize("tag", ["02", "0d"])
@pytest.mark.parametrize(
    ("payload", "name_chosen", "temperature", "advertised"),
    [
        ("112233ffff445566", (17, 34, 51), -1, (68, 85, 102)),
        ("11223301ffeede00", 5500, 511, 511),
        ("1122330001445566", (17, 34, 51), 1, 1),
    ],
)
def test_controller_selects_colour_reply_layout(tag, payload, name_chosen, temperature, advertised) -> None:
    reply = bytes.fromhex(_hex(f"aa05{tag}{payload}"))
    for name, number, colour in (("Govee", None, name_chosen), ("GBK", temperature, advertised)):
        model = _lamp(f"{name}_H6182_1234", ProtocolId(2, 1))
        assert status.decode(model, reply) == status.Reply(
            ("colour_mode", 0), {"mode": ("static", number), ("colour", 1): colour}
        )


@pytest.mark.parametrize(
    "lamp", [replace(lamp_for("H6182"), name="ihoment_H6182_EEFF"), lamp_for("H6182")], indirect=True
)
async def test_setup_selects_controller_from_discovery_not_entry_title(lamp, setup_entry) -> None:
    entry = await setup_entry("H6182", data={"model": "H6182"})
    identity = entry.runtime_data.device.identity
    assert not identity.missing
    expected = "330432" if lamp.speaks.name.startswith("GBK_") else "330488"
    assert _sent(identity.current, Brightness(50)) == [_hex(expected)]


@pytest.mark.parametrize("lamp", [replace(lamp_for("H6182"), name="ihoment_H6182_EEFF", advertised={})], indirect=True)
async def test_name_chosen_setup_with_no_firmware_reply_keeps_its_controls(lamp, setup_entry) -> None:
    lamp.drop[Domain.firmware] = 10
    entry = await setup_entry("H6182", data={"model": "H6182"})
    identity = entry.runtime_data.device.identity
    assert identity.firmware is None and not identity.missing
    assert lamp.drop[Domain.firmware] == 9
    assert _sent(identity.current, Brightness(50)) == [_hex("330488")]
    assert _sent(identity.current, ColourTemp(2000)) == [_hex("330502ffffff01ff8d0b")]


def test_name_chosen_profile_does_not_relax_other_identity_requirements() -> None:
    identity = Identity(MODEL)
    identity.observe(None, "Govee_H6182_EEFF")
    identity.settle()
    assert identity.missing
    identity.hardware = "1.00.01"
    assert not identity.missing
    identity.observe(ProtocolId(2, 1), "GBK_H6182_EEFF")
    assert identity.missing


@pytest.mark.parametrize(
    "name",
    [
        "GBK_",
        "GBK_H6182_",
        "GBK_H6181_1234",
        "GBK_H6182_1234_extra",
        "ihoment_H6182_",
        "Govee_H6182_1234_extra",
        "GVH6182_",
        "GV6182",
        "GV6182A",
        "GV6182_A",
    ],
)
def test_invalid_name_cannot_establish_or_replace_a_profile(name: str) -> None:
    assert _identity(name, ProtocolId(2, 1)).missing
    identity = _identity("GBK_H6182_1234", ProtocolId(2, 1))
    chosen = identity.decision
    identity.observe(None, name)
    assert identity.decision == chosen if discovery_sku(name) is None else identity.missing


@pytest.mark.parametrize("found", [None, ProtocolId(2, 1)])
def test_complete_non_gbk_name_supersedes_established_protocol_id(found) -> None:
    identity = _identity("GBK_H6182_1234", ProtocolId(2, 1), hardware="1.00.01")
    assert _sent(identity.current, Brightness(50)) == [_hex("330432")]
    identity.observe(found, "ihoment_H6182_1234")
    identity.settle()
    assert isinstance(identity.decision, NameChosen) and not identity.missing
    assert _sent(identity.current, Brightness(50)) == [_hex("330488")]
    identity.observe(ProtocolId(2, 1), "GBK_H6182_1234")
    assert _sent(identity.current, Brightness(50)) == [_hex("330432")]


@pytest.mark.parametrize(
    ("name", "protocol", "firmware", "hardware", "payload", "inline"),
    [
        (
            "ihoment_H6182_1234",
            None,
            "1.00.00",
            "1.00.01",
            "aa 05 03 01 32 ff 00 00",
            status.InlineMusicObservation(
                50, (255, 0, 0), complete=True, style=0, zero_is_calm=False, forgets_colour=False
            ),
        ),
        (
            "ihoment_H6182_1234",
            None,
            "1.00.00",
            "1.00.01",
            "aa 05 03 00 64",
            status.InlineMusicObservation(100, None, complete=True, style=0, zero_is_calm=False, forgets_colour=False),
        ),
        (
            "GBK_H6182_1234",
            ProtocolId(2, 1),
            "2.04.00",
            "2.01.00",
            "aa 05 03 01 32 ff 00 00",
            status.InlineMusicObservation(50, None, style=1, complete=True, zero_is_calm=False, forgets_colour=False),
        ),
    ],
)
def test_single_music_reply_reads_through_its_selector(name, protocol, firmware, hardware, payload, inline) -> None:
    reply = status.decode(_lamp(name, protocol, firmware, hardware), bytes.fromhex(_hex(payload)))

    assert isinstance(reply, status.Reply)
    assert reply.fields["mode"] == ("music", inline.style)
    assert reply.inline_music == inline


@pytest.mark.parametrize("pair", [ProtocolId(2, 2), ProtocolId(3, 1), ProtocolId(10, 3)])
def test_later_gbk_ids_use_the_same_brightness_command(pair: ProtocolId) -> None:
    model = _lamp("GBK_H6182_1234", pair, "1.03.00", "1.00.00")
    assert _sent(model, Brightness(50)) == [_hex("330432")]
