"""A setting the lamp leaves unanswered never stops it loading; only blending is required."""

from collections import Counter

import pytest
from homeassistant.config_entries import ConfigEntryState

from custom_components.ha_govee_led_ble.const import CONF_CONNECTION_MODE, CONNECTION_MODE_HOLD
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import Read
from custom_components.ha_govee_led_ble.protocol.transport import QUERY_PREFIX
from custom_components.ha_govee_led_ble.runtime.intents import Query, frames
from tests.fake_lamp import lamp_for


def _settings_queries(sku: str) -> set[bytes]:
    """The standalone queries for every setting but blending, leaving out query domains a connect read uses."""
    model = lamp_for(sku).model
    needed = {
        frame[1]
        for step in model.status.connect
        if step.read is not Read.SEGMENTS
        for frame in frames(model, Query(step.read))
    }
    return {
        frame
        for step in model.recovery_settings
        if step.read is not Read.GRADUAL
        for frame in frames(model, Query(step.read))
        if frame[0] == QUERY_PREFIX and frame[1] not in needed
    }


@pytest.mark.parametrize("lamp", [sku for sku in sorted(MODELS) if _settings_queries(sku)], indirect=True)
async def test_a_silent_setting_does_not_stop_the_light_loading(lamp, setup_entry, quick_reads) -> None:
    sku = lamp.speaks.model.sku
    silent = _settings_queries(sku)
    lamp.drop = {frame[1]: len(lamp.written) + 1_000 for frame in silent}

    entry = await setup_entry(sku)

    assert entry.state is ConfigEntryState.LOADED, entry.reason
    asked = Counter(data for data in lamp.written if data in silent)
    assert all(count == 1 for count in asked.values())  # none is asked again


@pytest.mark.parametrize("lamp", ["H6099"], indirect=True)
@pytest.mark.parametrize(("hold", "times"), [(True, 2), (False, 1)], ids=["hold", "release"])
async def test_only_a_held_link_asks_again_for_a_silent_setting(
    lamp, setup_entry, quick_reads, hold: bool, times: int
) -> None:
    (query,) = frames(lamp.speaks.model, Query(Read.STRIP_DIRECTION))
    lamp.drop = {query[1]: 1}
    options = {CONF_CONNECTION_MODE: CONNECTION_MODE_HOLD} if hold else {}

    await setup_entry("H6099", options=options)

    assert lamp.written.count(query) == times
