"""Requests a resolved lamp cannot carry out."""

import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.runtime.intents import (
    RunAction,
    SegmentColour,
    SetLogo,
    frames,
)


@pytest.mark.parametrize(
    ("sku", "request_", "message"),
    [
        ("H6042", SetLogo((1, 2, 3)), "both colour and brightness"),
        ("H6042", SetLogo((1, 2, 3), 0), "between 1 and 100"),
        ("H6042", RunAction("disconnect_speaker"), "cannot disconnect speaker"),
        ("H6042", SegmentColour((((1,), ((1, 2, 3),) * 3),)), "one colour for each segment"),
    ],
)
def test_impossible_requests_are_refused(sku, request_, message) -> None:
    models = [model for model in MODELS[sku].variants if model.capabilities]
    with pytest.raises(ValueError, match=message):
        frames(models[-1], request_)
