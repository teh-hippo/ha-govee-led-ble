"""A picked white and an explicit temperature need not send the same RGB."""

from dataclasses import replace

import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.runtime.intents import (
    Colour,
    ColourTemp,
    SegmentColour,
    SegmentColourTemp,
    frames,
    restore,
)
from custom_components.ha_govee_led_ble.runtime.operations import requested_fields
from custom_components.ha_govee_led_ble.runtime.state import DeviceState
from tests.frames import frame


def test_unknown_swatch_route_cannot_fall_back_to_plain_rgb() -> None:
    model = MODELS["H617A"].resolve()
    light = model.light
    assert light.rgb is not None
    invalid = replace(light, rgb=replace(light.rgb, name="unknown_swatch"))
    declarations = tuple(invalid if item is light else item for item in model.declarations)
    with pytest.raises(ValueError, match="Unknown colour route unknown_swatch"):
        _ = replace(model, declarations=declarations).commands


def test_restore_section_swatch_without_section_temperature() -> None:
    model = MODELS["H6020"].resolve(protocol="1/1")
    state = DeviceState(lambda: model, model.status.retained_palette)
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
    model = MODELS[sku].resolve()
    state = DeviceState(lambda: model, model.status.retained_palette)
    key = ("colour", 1)
    alias = (255, 169, 87)
    requested = requested_fields(model, SegmentColour((((1,), alias),)))
    assert requested[key] == 2700
    assert state.matches(key, requested[key], alias)
    assert not state.matches(key, requested[key], (255, 169, 88))


@pytest.mark.parametrize(
    ("sku", "protocol", "advertised", "picked", "explicit", "miss"),
    [
        ("H6159", None, False, "02ffffff01ff8912", "02ffffff01ff8d0b", "02ff8913"),
        ("H6159", "2/1", True, "0dff891207d0ff8d0b", "0dff8d0b07d0ff8d0b", "0dff8913"),
        ("H6195", "1/1", False, "0dff891207d0ff8d0b", "0dffffff07d0ff8d0b", "0dff8913"),
    ],
)
def test_whole_strip_swatch_preserves_the_picked_alias(sku, protocol, advertised, picked, explicit, miss) -> None:
    model = MODELS[sku].resolve(protocol=protocol, advertised=advertised)
    warm = Colour((255, 137, 18))
    assert frames(model, ColourTemp(2000)) == [frame(bytes.fromhex("3305" + explicit))]
    assert frames(model, Colour((255, 137, 19))) == [frame(bytes.fromhex("3305" + miss))]
    assert frames(model, warm) == [frame(bytes.fromhex("3305" + picked))]
    assert requested_fields(model, warm) == {("colour", 1): 2000}


def test_shared_swatch_uses_the_later_temperature_not_the_nearest_rgb() -> None:
    model = MODELS["H6179"].resolve(protocol="1/1")
    picked = Colour((255, 249, 253))
    assert frames(model, picked) == [frame(bytes.fromhex("33050dfff9fd19c8fff9fd"))]
    assert requested_fields(model, picked) == {("colour", 1): 6600}


@pytest.mark.parametrize(
    ("sku", "protocol", "last", "whole_mask", "ends_mask"),
    [("H618A", "3/1", 15, "ff7f", "0140"), ("H619A", "2/1", 10, "ff03", "0102")],
)
def test_strip_swatches_keep_the_alias_and_selected_sections(sku, protocol, last, whole_mask, ends_mask) -> None:
    model = MODELS[sku].resolve(protocol=protocol)
    cool = (214, 225, 255)
    white = (255, 255, 255)
    ends = (1, last)
    assert frames(model, SegmentColourTemp(ends, 9000)) == [
        frame(bytes.fromhex("33051501ffffff2328d9e1ff" + ends_mask))
    ]
    assert frames(model, Colour(cool)) == [frame(bytes.fromhex("33051501ffffff2328d6e1ff" + whole_mask))]
    sections = SegmentColour(((ends, cool), ((3,), white)))
    assert frames(model, sections) == [
        frame(bytes.fromhex("33051501ffffff2328d6e1ff" + ends_mask)),
        frame(bytes.fromhex("33051501ffffff000000000004")),
    ]
    assert requested_fields(model, sections) == {("colour", 1): 9000, ("colour", last): 9000, ("colour", 3): white}
