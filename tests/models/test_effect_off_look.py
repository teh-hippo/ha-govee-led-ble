"""What Effect Off sends for a steady look, lamp by lamp.  The expected messages were worked out apart from the
integration's own writers."""

from collections.abc import Mapping, Sequence
from typing import Any

import pytest

from custom_components.ha_govee_led_ble.models.product import Resolved
from custom_components.ha_govee_led_ble.models.put_back import BRIGHTNESS_NUMBER
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import Register
from custom_components.ha_govee_led_ble.runtime import intents
from tests.identified import resolve_for

RED, BLUE = (255, 0, 0), (0, 0, 255)
WARM = 4000  # held as a temperature; it goes back as its look-alike colour, 255 213 161
COOL = (227, 233, 255)
SMOOTH = Register.GRADUAL.value
OLD, FIRST_SECTIONS, LATER = "1.02.00", "1.03.01", "1.06.00"

EXPECTED = {
    "O1": (
        "3304640000000000000000000000000000000053",
        "33a3000000000000000000000000000000000090",
        "3305150401ff0000ffd5a1ffd5a1ffd5a1000052",
        "3305150402ffd5a1ffd5a1ffd5a1ffd5a1000025",
        "3305150403ffd5a1ffd5a1ffd5a1ffd5a1000024",
        "3305150404ffd5a10000000000000000000000a8",
        "3305150301646464646464646464646464640045",
        "3305150000000000000000000000000000000023",
        "3330000100000000000000000000000000000002",
        "3330010100000000000000000000000000000003",
    ),
    "O2": (
        "3304640000000000000000000000000000000053",
        "33051501ffffff0fa0ffd5a1ff1f000000000019",
        "3305150364646464646464646464646464000044",
        "33a3000000000000000000000000000000000090",
        "3330000100000000000000000000000000000002",
        "3330010100000000000000000000000000000003",
    ),
    "O3": (
        "3304640000000000000000000000000000000053",
        "33a3010000000000000000000000000000000091",
        "3305150401ff0000ff0000ff0000ff0000000026",
        "3305150402ff0000ff0000ff0000ff0000000025",
        "3305150403ff0000ff0000ff0000ff0000000024",
        "3305150404ff0000ff00000000ff0000ff000023",
        "33051504050000ff0000ff0000ff0000ff000022",
        "33051504060000ff0000ff0000ff0000ff000021",
        "33051504070000ff0000ff0000ff0000000000df",
        "3305150301646464646464646464646464646421",
        "3305150302323232323232323232323232320010",
        "3305150000000000000000000000000000000023",
    ),
    "O4": (
        "3304640000000000000000000000000000000053",
        "33051501ffffff0fa0ffd5a1ffffff0700000001",
        "3305150364646464646464646464646464643212",
        "33a3010000000000000000000000000000000091",
    ),
    "O5": (
        "3304640000000000000000000000000000000053",
        "3305150401ff0000ffd5a1ffd5a1ffd5a1000052",
        "3305150402ffd5a1ffd5a1ffd5a1ffd5a1000025",
        "3305150403ffd5a1ffd5a1ffd5a1ffd5a1000024",
        "3305150404ffd5a1ffd5a1000000000000000023",
        "3305150364646464646464646464646464640020",
        "3305150000000000000000000000000000000023",
    ),
    "O6": (
        "3304640000000000000000000000000000000053",
        "3305150401ffd5a1ffd5a1ffd5a1ffd5a1000026",
        "3305150402ffd5a1ffd5a1ffd5a1ffd5a1000025",
        "3305150403ffd5a1ffd5a1ffd5a10000000000af",
        "3305150301646464646464646464646400000045",
        "3305150000000000000000000000000000000023",
    ),
    "O7": (
        "3304640000000000000000000000000000000053",
        "3330000100000000000000000000000000000002",
        "3330010100000000000000000000000000000003",
        "33051501ffffff0fa0ffd5a100100000000000e9",
        "3305150401ff0000ff0000ff0000ff0000000026",
        "3305150402ff0000ff00000000ff0000ff000025",
        "33051504030000ff0000ff0000ff0000ff000024",
        "3305150301646464646464646464646464640045",
        "3305150301646464646464646464646464640045",
    ),
    "O8": (
        "3304640000000000000000000000000000000053",
        "33a3000000000000000000000000000000000090",
        "a300010340030005ffd5a105060708090005ff93",
        "a30100000001020304010a6400010203040506ce",
        "a3ff07080900000000000000000000000000005a",
        "3305150000000000000000000000000000000023",
        "3305150000000000000000000000000000000023",
    ),
    "O9": (
        "3304640000000000000000000000000000000053",
        "a300010440020114640001020304050607080994",
        "a3010a0b0c0d0e0f1011121302140fa0000fa0b5",
        "a302000102030405060708090a0b0c0d0e0f10b1",
        "a3ff11121300000000000000000000000000004c",
        "3305150000000000000000000000000000000023",
    ),
    "O10": (
        "3304640000000000000000000000000000000053",
        "33051501ff00000000000000ffffff0000000022",
        "3305150364326432643264326432643264326412",
    ),
    "O11": (
        "3304640000000000000000000000000000000053",
        "33051501ff00000000000000ff03000000000021",
        "3333110000000000000000000000000000000011",
        "33051501ff00000000000000ff03000000000021",
    ),
    "O12": (
        "3304640000000000000000000000000000000053",
        "33051501ffffff1f40e3e9ffc00f0000000000b8",
        "33051501ff000000000000003f000000000000e2",
        "3333110000000000000000000000000000000011",
    ),
    "O13": (
        "3304640000000000000000000000000000000053",
        "33051501ff000000000000001f000000000000c2",
        "3305150364646464640000000000000000000044",
        "33a3000000000000000000000000000000000090",
        "3336000100000000000000000000000000000004",
        "3336010100000000000000000000000000000005",
    ),
    "O14": (
        "3304640000000000000000000000000000000053",
        "33051501ff0000000000000007000000000000da",
        "3305150364646400000000000000000000000044",
        "3336020100000000000000000000000000000006",
        "3336010100000000000000000000000000000005",
        "3336000100000000000000000000000000000004",
    ),
    "O15": (
        "3304640000000000000000000000000000000053",
        "33051501ff00000000000000ff03000000000021",
        "3305150301646464646464646464640000000021",
        "33a3000000000000000000000000000000000090",
    ),
    "O16": (
        "3304640000000000000000000000000000000053",
        "33050dffd5a10fa0ffd5a1000000000000000094",
        "33a3000000000000000000000000000000000090",
        "33050dffd5a10fa0ffd5a1000000000000000094",
    ),
    "O17": (
        "3304640000000000000000000000000000000053",
        "33050dffd5a10fa0ffd5a1000000000000000094",
    ),
    "O18": (
        "3304640000000000000000000000000000000053",
        "33051501ff00000000000000ff7f00000000005d",
        "33a3000000000000000000000000000000000090",
        "33051501ff00000000000000ff7f00000000005d",
    ),
    "O19": (
        "3304640000000000000000000000000000000053",
        "33050bff00007f000000000000000000000000bd",
        "33050b0000ff807f00000000000000000000003d",
        "3314000000000000000000000000000000000027",
    ),
    "O20": (
        "3304640000000000000000000000000000000053",
        "33050bff0000ff7f000000000000000000000042",
        "3314000000000000000000000000000000000027",
        "33050bff0000ff7f000000000000000000000042",
    ),
    "O21": (
        "3304640000000000000000000000000000000053",
        "33050bff0000ff7f000000000000000000000042",
        "33a3000000000000000000000000000000000090",
        "33050bff0000ff7f000000000000000000000042",
    ),
    "O22": (
        "3304640000000000000000000000000000000053",
        "330502ffffff01ffd5a100000000000000000041",
    ),
    "O23": (
        "3304640000000000000000000000000000000053",
        "330502ff000000000000000000000000000000cb",
        "3305150364000000000000000000000000000044",
        "33a3000000000000000000000000000000000090",
    ),
    "O24": (
        "3304640000000000000000000000000000000053",
        "33050bff00007f000000000000000000000000bd",
        "33050b0000ff807f00000000000000000000003d",
        "3305150364646464646464646464646464646444",
        "33a3000000000000000000000000000000000090",
    ),
    "O25": (
        "3304640000000000000000000000000000000053",
        "3330000100000000000000000000000000000002",
        "3330010100000000000000000000000000000003",
        "3305150401ff00000000000000000000000000d9",
        "3305150000000000000000000000000000000023",
    ),
    "O26": (
        "3304640000000000000000000000000000000053",
        "3330000100000000000000000000000000000002",
        "3330010100000000000000000000000000000003",
        "33050dffd5a10fa0ffd5a1000000000000000094",
    ),
    "O27": (
        "330502ff000000000000000000000000000000cb",
        "330502ffffff01ffd5a100000000000000000041",
    ),
    "O28": (
        "3304640000000000000000000000000000000053",
        "3330020000000000000000000000000000000001",
        "3330030100000000000000000000000000000001",
        "3330010100000000000000000000000000000003",
        "33052c03010fa0000000000000000000000000b7",
        "33052c030250000000000000000000000000004b",
        "33052c010332000000000000000000000000002a",
        "33052c050301ff0000ff0000ff0000ff0000001d",
        "33052c050302ffd5a1ffd5a1ffd5a1ffd5a1001e",
        "33052c050303ffd5a10000000000000000000094",
        "33052c0502646464646464646464000000000079",
        "33052c0101ffd5a10fa00000000000000000003e",
    ),
}


def look(
    colours: Sequence[object],
    levels: Sequence[int] | None = None,
    *,
    smooth: int | None = None,
    parts: Mapping[int, bool] | None = None,
    brightness: int | None = 100,
    **more: int,
) -> dict[Any, object]:
    """A held look: every section's colour, then whatever else of it is known."""
    held: dict[Any, object] = {("colour", n): colour for n, colour in enumerate(colours, 1)}
    held |= {("level", n): level for n, level in enumerate(levels or (), 1)}
    held |= {("part", part): on for part, on in (parts or {}).items()}
    if smooth is not None:
        held[SMOOTH] = smooth
    if brightness is not None:
        held[BRIGHTNESS_NUMBER] = brightness
    return held


def lamp(sku: str, protocol: str = "1/1", **facts: Any) -> Resolved:
    return resolve_for(MODELS[sku], protocol, **facts)


def sent(model: Resolved, held: Mapping[Any, object], brightness: int | None = None) -> list[str]:
    return [packet.hex() for packet in intents.frames(model, intents.PutBack(intents.Snapshot(held), brightness))]


FULL = [100]
H705F_LEVELS = [100] * 14 + [50] * 13
BOTH = {0: True, 1: True}
BARS = {0: True, 4: True}
H60B0_KEPT = {("white_kelvin", 3): 4000, ("white_level", 3): 80, ("ripple_speed", 1): 50}
CASES = {
    "O1": (lamp("H607C"), look([RED] + [WARM] * 12, FULL * 13, smooth=0, parts=BOTH)),
    "O2": (lamp("H607C"), look([WARM] * 13, FULL * 13, smooth=0, parts=BOTH)),
    "O3": (lamp("H705F"), look([RED] * 14 + [BLUE] * 13, H705F_LEVELS, smooth=1)),
    "O4": (lamp("H705F"), look([WARM] * 27, H705F_LEVELS, smooth=1)),
    "O5": (lamp("H60A1"), look([RED] + [WARM] * 13, FULL * 14)),
    "O6": (lamp("H60A4"), look([WARM] * 11, FULL * 11)),
    "O7": (lamp("H60A6", "1/3"), look([RED] * 6 + [BLUE] * 6 + [WARM], FULL * 13, parts=BOTH)),
    "O8": (lamp("H612A"), look([RED] * 5 + [WARM] * 5, FULL * 10, smooth=0)),
    "O9": (lamp("H7046"), look([WARM] * 20, FULL * 20)),
    "O10": (lamp("H7029", configured_strings=24), look([RED] * 24, [100, 50] * 12)),
    "O11": (lamp("H6046"), look([RED] * 10, parts=BARS)),
    "O12": (lamp("H6053", firmware="1.00.12", hardware="1.00.00"), look([RED] * 6 + [COOL] * 6, parts=BARS)),
    "O13": (lamp("H6042"), look([RED] * 5, FULL * 5, smooth=0, parts=BOTH)),
    "O14": (lamp("H60B2"), look([RED] * 3, FULL * 3, parts={0: True, 1: True, 2: True})),
    "O15": (lamp("H1AB2"), look([RED] * 10, FULL * 10, smooth=0)),
    "O16": (lamp("H6022"), look([WARM], smooth=0)),
    "O17": (lamp("H6006"), look([WARM])),
    "O18": (lamp("H6125", "10/1", firmware=LATER, hardware="1.00.03"), look([RED] * 15, FULL * 15, smooth=0)),
    "O19": (lamp("H6125", firmware=FIRST_SECTIONS, hardware="1.00.00"), look([RED] * 7 + [BLUE] * 8, smooth=0)),
    "O20": (lamp("H6125", firmware=OLD, hardware="1.00.00"), look([RED] * 15, smooth=0)),
    "O21": (lamp("H6125", "10/3", firmware=OLD, hardware="1.00.00"), look([RED] * 15, FULL * 15, smooth=0)),
    "O22": (lamp("H6127", firmware=OLD, hardware="1.00.00"), look([WARM])),
    "O23": (lamp("H6127", "10/3", firmware=OLD, hardware="1.00.00"), look([RED], FULL, smooth=0)),
    "O24": (
        lamp("H6117", "2/1", firmware="1.03.18", hardware="1.00.01"),
        look([RED] * 7 + [BLUE] * 8, FULL * 15, smooth=0),
    ),
    "O25": (lamp("H60A6"), look([RED], parts=BOTH)),
    "O26": (lamp("H60A6"), look([WARM], parts=BOTH)),
    "O28": (
        lamp("H60B0"),
        look([RED] * 4 + [WARM] * 5, FULL * 9, parts={1: True, 2: False, 3: True}) | H60B0_KEPT,
    ),
}


@pytest.mark.parametrize("case", CASES)
def test_effect_off_sends_the_look_as_the_reference_plays_a_saved_one(case: str) -> None:
    model, held = CASES[case]
    assert sent(model, held) == list(EXPECTED[case])


def test_h6102_below_1_03_01_sends_the_colour_alone_as_it_was_picked() -> None:
    model = lamp("H6102", firmware=OLD, hardware="1.00.00")
    red, warm = EXPECTED["O27"]
    assert sent(model, look([RED], smooth=0)) == [red]
    assert sent(model, look([WARM])) == [warm]
    brightness, colour = sent(model, look([RED]), brightness=50)
    assert brightness.startswith("3304") and colour == red


BLACK, BLACK_GOES_BACK_AS = (0, 0, 0), "33050d010101"


@pytest.mark.parametrize("sku", ["H6006", "H6008", "H600A", "H600B", "H601C", "H6022", "H6179", "H6195", "H70B1"])
def test_a_one_colour_lamp_holding_black_takes_the_colour_the_reference_puts_in_its_place(sku: str) -> None:
    model = resolve_for(MODELS[sku], max(MODELS[sku].protocols))
    colours = [packet for packet in sent(model, look([BLACK])) if packet.startswith("3305")]
    assert colours and all(packet.startswith(BLACK_GOES_BACK_AS) for packet in colours)


def _without(held: Mapping[Any, object], key: object) -> dict[Any, object]:
    return {name: value for name, value in held.items() if name != key}


@pytest.mark.parametrize(
    ("key", "missing"),
    [
        (BRIGHTNESS_NUMBER, "3304"),
        (SMOOTH, "33a3"),
        (("part", 1), "333001"),
        (("level", 5), "33051503"),
    ],
)
def test_an_unknown_value_leaves_out_its_message_and_nothing_else(key: object, missing: str) -> None:
    model, held = CASES["O1"]
    expected = [packet for packet in EXPECTED["O1"] if not packet.startswith(missing)]
    assert len(expected) == len(EXPECTED["O1"]) - 1
    assert sent(model, _without(held, key)) == expected


def test_an_unknown_bar_leaves_out_the_bar_switches() -> None:
    model, held = CASES["O11"]
    assert sent(model, _without(held, ("part", 4))) == list(EXPECTED["O11"][:2])


def test_an_unknown_colour_or_a_level_one_upload_needs_refuses_the_look() -> None:
    model, held = CASES["O1"]
    with pytest.raises(ValueError, match="holds no colour to put back"):
        sent(model, _without(held, ("colour", 3)))
    model, held = CASES["O8"]
    with pytest.raises(ValueError, match="level is unknown"):
        sent(model, _without(held, ("level", 2)))


def test_levels_a_look_does_not_send_are_not_claimed() -> None:
    model, held = CASES["O10"]
    left = intents.look(model, intents.PutBack(intents.Snapshot(held))).values
    assert {key[1] for key in left if key[0] == "level"} == set(range(1, 16))


def test_a_brightness_asked_for_with_off_replaces_the_one_of_the_look() -> None:
    model, held = CASES["O1"]
    asked = sent(model, held, brightness=50)
    assert asked[0].startswith("330432") and asked[1:] == list(EXPECTED["O1"][1:])
    assert sent(model, _without(held, BRIGHTNESS_NUMBER), brightness=50) == asked


def test_a_lamp_that_states_no_look_refuses() -> None:
    with pytest.raises(ValueError, match="no static colour to leave an effect with"):
        sent(lamp("H6093"), {})
