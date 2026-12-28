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
