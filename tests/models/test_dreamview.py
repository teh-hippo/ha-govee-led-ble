"""Which DreamView value means Game or Movie differs by lamp."""

import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import DreamView, Read
from custom_components.ha_govee_led_ble.runtime import intents
from tests.fake_lamp import lamp_for

VIDEO_LAMPS = [
    sku for sku in sorted(MODELS) if (group := lamp_for(sku).model.dreamview) is not None and not group.music_group
]


def _group(sku: str) -> DreamView:
    group = lamp_for(sku).model.dreamview
    assert group is not None
    return group


@pytest.mark.parametrize("lamp", VIDEO_LAMPS, indirect=True)
async def test_game_and_movie_use_each_lamps_own_values(lamp, setup_entry) -> None:
    sku = lamp.speaks.model.sku
    values = {"movie": 0, "game": 1} if sku in {"H6097", "H6099"} else {"game": 0, "movie": 1}
    device = (await setup_entry(sku)).runtime_data.device
    for content, value in values.items():
        (written,) = intents.frames(lamp.speaks.model, intents.DreamviewSample("part", content))
        payload = written[3:5] if _group(sku).module_addressed else written[2:4]
        assert payload == bytes([1, value])
        assert await device.submit(intents.DreamviewSample("part", content))
        assert await device.submit(intents.Query(Read.DREAMVIEW_SAMPLE))
        assert device.state.reported(Read.DREAMVIEW_SAMPLE.value) == ("part", content)
