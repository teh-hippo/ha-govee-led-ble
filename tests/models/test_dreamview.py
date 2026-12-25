"""Which DreamView value means Game or Movie, and how many members a group holds, differ by lamp."""

import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import DreamView, Read
from custom_components.ha_govee_led_ble.runtime import intents
from tests.fake_lamp import Domain, lamp_for

VIDEO_LAMPS = [
    sku for sku in sorted(MODELS) if (group := lamp_for(sku).model.dreamview) is not None and not group.music_group
]


def _group(sku: str) -> DreamView:
    group = lamp_for(sku).model.dreamview
    assert group is not None
    return group


def test_member_limits() -> None:
    assert {sku: _group(sku).max_members for sku in VIDEO_LAMPS} == {
        "H605C": 5,
        "H6097": 7,
        "H6099": 7,
        "H6199": 5,
        "H66A0": 10,
        "H8604": 10,
    }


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


@pytest.mark.parametrize("lamp", ["H607C", "H66A0", "H8604"], indirect=True)
async def test_the_last_member_can_be_dimmed_and_disconnected(lamp, setup_entry) -> None:
    device = (await setup_entry(lamp.speaks.model.sku)).runtime_data.device
    assert await device.submit(intents.DreamviewMemberBrightness(10, 40))
    assert await device.submit(intents.DreamviewMemberConnection(9, False))
    lamp.dreamview[Domain.dreamview_members] = bytes([1, 0] * 5)
    assert await device.submit(intents.Query(Read.DREAMVIEW_MEMBERS))
    assert device.state.reported(Read.DREAMVIEW_MEMBERS.value) == (1, 0) * 5
    assert Read.DREAMVIEW_MEMBERS in lamp.speaks.model.setting_reads
    for refused in (intents.DreamviewMemberBrightness(11, 40), intents.DreamviewMemberConnection(10, True)):
        with pytest.raises(ValueError, match="member"):
            await device.submit(refused)
