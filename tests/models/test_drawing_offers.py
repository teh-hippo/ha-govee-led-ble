"""What particular lamps offer in the drawing editor."""

from custom_components.ha_govee_led_ble.studio.projection import catalogue
from tests.models.variants import variants


def test_gradient_areas_and_copying_to_all_layers_are_the_lamps_own() -> None:
    drawings = {sku: offered["drawing"] for sku, model in variants() if "drawing" in (offered := catalogue(model))}

    assert len(drawings["H7046"]["gradient"]["areas"]) == 2
    shapes = [direction["shape"] for direction in drawings["H60A6"]["gradient"]["areas"][0]["directions"]]
    assert shapes == ["gamma_groups"] * 6 + ["along_line"]
    assert {sku for sku, drawing in drawings.items() if drawing["apply_to_all"]} == {"H70B1"}
