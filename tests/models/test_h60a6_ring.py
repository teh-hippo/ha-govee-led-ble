"""H60A6 ring: which sections a chosen white or brightness goes to."""

import pytest

from custom_components.ha_govee_led_ble.models.product import as_picked
from custom_components.ha_govee_led_ble.models.registry import MODELS
from tests.identified import resolve_for

RING = tuple(range(1, 13))


def _sections(protocol: str):
    sections = resolve_for(MODELS["H60A6"], protocol).sections
    assert sections is not None
    return sections


@pytest.mark.parametrize("protocol", ["1/3", "1/4"])
def test_a_white_on_part_of_the_ring_sets_the_whole_ring(protocol) -> None:
    reach = _sections(protocol).white_reach
    assert reach((3,), lambda _: None) == RING
    assert reach((3, 13), lambda _: None) == (*RING, 13)
    assert reach((13,), lambda _: None) == (13,)


@pytest.mark.parametrize("protocol", ["1/3", "1/4"])
def test_a_ring_showing_one_white_dims_as_a_whole(protocol) -> None:
    reach = _sections(protocol).brightness_reach
    assert reach((3,), lambda _: 4000) == RING
    assert reach((13,), lambda _: 4000) == (13,)
    assert reach((3,), lambda section: 4000 if section > 1 else 5000) == (3,)
    assert reach((3,), lambda _: (255, 0, 0)) == (3,)
    assert reach((3,), lambda _: None) == (3,)


def test_protocol_1_2_dims_only_the_sections_picked() -> None:
    sections = _sections("1/2")
    assert sections.white_reach is sections.brightness_reach is as_picked
