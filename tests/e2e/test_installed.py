"""A lamp that counts its installed lights: its segments follow the count it reports, and writes address them all."""

from dataclasses import replace
from unittest.mock import patch

import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import (
    SEGMENT_READS,
    STATE_READS,
    VERSION_READS,
    ConnectRead,
    Installed,
    Read,
    resolve,
)
from tests.conftest import call, setup_loaded
from tests.e2e.test_parts import MAIN, NAME
from tests.fake_lamp import Speaks
from tests.lamps import PARTS

COUNTED = replace(
    PARTS,
    parts=(),
    installed=Installed(per_segment=4, most_segments=56),
    status=replace(
        PARTS.status, connect=(*VERSION_READS, ConnectRead(Read.PHYSICAL_IC_COUNT), *STATE_READS, *SEGMENT_READS)
    ),
)
LIGHTS = 72  # 18 segments, past what two mask bytes address


@pytest.fixture(autouse=True)
def _registered():
    with patch.dict(MODELS, {COUNTED.sku: COUNTED}):
        yield


@pytest.mark.parametrize(
    "lamp", [Speaks(COUNTED, NAME, b"1.00.00", b"1.00.00", "segments", 3, lights=LIGHTS)], indirect=True
)
async def test_segments_follow_the_installed_count(hass, setup_entry, lamp) -> None:
    lamp.power = True
    await setup_loaded(setup_entry, COUNTED)

    await call(hass, MAIN, rgb_color=(255, 0, 0))
    assert len(lamp.segments) == LIGHTS // 4
    assert {rgb for _level, rgb in lamp.segments} == {(255, 0, 0)}


def test_installed_rounding_and_minimum_one_segment() -> None:
    floor_model = replace(COUNTED, installed=Installed(per_segment=4, most_segments=56, round_up=False))
    assert resolve(COUNTED, "1.00.00", "1.00.00", lights=1).commands.segments == 1
    assert resolve(COUNTED, "1.00.00", "1.00.00", lights=5).commands.segments == 2
    assert resolve(floor_model, "1.00.00", "1.00.00", lights=1).commands.segments == 1
    assert resolve(floor_model, "1.00.00", "1.00.00", lights=7).commands.segments == 1
    assert resolve(floor_model, "1.00.00", "1.00.00", lights=8).commands.segments == 2
