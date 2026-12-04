"""Identity: one protocol ID per lamp; unlisted IDs work as the newest listed; rules wait only for what they use."""

from dataclasses import replace

import pytest

from custom_components.ha_govee_led_ble.models.h617a import MODEL
from custom_components.ha_govee_led_ble.models.vocab import Case, Model, Rule, Scenes, When, apply_rules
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


def _advertising(*ids: tuple[int, int]) -> dict[int, bytes]:
    """Manufacturer data as HA keys it: company 0x88vv (broadcast version vv), then magic, type u2be, code."""
    return {0x8803 - n: bytes([0xEC, *protocol_type.to_bytes(2), code]) for n, (protocol_type, code) in enumerate(ids)}


def _identified(model: Model = BY_PROTOCOL) -> Identity:
    identity = Identity(model)
    identity.update({"firmware": "1.06.10", "hardware": "1.00.05"})
    return identity


def test_a_rule_on_the_protocol_id_waits_for_an_advertisement() -> None:
    identity = _identified()

    assert identity.missing == ["protocol ID (from its advertisement)"]
    with pytest.raises(ValueError, match="protocol ID unknown"):
        _ = identity.resolved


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
    assert (identity.resolved.scenes, identity.resolved.experimental) == (scenes, experimental)


def test_two_protocol_ids_at_once_refuse() -> None:
    identity = _identified()
    identity.advertisement(_advertising(LISTED, UNLISTED))

    with pytest.raises(ProtocolConflictError, match="10/1 and 11/1 at once"):
        _ = identity.resolved


def test_rules_need_firmware_and_hardware() -> None:
    with pytest.raises(ValueError, match="version unknown"):
        apply_rules(MODEL, "1.06.00", None)
