"""Identity: one protocol ID per lamp; unlisted IDs work as the newest listed; rules wait only for what they use."""

from dataclasses import replace

import pytest

from custom_components.ha_govee_led_ble.models.h617a import MODEL
from custom_components.ha_govee_led_ble.models.h618a import MODEL as H618A
from custom_components.ha_govee_led_ble.models.h6199 import MODEL as H6199
from custom_components.ha_govee_led_ble.models.vocab import (
    ACK,
    Cap,
    Case,
    IdentityValue,
    Model,
    Read,
    Rule,
    Scenes,
    When,
)
from custom_components.ha_govee_led_ble.runtime.identity import Identity, ProtocolConflictError
from tests.rules import apply_rules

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
    assert [value for _rule, value in identity.resolution.pending] == [IdentityValue.PROTOCOL_ID]


def test_a_model_without_such_a_rule_does_not_wait() -> None:
    assert _identified(MODEL).missing == []


def test_setup_waits_only_for_what_the_model_says_it_needs() -> None:
    versions = frozenset({IdentityValue.FIRMWARE, IdentityValue.HARDWARE})
    identity = _identified(replace(BY_PROTOCOL, setup_needs=versions))

    assert identity.missing == []
    assert identity.current.scenes == BY_PROTOCOL.scenes  # the undecided rule leaves its setting as declared
    assert [model.scenes for model in identity.resolution.candidates] == [OTHERWISE, ON_LISTED]  # none, then 10/1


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


def test_rules_need_firmware_and_hardware() -> None:
    with pytest.raises(ValueError, match="version unknown"):
        apply_rules(MODEL, "1.06.00", None)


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
    assert apply_rules(H618A, *identity).evidence(Cap.SEGMENT_BRIGHTNESS) == evidence


STANDARD_LANGUAGE = {0x8803: bytes([0xEC, 0x00, 0x02, 0x01])}  # protocol 2/1
WIFI = {"wifi_firmware": "1.00.30", "wifi_hardware": "1.03.00"}


def test_a_condition_already_false_decides_a_rule_whatever_is_unknown() -> None:
    identity = Identity(H6199)
    identity.update({"hardware": "3.04.01", **WIFI})
    identity.advertisement(STANDARD_LANGUAGE)

    # Hardware 3.04.x takes no scene uploads at any firmware: the language rule is decided without it.
    assert identity.current.video_sound_effects is False
    pending = [rule.mirrors for rule, _value in identity.resolution.pending]
    assert not any(mirrors.startswith("language") for mirrors in pending)


def test_only_outcomes_some_identity_can_reach_are_candidates() -> None:
    identity = Identity(H6199)
    identity.update({"hardware": "3.02.01", **WIFI})
    identity.advertisement(STANDARD_LANGUAGE)

    candidates = identity.resolution.candidates
    assert {model.commands.writers for model in candidates} == {H6199.commands.writers}  # never the early language
    assert all(Cap.BRIGHTNESS in model.caps for model in candidates)
    # Firmware decides scene uploads and the group's one brightness together: no identity has the second alone.
    reach = {(model.video_sound_effects, model.dreamview_same_brightness) for model in candidates}
    assert reach == {(False, False), (True, False), (True, True)}
