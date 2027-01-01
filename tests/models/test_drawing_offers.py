"""What particular lamps offer in the drawing editor."""

from custom_components.ha_govee_led_ble.studio.projection import catalogue
from tests.models.variants import variants


def test_gradient_areas_and_copying_to_all_layers_are_the_lamps_own() -> None:
    drawings = {sku: offered["drawing"] for sku, model in variants() if "drawing" in (offered := catalogue(model))}

    assert [area["smallest"] for area in drawings["H7046"]["gradient"]["areas"]] == [[3, 3], [3, 1]]
    shapes = [direction["shape"] for direction in drawings["H60A6"]["gradient"]["areas"][0]["directions"]]
    assert shapes == ["gamma_groups"] * 6 + ["along_line"]
    assert {sku for sku, drawing in drawings.items() if drawing["apply_to_all"]} == {"H70B1"}


def test_each_movement_has_the_number_the_reference_sends():
    movements = {
        "0": "Twinkle",
        "1": "Up",
        "2": "Down",
        "3": "Left",
        "4": "Right",
        "5": "Upper left",
        "6": "Upper right",
        "7": "Bottom left",
        "8": "Bottom right",
    }
    names = {
        sku: offered["drawing"]["action_names"]
        for sku, model in variants()
        if "drawing" in (offered := catalogue(model))
    }
    assert names.pop("H60A6")["5"] == "Gather"
    assert names == {
        "H6020": movements | {"11": "None"},
        "H6022": movements | {"9": "Clockwise", "10": "Counterclockwise"},
        "H7046": movements,
        "H70B1": movements,
    }
