"""Which rules each product's advertisement selects."""

import pytest

from custom_components.ha_govee_led_ble.models.identity import (
    Advertised,
    NameChosen,
    ProtocolRules,
    Rejected,
    RejectReason,
)
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.advertisement import ProtocolId


def _decision(sku: str, name: str, pair: ProtocolId | None) -> object:
    return MODELS[sku].identify(Advertised(f"{name}{sku}_ABCD" if name.endswith("_") else name, pair, settled=True))


@pytest.mark.parametrize(
    ("sku", "name", "pair", "expected"),
    [
        ("H60A6", "Govee_", ProtocolId(2, 1), Rejected(RejectReason.UNSUPPORTED_PROTOCOL_ID)),
        ("H60A6", "Govee_", ProtocolId(1, 4), ProtocolRules(ProtocolId(1, 4), "1/4")),
        ("H6195", "Govee_", None, Rejected(RejectReason.MISSING_PROTOCOL_ID)),
        ("H613B", "Govee_", ProtocolId(65535, 255), ProtocolRules(ProtocolId(65535, 255), "65535/255")),
        ("H6102", "Govee_", None, NameChosen()),
        ("H6102", "Govee_", ProtocolId(3, 1), Rejected(RejectReason.UNSUPPORTED_PROTOCOL_ID)),
        ("H6102", "GBK_", None, Rejected(RejectReason.MISSING_PROTOCOL_ID)),
        ("H6102", "GVH6102_ABCD", ProtocolId(3, 1), NameChosen()),
        ("H6102", "GVH6102ABCD", None, Rejected(RejectReason.UNSUPPORTED_NAME)),
        ("H6138", "GBK_", ProtocolId(10, 2), ProtocolRules(ProtocolId(10, 2), "10/2")),
        ("H6138", "GBK_", ProtocolId(11, 1), Rejected(RejectReason.UNSUPPORTED_PROTOCOL_ID)),
        ("H6138", "GBK_", ProtocolId(9, 1), NameChosen(ProtocolId(9, 1))),
        ("H6139", "GBK_", ProtocolId(10, 0), NameChosen(ProtocolId(10, 0))),
        ("H6138", "Govee_", ProtocolId(10, 1), NameChosen()),
        ("H6159", "GBK_", ProtocolId(2, 1), ProtocolRules(ProtocolId(2, 1), "2/1")),
        ("H6159", "GBK_", ProtocolId(3, 1), NameChosen(ProtocolId(3, 1))),
        ("H6182", "GBK_", ProtocolId(3, 1), Rejected(RejectReason.UNSUPPORTED_PROTOCOL_ID)),
        ("H6182", "Govee_", None, NameChosen()),
        ("H6181", "GBK_", ProtocolId(10, 2), ProtocolRules(ProtocolId(10, 2), "10/2")),
        ("H6181", "GV6181ABCD", None, NameChosen()),
        ("H6179", "Govee_", ProtocolId(11, 1), Rejected(RejectReason.UNSUPPORTED_PROTOCOL_ID)),
        ("H6179", "GBK_", ProtocolId(2, 1), Rejected(RejectReason.UNSUPPORTED_PROTOCOL_ID)),
        ("H6008", "Govee_", ProtocolId(2, 1), ProtocolRules(ProtocolId(2, 1), "2/1")),
        ("H6008", "Govee_H6009_ABCD", ProtocolId(2, 1), ProtocolRules(ProtocolId(2, 1), "2/1")),
    ],
)
def test_identity_witnesses(sku, name, pair, expected) -> None:
    assert _decision(sku, name, pair) == expected


@pytest.mark.parametrize("sku", sorted(MODELS))
def test_every_listed_id_resolves_its_rules(sku: str) -> None:
    product = MODELS[sku]
    for protocol in product.protocols:
        kind, code = map(int, protocol.split("/"))
        decisions = [
            product.identify(Advertised(f"{prefix}_{sku}_ABCD", ProtocolId(kind, code))) for prefix in ("Govee", "GBK")
        ]
        chosen = next(each for each in decisions if isinstance(each, ProtocolRules))
        assert chosen.rules == protocol
        assert (
            product.resolve(
                product.identified(
                    Advertised(f"{'Govee' if decisions[0] == chosen else 'GBK'}_{sku}_ABCD", chosen.reported)
                )
            ).unit.protocol
            == protocol
        )
