"""Kelvin direct colours, previews and position masks on segmented lights."""

import pytest

from custom_components.ha_govee_led_ble.models.capabilities import Capability
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.runtime.intents import ColourTemp, SegmentColourTemp, frames
from custom_components.ha_govee_led_ble.runtime.state import DeviceState
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from tests.frames import frame
from tests.identified import protocol_ids, resolve_for


@pytest.mark.parametrize(
    ("sku", "protocol", "strings", "mask"),
    [
        ("H7020", "1/1", 1, "ff7f"),
        ("H7020", "1/1", 2, "ffffff3f"),
        ("H7020", "2/1", 2, "ffffff3f"),
        ("H7029", "1/1", 8, "ff"),
        ("H705A", "1/1", None, "ff01"),
        ("H705A", "1/2", None, "ff01"),
    ],
)
def test_outdoor_kelvin_keeps_white(sku, protocol, strings, mask) -> None:
    model = resolve_for(
        MODELS[sku], firmware="1.00.10", hardware="3.05.00", protocol=protocol, configured_strings=strings
    )
    prefix = bytes.fromhex("33 05 15 01 ff ff ff 15 7c ff ee de")
    assert frames(model, ColourTemp(5500)) == [frame(*prefix, *bytes.fromhex(mask))]
    if Capability.SEGMENT_COLOUR_TEMP in model.capabilities:
        assert frames(model, SegmentColourTemp((1, 3), 5500)) == [frame(*prefix, 5)]


@pytest.mark.parametrize("protocol", ["1/1", "2/1"])
def test_h61e5_kelvin_uses_black_only_for_the_whole_strip(protocol) -> None:
    model = resolve_for(MODELS["H61E5"], firmware="1.00.10", hardware="3.05.00", protocol=protocol)
    assert frames(model, ColourTemp(5500)) == [frame(*bytes.fromhex("33 05 15 01 00 00 00 15 7c ff ee de ff 0f"))]
    with pytest.raises(ValueError, match="does not support segment_colour_temp"):
        frames(model, SegmentColourTemp((1,), 5500))


@pytest.mark.parametrize(
    ("sku", "protocol", "blending"),
    [
        ("H612A", "1/1", True),
        ("H6144", "2/1", True),
        ("H617A", "10/1", False),
        ("H617C", "10/1", True),
        ("H617E", "10/1", True),
        ("H617F", "10/1", True),
        ("H618A", "2/1", False),
        ("H619A", "2/1", True),
    ],
)
def test_static_reply_reports_blending_independently_of_signed_temperature(sku, protocol, blending) -> None:
    model = resolve_for(MODELS[sku], protocol=protocol)
    state = DeviceState(lambda: model, section_pages_report_static_appearance_in_any_mode=True)
    for payload, temperature, gradual in (("aa050d000fa0", 4000, 0), ("aa050d01ffff", -1, 1)):
        reply = decode(model, frame(bytes.fromhex(payload)))
        assert isinstance(reply, Reply)
        state.observe(reply.fields, source=reply.key[0])
        assert state.value("mode") == ("static", temperature)
        assert state.value("gradual") == (gradual if blending else None)


def test_only_lamps_with_a_section_white_control_offer_it() -> None:
    offered = {
        sku
        for sku, product in MODELS.items()
        for first, second in protocol_ids(product)
        if Capability.SEGMENT_COLOUR_TEMP
        in resolve_for(product, protocol=f"{first}/{second}", firmware="9.00.00", hardware="1.00.03").capabilities
    }
    assert offered == {
        "H1771",
        "H1A42",
        "H1A43",
        "H6042",
        "H6046",
        "H6053",
        "H6097",
        "H6099",
        "H60A6",
        "H60B0",
        "H60B2",
        "H61F5",
        "H66A0",
        "H7020",
        "H7025",
        "H7029",
        "H7046",
        "H705A",
        "H705F",
        "H70C2",
    }
