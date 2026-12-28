"""Effects that place pieces along the strip start with none when it is too short for one."""

import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from tests.identified import resolve_for


@pytest.mark.parametrize(("lights", "fountain", "day_and_night"), [(1, 0, 0), (3, 0, 1), (4, 1, 2)])
def test_h61e5_starts_with_as_many_pieces_as_fit(lights: int, fountain: int, day_and_night: int) -> None:
    model = resolve_for(MODELS["H61E5"], lights=lights)
    assert model.music is not None
    starts = {mode.slug: mode.preset.settings for mode in model.music.modes if mode.preset}
    assert starts["fountain"]["piece_num"] == fountain
    assert starts["day_and_night"]["piece_count"] == day_and_night


@pytest.mark.parametrize("sku", ["H61E5", "H61F5", "H1AB2"])
def test_day_and_night_offers_no_pieces_on_a_one_light_strip(sku: str) -> None:
    model = resolve_for(MODELS[sku], firmware="3.00.00", hardware="3.00.01", lights=1)
    assert model.music is not None
    count = next(mode for mode in model.music.modes if mode.slug == "day_and_night").parameters["segment_count"]
    assert (count.minimum, count.maximum, count.default) == (0, 0, 0)


def test_h70c2_day_and_night_pieces_set_its_speed() -> None:
    model = resolve_for(MODELS["H70C2"])
    assert model.music is not None
    mode = next(mode for mode in model.music.modes if mode.slug == "day_and_night")
    assert mode.preset is not None
    assert (mode.preset.settings["piece_count"], mode.preset.settings["speed"]) == (28, 28)
    assert set(mode.parameters) == {"speed", "gradient"}
    assert (mode.parameters["speed"].minimum, mode.parameters["speed"].maximum) == (1, 40)
