import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.runtime.identity import Identity
from tests.identified import protocol_ids

SKUS = ("H6102", "H6117", "H6125", "H6127")


@pytest.mark.parametrize("sku", SKUS)
@pytest.mark.parametrize(
    ("prefix", "supplies_id"),
    [("ihoment_", True), ("Govee_", True), ("Minger_", True), ("GBK_", True), ("GVH", False), ("GV", False)],
)
def test_only_the_names_the_reference_parses_supply_the_protocol_id(sku: str, prefix: str, supplies_id: bool) -> None:
    identity = Identity(MODELS[sku])
    pair = max(protocol_ids(MODELS[sku]))
    name = f"{prefix}{sku[1:] if prefix.startswith('GV') else sku}_EEFF"
    identity.observe(pair, name)
    identity.firmware, identity.hardware = "1.03.01", "1.00.03"
    assert identity.missing == []
    unit = identity.current.unit
    assert unit.name_chosen is not supplies_id
    assert not supplies_id or unit.protocol == str(pair)
