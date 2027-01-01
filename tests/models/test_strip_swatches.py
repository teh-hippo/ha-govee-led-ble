"""A picked white and an explicit temperature need not send the same RGB."""

import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.runtime.intents import (
    Colour,
    ColourTemp,
    SegmentColour,
    frames,
    restore,
)
from custom_components.ha_govee_led_ble.runtime.operations import requested_fields
from custom_components.ha_govee_led_ble.runtime.state import DeviceState
from tests.frames import frame
from tests.identified import resolve_for

WARM = (255, 174, 84)


def test_restore_section_swatch_without_section_temperature() -> None:
    model = resolve_for(MODELS["H6020"], protocol="1/1")
    state = DeviceState(lambda: model, model.product.connection.section_pages_report_static_appearance_in_any_mode)
    alias = (255, 169, 87)
    rgb = (1, 2, 3)
    state.observe({"mode": ("static", 0)})
    for n in range(1, 7):
        state.observe({("colour", n): alias if n == 1 else rgb, ("level", n): 50})
    baseline = state.baseline
    assert baseline is not None
    writes = restore(model, baseline)
    assert writes[:2] == [SegmentColour((((1,), alias),)), SegmentColour((((2, 3, 4, 5, 6), rgb),))]
    assert frames(model, writes[0]) == [frame(bytes.fromhex("33051501ffffff0a8cffa9570100"))]


@pytest.mark.parametrize("sku", ["H617A", "H619A", "H6020"])
def test_section_swatch_confirms_only_matching_temperature(sku: str) -> None:
    model = resolve_for(MODELS[sku])
    state = DeviceState(lambda: model, model.product.connection.section_pages_report_static_appearance_in_any_mode)
    key = ("colour", 1)
    alias = (255, 169, 87)
    requested = requested_fields(model, SegmentColour((((1,), alias),)))
    assert requested[key] == 2700
    assert state.matches(key, requested[key], alias)
    assert not state.matches(key, requested[key], (255, 169, 88))


@pytest.mark.parametrize(
    ("sku", "protocol", "picked", "explicit", "miss"),
    [
        ("H6159", None, "02ffffff01ff8912", "02ffffff01ff8d0b", "02ff8913"),
        ("H6159", "2/1", "0dff891207d0ff8d0b", "0dff8d0b07d0ff8d0b", "0dff8913"),
        ("H6195", "1/1", "0dff891207d0ff8d0b", "0dff8d0b07d0ff8d0b", "0dff8913"),
    ],
)
def test_whole_strip_swatch_preserves_the_picked_alias(sku, protocol, picked, explicit, miss) -> None:
    model = resolve_for(MODELS[sku], protocol=protocol)
    warm = Colour((255, 137, 18))
    assert frames(model, ColourTemp(2000)) == [frame(bytes.fromhex("3305" + explicit))]
    assert frames(model, Colour((255, 137, 19))) == [frame(bytes.fromhex("3305" + miss))]
    assert frames(model, warm) == [frame(bytes.fromhex("3305" + picked))]
    assert requested_fields(model, warm) == {("colour", 1): 2000}


def test_shared_swatch_uses_the_later_temperature_not_the_nearest_rgb() -> None:
    model = resolve_for(MODELS["H6179"], protocol="1/1")
    picked = Colour((255, 249, 253))
    assert frames(model, picked) == [frame(bytes.fromhex("33050dfff9fd19c8fff9fd"))]
    assert requested_fields(model, picked) == {("colour", 1): 6600}


@pytest.mark.parametrize(
    ("sku", "protocol", "last", "whole_mask", "ends_mask"),
    [("H618A", "3/1", 15, "ff7f", "0140"), ("H619A", "2/1", 10, "ff03", "0102")],
)
def test_strip_swatches_keep_the_alias_and_selected_sections(sku, protocol, last, whole_mask, ends_mask) -> None:
    model = resolve_for(MODELS[sku], protocol=protocol)
    cool = (214, 225, 255)
    white = (255, 255, 255)
    ends = (1, last)
    assert frames(model, Colour(cool)) == [frame(bytes.fromhex("33051501ffffff2328d6e1ff" + whole_mask))]
    sections = SegmentColour(((ends, cool), ((3,), white)))
    assert frames(model, sections) == [
        frame(bytes.fromhex("33051501ffffff000000000004")),
        frame(bytes.fromhex("33051501ffffff2328d6e1ff" + ends_mask)),
    ]
    assert requested_fields(model, sections) == {("colour", 1): 9000, ("colour", last): 9000, ("colour", 3): white}


@pytest.mark.parametrize("protocol", ["1/1", "1/2", "2/1"])
def test_h612a_sends_only_swatches_within_its_white_range_as_white(protocol: str) -> None:
    model = resolve_for(MODELS["H612A"], protocol=protocol)
    warm, too_warm = (255, 174, 84), (255, 137, 18)
    assert frames(model, Colour(warm)) == [frame(bytes.fromhex("33051501ffffff0a8cffae54ff03"))]
    assert frames(model, SegmentColour((((1, 10), warm),))) == [frame(bytes.fromhex("33051501ffffff0a8cffae540102"))]
    assert frames(model, Colour(too_warm)) == [frame(bytes.fromhex("33051501ff89120000000000ff03"))]
    assert requested_fields(model, SegmentColour((((1,), warm),))) == {("colour", 1): 2700}


@pytest.mark.parametrize("sku", ["H61F5", "H1A42", "H1A43", "H1AB2"])
def test_strips_send_a_picked_white_as_white_for_any_sections(sku: str) -> None:
    model = resolve_for(MODELS[sku])
    [whole], [section] = frames(model, Colour(WARM)), frames(model, SegmentColour((((1,), WARM),)))
    assert whole[:12] == section[:12] == bytes.fromhex("33051501ffffff0a8cffae54")
    assert requested_fields(model, SegmentColour((((1,), WARM),))) == {("colour", 1): 2700}


@pytest.mark.parametrize("lights", [36, 10])
def test_h61e5_sends_a_picked_white_as_white_only_for_every_section(lights: int) -> None:
    model = resolve_for(MODELS["H61E5"], lights=lights)
    every = tuple(range(1, model.segments + 1))
    [whole] = frames(model, Colour(WARM))
    assert whole[:12] == bytes.fromhex("330515010000000a8cffae54")
    assert frames(model, SegmentColour(((every, WARM),))) == [whole]
    assert requested_fields(model, Colour(WARM)) == {("colour", n): 2700 for n in every}
    some = SegmentColour(((every[1:], WARM),))
    assert frames(model, some)[0][:12] == bytes.fromhex("33051501ffae540000000000")
    assert requested_fields(model, some) == {("colour", n): WARM for n in every[1:]}
