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
from custom_components.ha_govee_led_ble.runtime.operations import requested_fields
from custom_components.ha_govee_led_ble.runtime.status import is_static_mode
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
            if model.sections is not None and model.sections.rgb is not None and model.segments:
                yield f"{sku} {protocol}", model


def _as_before(m: Resolved) -> Resolved:
    declarations = tuple(
        replace(each, every_section=one_by_one) if isinstance(each, Sections) else each for each in m.declarations
    )
    return replace(m, declarations=declarations)


def _everywhere(m: Resolved) -> tuple[int, ...]:
    return tuple(range(1, m.segments + 1))


SHOW_UPLOAD = "3305150000000000000000000000000000000023"
UPLOADS = {
    "H612A": (
        {"lights": 20},
        (((1, 2, 3, 4, 5), RED), ((6, 7, 8, 9, 10), WARM)),
        ("a300010240020005ffd5a105060708090005ff93", "a3ff000000010203040000000000000000000058"),
    ),
    "H7025": (
        {},
        ((tuple(range(1, 9)), RED), (tuple(range(9, 16)), BLUE)),
        ("a300010240020008ff0000000102030405060715", "a3ff00070000ff08090a0b0c0d0e0000000000ab"),
    ),
    "H7020": (
        {"lights": 20},
        (((1,), RED), (tuple(range(2, 16)), WARM)),
        ("a30001024002000effd5a101020304050607086f", "a3ff090a0b0c0d0e0001ff0000000000000000a5"),
    ),
    "H705A": (
        {"lights": 20},
        (((1,), RED), (tuple(range(2, 6)), WARM)),
        ("a300010240020004ffd5a1010203040001ff0097", "a3ff00000000000000000000000000000000005c"),
    ),
}


@pytest.mark.parametrize("sku", UPLOADS)
def test_every_section_in_several_colours_goes_in_one_upload_then_is_shown(sku) -> None:
    facts, groups, expected = UPLOADS[sku]
    model = resolve_for(MODELS[sku], **facts)
    assert [frame.hex() for frame in frames(model, SegmentColour(groups))] == [*expected, SHOW_UPLOAD]


def test_only_the_newer_protocol_of_the_h6076_uploads_its_sections() -> None:
    intent = SegmentColour((((1,), RED), (tuple(range(2, 8)), BLUE)))
    older = resolve_for(MODELS["H6076"], protocol="1/1")
    newer = resolve_for(MODELS["H6076"], protocol="2/1")

    assert frames(older, intent) == frames(_as_before(older), intent)
    assert [frame.hex()[:2] for frame in frames(newer, intent)] == ["a3", "a3", "33"]


@pytest.mark.parametrize("lamp", ["H612A"], indirect=True)
@pytest.mark.parametrize("answer", ["accepted", "refused"])
async def test_an_uploaded_painting_is_shown_only_once_the_lamp_has_taken_it(hass, lamp, answer) -> None:
    product = lamp.speaks.model.product
    pacing = replace(product.pacing, reply=0.05, read=0.1, state_poll=0, segment_poll=0)
    device = heard(Device(hass, ADDRESS, paced(product, pacing)))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    await device.refresh()
    lamp.uploads = answer
    before = len(lamp.written)
    painted = SegmentColour((((1,), RED), (tuple(range(2, len(lamp.segments) + 1)), BLUE)))

    if answer == "refused":
        with pytest.raises(RejectedError):
            await device.submit(painted)
    else:
        await device.submit(painted)

    sent = [data.hex() for data in lamp.written[before:]]
    assert (SHOW_UPLOAD in sent) is (answer == "accepted")
    if answer == "accepted":
        assert device.state.field(("colour", 1)).observed == RED
        assert device.state.field(("colour", 2)).observed == BLUE
    await device.link.release()


TRI = (RED, BLUE, (0, 255, 0))
OWN_FORMS = {
    "H7046 a white, three colours and a colour": (
        "H7046",
        "1/1",
        ((tuple(range(1, 19)), WARM), ((19,), TRI), ((20,), RED)),
        (
            "a300010440030301ff00000000ff00ff00120309",
            "a30101ff0000ff0000ff00001302120fa0000fff",
            "a302a0000102030405060708090a0b0c0d0e0f01",
            "a3ff10110000000000000000000000000000005d",
            SHOW_UPLOAD,
        ),
    ),
    "H7046 a white outside its own range": (
        "H7046",
        "1/1",
        (((1,), RED), (tuple(range(2, 21)), (255, 141, 11))),
        (
            "a300010340020301ff0000ff0000ff000000021c",
            "a3011307d00007d00102030405060708090a0bb1",
            "a3ff0c0d0e0f101112130000000000000000005c",
            SHOW_UPLOAD,
        ),
    ),
    "H7046 several of each kind of record": (
        "H7046",
        "1/1",
        (
            ((1,), TRI),
            ((2,), (BLUE, RED, (0, 255, 0))),
            ((3,), ((0, 255, 0), BLUE, RED)),
            (tuple(range(4, 12)), WARM),
            (tuple(range(12, 21)), (255, 141, 11)),
        ),
        (
            "a300010540050301ff00000000ff00ff0000031c",
            "a3010100ff000000ffff00000203010000ffff5c",
            "a302000000ff000102080fa0000fa00304050651",
            "a3030708090a020907d00007d00b0c0d0e0f10bc",
            "a3ff11121300000000000000000000000000004c",
            SHOW_UPLOAD,
        ),
    ),
    "H60B0": (
        "H60B0",
        "1/2",
        ((tuple(range(1, 5)), RED), (tuple(range(5, 10)), WARM)),
        (
            "33052c050301ff0000ff0000ff0000ff0000001d",
            "33052c050302ffd5a1ffd5a1ffd5a1ffd5a1001e",
            "33052c050303ffd5a10000000000000000000094",
        ),
    ),
    "H60A6 white ring": (
        "H60A6",
        "1/3",
        ((tuple(range(1, 13)), WARM), ((13,), RED)),
        ("33051501ffffff0a8cff000000100000000000b4", "33051501ffffff0fa0ffd5a1ff0f000000000009"),
    ),
    "H60A6 white panel": (
        "H60A6",
        "1/3",
        (((13,), WARM), (tuple(range(1, 7)), RED), (tuple(range(7, 13)), BLUE)),
        (
            "33051501ffffff0fa0ffd5a100100000000000e9",
            "3305150401ff0000ff0000ff0000ff0000000026",
            "3305150402ff0000ff00000000ff0000ff000025",
            "33051504030000ff0000ff0000ff0000ff000024",
        ),
    ),
}


@pytest.mark.parametrize("case", OWN_FORMS)
def test_a_lamp_with_its_own_form_paints_every_section_in_it(case) -> None:
    sku, protocol, groups, expected = OWN_FORMS[case]
    model = resolve_for(MODELS[sku], protocol=protocol)
    assert [frame.hex() for frame in frames(model, SegmentColour(groups))] == list(expected)


WHITE_FORMS = {
    "H6053": (
        (((1, 2, 3, 4, 5, 6), RED), ((7, 8, 9, 10, 11, 12), (227, 233, 255))),
        ("33051501ffffff1f40e3e9ffc00f0000000000b8", "33051501ff000000000000003f000000000000e2"),
    ),
    "H6046": (
        (((1, 2, 3, 4, 5), RED), ((6, 7, 8, 9, 10), (255, 109, 0))),
        ("33051501ff000000000000001f000000000000c2", "33051501ffffff05dcff6d00e003000000000075"),
    ),
}


@pytest.mark.parametrize("sku", WHITE_FORMS)
def test_any_white_painted_on_a_bar_lamp_goes_as_a_temperature(sku) -> None:
    groups, expected = WHITE_FORMS[sku]
    model = resolve_for(MODELS[sku], firmware="1.00.20", hardware="1.00.01")
    sent = [frame.hex() for frame in frames(model, SegmentColour(groups))]
    assert sent == list(expected)


PER_COLOUR = {
    "H617A": (
        (((1, 4, 7, 10, 13), RED), ((2, 5, 8, 11, 14), BLUE), ((3, 6, 9, 12, 15), (0, 255, 0))),
        [
            "3305150100ff00000000000024490000000000b0",
            "33051501ff000000000000004912000000000086",
            "330515010000ff0000000000922400000000006b",
        ],
    ),
    "H6046": (
        (((1, 2, 3, 4, 5), BLUE), ((6, 7, 8, 9, 10), RED)),
        ["330515010000ff00000000001f000000000000c2", "33051501ff00000000000000e00300000000003e"],
    ),
    "H6053": (
        (((1,), BLUE), ((2,), RED)),
        ["33050d010000ff000000000000000000000000c5", "33050d10ff0000000000000000000000000000d4"],
    ),
}


@pytest.mark.parametrize("sku", PER_COLOUR)
def test_the_messages_for_each_colour_keep_the_lamp_s_order(sku) -> None:
    groups, expected = PER_COLOUR[sku]
    model = resolve_for(MODELS[sku], firmware="1.00.01" if sku == "H6053" else "1.00.20", hardware="1.00.01")
    assert [frame.hex() for frame in frames(model, SegmentColour(groups))] == expected


def test_a_bulb_of_one_colour_three_times_is_that_colour() -> None:
    model = resolve_for(MODELS["H7046"])
    intent = SegmentColour((((1,), (RED, RED, RED)), (_everywhere(model)[1:], RED)))
    assert frames(model, intent) == frames(_as_before(model), intent)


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


@pytest.mark.parametrize("split", [(), (2,)], ids=["one group", "two groups"])
def test_two_groups_of_one_colour_are_one_message(split) -> None:
    model = resolve_for(MODELS["H61E5"], lights=30)
    white, every = (255, 209, 163), _everywhere(model)
    parts = (every[: split[0]], every[split[0] :]) if split else (every,)
    intent = SegmentColour(tuple((sections, white) for sections in parts))

    assert [frame.hex() for frame in frames(model, intent)] == ["330515010000000fa0ffd1a3ff030000000000fc"]
    assert {requested_fields(model, intent)["colour", n] for n in every} == {4000}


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


@pytest.mark.parametrize("lamp", ["H7046", "H60B0", "H60A6"], indirect=True)
async def test_the_lamp_confirms_a_painting_in_its_own_form(hass, lamp) -> None:
    product = lamp.speaks.model.product
    pacing = replace(product.pacing, reply=0.05, read=0.1, state_poll=0, segment_poll=0)
    device = heard(Device(hass, ADDRESS, paced(product, pacing)))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    await device.refresh()

    await device.submit(SegmentColour((((1,), RED), (tuple(range(2, len(lamp.segments) + 1)), BLUE))))

    assert device.state.field(("colour", 1)).observed == RED
    assert device.state.field(("colour", 2)).observed == BLUE
    await device.link.release()


@pytest.mark.parametrize("lamp", ["H6046"], indirect=True)
async def test_a_stopped_paint_is_read_as_a_confirmation_is(hass, lamp) -> None:
    product = lamp.speaks.model.product
    pacing = replace(product.pacing, reply=0.05, read=0.1, state_poll=0, segment_poll=0)
    device = heard(Device(hass, ADDRESS, paced(product, pacing)))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    lamp.mode = bytes.fromhex("040100")  # a scene is playing
    await device.refresh()
    before = len(lamp.written)
    red_message = bytes.fromhex("33051501ff0000")
    lamp.declines = lambda data: "refused" if data.startswith(red_message) else None

    with pytest.raises(RejectedError):
        await device.submit(SegmentColour((((1, 2, 3, 4, 5), RED), ((6, 7, 8, 9, 10), WARM))))

    reads = [data[1] for data in lamp.written[before:] if data[0] == QUERY_PREFIX]
    assert reads[0] == Domain.colour_mode and Domain.segments in reads
    assert is_static_mode(device.state.field("mode").observed)
    assert device.state.field(("colour", 6)).observed == 4000
    await device.link.release()
