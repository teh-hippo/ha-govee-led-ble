"""Controller selection at the boundary between advertisements and product declarations."""

from collections.abc import Iterator
from dataclasses import replace

import pytest

from custom_components.ha_govee_led_ble.models.identity import (
    Advertised,
    AwaitAdvertisement,
    NameChosen,
    ProtocolRules,
    Rejected,
    RejectReason,
)
from custom_components.ha_govee_led_ble.models.product import Declaration, Operations, Reports, Specification, Unit
from custom_components.ha_govee_led_ble.models.status import Read, exactly_one
from custom_components.ha_govee_led_ble.protocol.advertisement import ProtocolId
from custom_components.ha_govee_led_ble.runtime.identity import Identity, IdentityChangedError, IdentityUnresolvedError
from tests.identified import synthetic
from tests.lamps.connection import PLAIN

LISTED = ProtocolId(10, 1)
UNLISTED = ProtocolId(11, 1)
NAME = "Govee_H0000_ABCD"
NO_ID = {0x8800: bytes.fromhex("ec000a01")}


def _advertising(*ids: ProtocolId) -> dict[int, bytes]:
    return {0x8803 - n: bytes([0xEC, *kind.to_bytes(2), code]) for n, (kind, code) in enumerate(ids)}


def _describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.brightness),
        confirm_rgb=None,
        confirm_white=None,
        confirm_power=read.power,
        power_is_on=exactly_one,
    )
    yield spec.layout(lights=12 if unit.protocol == "10/1" else 4)
    yield spec.reports(
        read.on_connect(Read.POWER, Read.BRIGHTNESS),
        read.polled(every_poll=(Read.POWER,), state=(Read.BRIGHTNESS,), segments=()),
    )


PRODUCT = synthetic("H0000", _describe, protocols=("1/1", "10/1"), connection=PLAIN)


def _identity() -> Identity:
    identity = Identity(PRODUCT)
    identity.update({"firmware": "1.06.10", "hardware": "1.00.05"})
    return identity


def test_listed_id_selects_its_rules_and_others_are_rejected() -> None:
    identity = _identity()
    identity.advertisement(_advertising(UNLISTED), NAME)
    assert identity.decision == Rejected(RejectReason.UNSUPPORTED_PROTOCOL_ID)
    with pytest.raises(IdentityUnresolvedError, match="unsupported protocol ID"):
        _ = identity.current
    identity.advertisement(_advertising(LISTED), NAME)
    assert identity.current.lights == 12


def test_missing_id_waits_for_the_active_scan_then_is_rejected() -> None:
    identity = _identity()
    identity.advertisement(NO_ID, NAME)
    assert identity.missing == ["protocol ID (from its advertisement)"]
    identity.settle()
    assert identity.decision == Rejected(RejectReason.MISSING_PROTOCOL_ID)
    assert identity.missing == ["missing protocol ID"]


@pytest.mark.parametrize(("ids", "lights"), [((LISTED, UNLISTED), 12), ((UNLISTED, LISTED), None)])
def test_first_record_wins(ids, lights) -> None:
    identity = _identity()
    identity.advertisement(_advertising(*ids), NAME)
    if lights is None:
        assert isinstance(identity.decision, Rejected)
    else:
        assert identity.current.lights == lights


def test_advert_without_id_keeps_the_pair_until_the_name_changes() -> None:
    identity = _identity()
    identity.advertisement(_advertising(LISTED), NAME)
    identity.advertisement({}, NAME)
    assert identity.current.lights == 12
    identity.advertisement({}, "GBK_H0000_ABCD")
    assert identity.protocol_id is None and identity.decision == AwaitAdvertisement()


def test_choice_change_refuses_further_writes_until_rebuilt() -> None:
    identity = _identity()
    identity.advertisement(_advertising(LISTED), NAME)
    guard = identity.guard(identity.choice_generation)
    guard()
    identity.advertisement(_advertising(LISTED), NAME)
    guard()
    identity.advertisement(_advertising(UNLISTED), NAME)
    with pytest.raises(IdentityChangedError):
        guard()
    identity.advertisement(_advertising(LISTED), NAME)
    with pytest.raises(IdentityChangedError):
        guard()
    identity.guard(identity.choice_generation)()


def test_resolve_admits_only_the_products_own_decision() -> None:
    identified = PRODUCT.identified(Advertised(NAME, LISTED, settled=True))
    assert PRODUCT.resolve(identified).lights == 12
    other = synthetic("H0000", _describe, protocols=("1/1", "10/1"), connection=PLAIN)
    with pytest.raises(IdentityUnresolvedError, match="did not make"):
        other.resolve(identified)
    with pytest.raises(IdentityUnresolvedError):
        PRODUCT.resolve(replace(identified, decision=ProtocolRules(LISTED, "2/1")))
    with pytest.raises(IdentityUnresolvedError):
        PRODUCT.resolve(replace(identified, decision=NameChosen(LISTED)))
    rejected = PRODUCT.identified(Advertised(NAME, UNLISTED, settled=True))
    with pytest.raises(IdentityUnresolvedError):
        PRODUCT.resolve(replace(rejected, decision=ProtocolRules(UNLISTED, "10/1")))
