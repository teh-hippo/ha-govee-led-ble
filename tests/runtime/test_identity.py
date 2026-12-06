"""Identity: one protocol ID per lamp; unlisted IDs work as the newest listed; setup waits for what is required."""

from dataclasses import replace

import pytest

from custom_components.ha_govee_led_ble.models.h617a import MODEL
from custom_components.ha_govee_led_ble.models.h618a import MODEL as H618A
from custom_components.ha_govee_led_ble.models.h6199 import MODEL as H6199
from custom_components.ha_govee_led_ble.models.vocab import (
    ACK,
    Cap,
    Case,
    Model,
    Read,
    Rule,
    Scenes,
    When,
    resolve,
)
from custom_components.ha_govee_led_ble.runtime.identity import Identity, ProtocolConflictError

LISTED, UNLISTED = (10, 1), (11, 1)
ON_LISTED, OTHERWISE = (Scenes("h617a", frozenset({n})) for n in (1, 0))
BY_PROTOCOL = replace(
    MODEL,
    rules=(
        Rule(
            "test: scene format by protocol ID",
            cases=(Case((When(protocol_ids=frozenset({LISTED})),), {"scenes": ON_LISTED}),),
            otherwise={"scenes": OTHERWISE},
        ),
    ),
)


STANDARD_LANGUAGE = {0x8803: bytes([0xEC, 0x00, 0x02, 0x01])}  # protocol 2/1
WIFI = {"wifi_firmware": "1.00.30", "wifi_hardware": "1.03.00"}
OLDER_LAMP = {0x8800: bytes.fromhex("ec000a01")}  # broadcast version 0 carries no protocol ID


def _advertising(*ids: tuple[int, int]) -> dict[int, bytes]:
    """Manufacturer data as HA keys it: company 0x88vv (broadcast version vv), then magic, type u2be, code."""
    if not ids:
        return OLDER_LAMP
    return {0x8803 - n: bytes([0xEC, *protocol_type.to_bytes(2), code]) for n, (protocol_type, code) in enumerate(ids)}


def _identified(model: Model = BY_PROTOCOL) -> Identity:
    identity = Identity(model)
    identity.update({"firmware": "1.06.10", "hardware": "1.00.05"})
    return identity


def test_a_rule_on_the_protocol_id_waits_for_an_advertisement() -> None:
    identity = _identified()

    assert identity.missing == ["protocol ID (from its advertisement)"]


def test_a_model_without_such_a_rule_does_not_wait() -> None:
    assert _identified(MODEL).missing == []


@pytest.mark.parametrize(
    ("advertised", "scenes", "experimental"),
    [
        pytest.param((), OTHERWISE, False, id="older-lamp-advertises-none"),
        pytest.param((LISTED,), ON_LISTED, False, id="listed"),
        pytest.param((UNLISTED,), ON_LISTED, True, id="unlisted-works-as-newest-listed"),
    ],
)
def test_rules_follow_the_advertised_protocol_id(advertised, scenes, experimental) -> None:
    identity = _identified()
    identity.advertisement(_advertising(*advertised))

    assert identity.missing == []
    assert (identity.current.scenes, identity.current.experimental) == (scenes, experimental)


def test_two_protocol_ids_at_once_refuse() -> None:
    identity = _identified()
    identity.advertisement(_advertising(LISTED, UNLISTED))

    with pytest.raises(ProtocolConflictError, match="10/1 and 11/1 at once"):
        _ = identity.current


def test_firmware_and_hardware_are_required_and_the_wifi_versions_are_not() -> None:
    identity = Identity(H6199)
    identity.advertisement(STANDARD_LANGUAGE)
    assert identity.missing == ["firmware version", "hardware version"]
    assert identity.current == H6199  # identity is still being read with the declared model

    identity.update({"firmware": "1.10.04", "hardware": "3.02.01"})

    assert identity.missing == []


def test_an_advertisement_without_manufacturer_data_is_an_older_lamp() -> None:
    identity = _identified()
    assert identity.current == BY_PROTOCOL  # identity is still being read with the declared model

    identity.advertisement({})

    assert identity.missing == []
    assert identity.current.scenes == OTHERWISE


def test_a_known_protocol_id_is_not_forgotten() -> None:
    identity = _identified()
    identity.advertisement(_advertising(LISTED))
    identity.advertisement(OLDER_LAMP)

    assert identity.current.scenes == ON_LISTED


def test_a_conflict_is_never_mistaken_for_unknown_identity() -> None:
    identity = _identified()
    identity.advertisement(_advertising(LISTED, UNLISTED))

    with pytest.raises(ProtocolConflictError):
        _ = identity.current


@pytest.mark.parametrize(
    ("identity", "evidence"),
    [
        pytest.param(("1.06.00", "1.00.02"), Read.SEGMENTS, id="pages-carry-brightness"),
        pytest.param(("1.05.00", "1.00.01"), ACK, id="colour-only-pages"),
    ],
)
def test_segment_brightness_is_confirmed_by_what_the_pages_carry(identity, evidence) -> None:
    assert resolve(H618A, *identity).evidence(Cap.SEGMENT_BRIGHTNESS) == evidence


def test_a_version_the_lamp_has_not_reported_holds_no_condition() -> None:
    identity = Identity(H6199)
    identity.update({"firmware": "1.10.04", "hardware": "3.02.01"})
    identity.advertisement(STANDARD_LANGUAGE)

    assert identity.current.video_registers == frozenset()  # they need the Wi-Fi versions
    identity.update(WIFI)
    assert identity.current.video_registers  # offered once the lamp reports them
