import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import ProtocolId, resolve
from custom_components.ha_govee_led_ble.runtime.identity import Identity

SKUS = ("H6102", "H6117", "H6125", "H6127")


@pytest.mark.parametrize("sku", SKUS)
@pytest.mark.parametrize(
    ("prefix", "supplies_id"),
    [("ihoment_", True), ("Govee_", True), ("Minger_", True), ("GBK_", True), ("GVH", False), ("GV", False)],
)
def test_only_the_names_the_reference_parses_supply_the_protocol_id(sku: str, prefix: str, supplies_id: bool) -> None:
    identity = Identity(MODELS[sku])
    pair = max(MODELS[sku].protocol_ids)
    name = f"{prefix}{sku[1:] if prefix.startswith('GV') else sku}_EEFF"
    identity.observe_advertisement(frozenset({pair}), name)
    identity.firmware, identity.hardware = "1.03.01", "1.00.03"
    assert identity.missing == []
    expected = resolve(MODELS[sku], "1.03.01", "1.00.03", pair if supplies_id else None, advertised=True)
    assert identity.current == expected


def test_a_restored_legacy_pair_still_applies() -> None:
    identity = Identity(MODELS["H6102"])
    identity.configure({"h6102_app_firmware": "1.01.19", "h6102_app_hardware": "1.00.03", "h6102_pact": "10/1"})
    assert identity.protocol_id == ProtocolId(10, 1)
