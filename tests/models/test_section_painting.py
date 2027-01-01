"""Painting every section in several colours sends a lamp's whole-lamp form; any other painting is unchanged."""

from collections.abc import Iterator
from dataclasses import replace

import pytest

from custom_components.ha_govee_led_ble.models.painting import one_by_one
from custom_components.ha_govee_led_ble.models.product import Resolved, Sections
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.transport import COMMAND_PREFIX, QUERY_PREFIX
from custom_components.ha_govee_led_ble.runtime.commands import RejectedError, UnansweredError
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents import SegmentColour, frames
from tests.fake_lamp import ADDRESS, Domain, heard
from tests.identified import resolve_for
from tests.runtime.products import paced

RED = (255, 0, 0)
BLUE = (0, 0, 255)
WARM = (255, 213, 161)
BLACK = (0, 0, 0)
UNLIT = (1, 1, 1)

PAINTINGS = {
    "H607C": (
        (((1,), RED), (tuple(range(2, 14)), WARM)),
        (
            "3305150401ff0000ffd5a1ffd5a1ffd5a1000052",
            "3305150402ffd5a1ffd5a1ffd5a1ffd5a1000025",
            "3305150403ffd5a1ffd5a1ffd5a1ffd5a1000024",
            "3305150404ffd5a10000000000000000000000a8",
        ),
    ),
    "H607C black": (
        (((1,), BLACK), (tuple(range(2, 14)), BLUE)),
        (
            "33051504010101010000ff0000ff0000ff0000d8",
            "33051504020000ff0000ff0000ff0000ff000025",
            "33051504030000ff0000ff0000ff0000ff000024",
            "33051504040000ff0000000000000000000000dc",
        ),
    ),
    "H60A4": (
        (((1,), RED), (tuple(range(2, 12)), BLUE)),
        (
            "3305150401ff00000000ff0000ff0000ff000026",
            "33051504020000ff0000ff0000ff0000ff000025",
            "33051504030000ff0000ff0000ff0000000000db",
        ),
    ),
}


def _resolved() -> Iterator[tuple[str, Resolved]]:
    for sku, product in MODELS.items():
        for protocol in product.protocols or (None,):
            model = resolve_for(product, protocol=protocol)
            if model.sections is not None and model.segments:
                yield f"{sku} {protocol}", model


def _as_before(m: Resolved) -> Resolved:
    declarations = tuple(
        replace(each, every_section=one_by_one) if isinstance(each, Sections) else each for each in m.declarations
    )
    return replace(m, declarations=declarations)


def _everywhere(m: Resolved) -> tuple[int, ...]:
    return tuple(range(1, m.segments + 1))


@pytest.mark.parametrize("case", PAINTINGS)
def test_every_section_in_several_colours_goes_in_groups_of_four(case) -> None:
    groups, expected = PAINTINGS[case]
    model = resolve_for(MODELS[case.split()[0]])
    assert [frame.hex() for frame in frames(model, SegmentColour(groups))] == list(expected)


def test_one_colour_everywhere_and_a_section_left_out_are_unchanged_on_every_lamp() -> None:
    for name, model in _resolved():
        everywhere = _everywhere(model)
        for groups in (
            ((everywhere, RED),),
            ((everywhere[:1], RED), (everywhere[2:], BLUE)),
        ):
            if all(sections for sections, _colour in groups):
                intent = SegmentColour(groups)
                assert frames(model, intent) == frames(_as_before(model), intent), name


def test_a_section_named_twice_keeps_its_later_colour() -> None:
    model = resolve_for(MODELS["H607C"])
    intent = SegmentColour(((_everywhere(model), WARM), ((1,), RED)))
    assert [frame.hex() for frame in frames(model, intent)] == list(PAINTINGS["H607C"][1])


def test_black_and_the_unlit_colour_are_one_colour() -> None:
    model = resolve_for(MODELS["H607C"])
    intent = SegmentColour((((1,), BLACK), (_everywhere(model)[1:], UNLIT)))
    assert frames(model, intent) == frames(_as_before(model), intent)


def test_a_painting_that_no_longer_names_every_section_is_sent_as_before() -> None:
    thirteen = resolve_for(MODELS["H705F"], lights=52)
    fifteen = resolve_for(MODELS["H705F"], lights=60)
    intent = SegmentColour((((1,), RED), (tuple(range(2, 14)), BLUE)))

    assert frames(thirteen, intent) != frames(_as_before(thirteen), intent)
    assert frames(fifteen, intent) == frames(_as_before(fifteen), intent)


@pytest.mark.parametrize("lamp", ["H607C"], indirect=True)
@pytest.mark.parametrize(("answer", "error"), [("refused", RejectedError), ("unanswered", UnansweredError)])
async def test_nothing_follows_a_group_the_lamp_does_not_take(hass, lamp, answer, error) -> None:
    product = lamp.speaks.model.product
    pacing = replace(product.pacing, reply=0.05, read=0.1, state_poll=0, segment_poll=0)
    device = heard(Device(hass, ADDRESS, paced(product, pacing)))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    await device.refresh()
    before = len(lamp.written)
    second_group = bytes.fromhex("3305150402")
    lamp.declines = lambda data: answer if data.startswith(second_group) else None

    with pytest.raises(error):
        await device.submit(SegmentColour((((1,), RED), (tuple(range(2, 14)), BLUE))))

    written = lamp.written[before:]
    assert [data[4] for data in written if data[0] == COMMAND_PREFIX] == [1, 2]
    assert any(data[:2] == bytes((QUERY_PREFIX, Domain.segments)) for data in written)
    assert device.state.field(("colour", 1)).observed == RED
    assert device.state.field(("colour", 5)).requested is None
    await device.link.release()
