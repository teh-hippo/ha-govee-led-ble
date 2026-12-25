"""Controller selection at the boundary between advertisements, replies and product declarations."""

from collections.abc import Iterator

import pytest

from custom_components.ha_govee_led_ble.models.identity import AdvertisedProtocols, IdentityPolicy, product_identity
from custom_components.ha_govee_led_ble.models.product import (
    Declaration,
    Operations,
    Product,
    Reports,
    Specification,
    Unit,
)
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.advertisement import ProtocolId
from custom_components.ha_govee_led_ble.runtime.identity import Identity, ProtocolConflictError

LISTED = ProtocolId(10, 1)
UNLISTED = ProtocolId(11, 1)
OLDER_LAMP = {0x8800: bytes.fromhex("ec000a01")}


def _advertising(*ids: ProtocolId) -> dict[int, bytes]:
    return {0x8803 - n: bytes([0xEC, *kind.to_bytes(2), code]) for n, (kind, code) in enumerate(ids)}


def _describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.light(power=via.power, brightness=via.percent)
    if unit.protocol == "10/1":
        yield spec.layout(lights=12 if unit.advertised else 8)
    else:
        yield spec.layout(lights=4)


class _AdvertisedFirst(IdentityPolicy):
    def needs_protocol_query(self, observed: AdvertisedProtocols | None) -> bool:
        return not (observed and observed.ids)


def _identity(**options) -> Identity:
    policy = product_identity(protocols=("1/1", "10/1"), **options)
    identity = Identity(Product("H0000", policy, _describe))
    identity.update({"firmware": "1.06.10", "hardware": "1.00.05"})
    return identity


@pytest.mark.parametrize("ids", [(), (UNLISTED,), (LISTED, UNLISTED)])
def test_strict_controller_rejects_missing_unlisted_and_conflicting_ids(ids) -> None:
    identity = _identity(listed_only=True)
    identity.advertisement(_advertising(*ids))
    with pytest.raises(ProtocolConflictError):
        _ = identity.current
    identity.advertisement(_advertising(LISTED))
    assert identity.current.lights == 12


def test_unknown_is_not_an_observed_original_controller() -> None:
    identity = _identity()
    assert identity.missing == ["protocol ID (from its advertisement)"]
    identity.advertisement({})
    assert not identity.missing
    assert identity.current.lights == 4


def test_unlisted_controller_uses_newest_route_without_changing_reported_id() -> None:
    identity = _identity()
    identity.advertisement(_advertising(UNLISTED))
    assert identity.protocol_id == UNLISTED
    assert identity.selection.unlisted
    assert identity.current.lights == 12
    identity.advertisement(OLDER_LAMP)
    assert identity.protocol_id == UNLISTED


def test_conflicting_ids_cannot_select_a_fallback() -> None:
    identity = _identity()
    identity.advertisement(_advertising(LISTED, UNLISTED))
    with pytest.raises(ProtocolConflictError, match="10/1 and 11/1 at once"):
        _ = identity.current


@pytest.mark.parametrize("sku", sorted(MODELS))
def test_listed_controllers_survive_an_incomplete_scan(sku: str) -> None:
    model = MODELS[sku]
    policy = model.identity
    for pair in policy.protocol_ids:
        prefixes = next((names for names, ids in policy.protocol_routes if pair in ids), policy.protocol_id_names)
        name = f"{(prefixes or ('ihoment_',))[0]}{sku}_ABCD"
        identity = Identity(model)
        identity.advertisement(_advertising(pair), name)
        if identity.needs_protocol_query:
            assert identity.protocol_id is None and identity.missing
            identity.update({"protocol_id": str(pair)})
        assert identity.protocol_id == pair
        identity.advertisement({}, name)
        assert identity.selection.effective == pair
        assert not identity.selection.unlisted


def test_same_id_from_advertisement_supersedes_query_and_invalidates_resolution() -> None:
    identity = _identity(query="protocol_id", listed_only=True, policy=_AdvertisedFirst)
    identity.advertisement(OLDER_LAMP)
    assert identity.missing == ["protocol ID"]
    identity.update({"protocol_id": "10/1"})
    assert not identity.missing
    assert identity.current.lights == 8
    identity.advertisement(_advertising(LISTED))
    assert identity.current.lights == 12
    identity.advertisement({})
    identity.update({"protocol_id": "11/1"})
    assert identity.protocol_advertised and not identity.needs_protocol_query
    assert identity.protocol_id == LISTED


@pytest.mark.parametrize("ids", [(UNLISTED,), (LISTED, UNLISTED)])
def test_invalid_advertisement_cannot_be_masked_by_a_fallback_reply(ids) -> None:
    identity = _identity(query="protocol_id", listed_only=True, policy=_AdvertisedFirst)
    identity.update({"protocol_id": "10/1"})
    identity.advertisement(_advertising(*ids))
    with pytest.raises(ProtocolConflictError):
        _ = identity.current


def test_query_only_policy_ignores_conflicting_advertised_ids() -> None:
    identity = _identity(query="protocol_id", listed_only=True)
    identity.advertisement(_advertising(LISTED, UNLISTED))
    assert identity.missing == ["protocol ID"]
    identity.update({"protocol_id": "10/1"})
    assert identity.current.lights == 8


def test_named_controller_waits_but_original_name_ignores_unrelated_ids() -> None:
    identity = _identity(named=("GBK_",), listed_only=True)
    identity.advertisement({}, "GBK_H0000_ABCD")
    assert identity.missing
    identity.advertisement(_advertising(LISTED), "ihoment_H0000_ABCD")
    assert not identity.missing
    assert identity.current.lights == 4


def test_routed_controller_needs_matching_name_and_id() -> None:
    identity = _identity(required_names=("GBK_",), listed_only=True)
    for name, data in (("GBK_H0000_ABCD", {}), ("GBK_H9999_ABCD", _advertising(LISTED))):
        identity.advertisement(data, name)
        assert identity.missing
        with pytest.raises(ProtocolConflictError):
            _ = identity.current
    identity.advertisement(_advertising(LISTED), "GBK_H0000_ABCD")
    assert not identity.missing
    assert identity.current.lights == 12
