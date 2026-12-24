"""Video controls require matching reports and supported edit operations."""

from dataclasses import replace

import pytest

from custom_components.ha_govee_led_ble.models.product import Operation, Video
from custom_components.ha_govee_led_ble.models.registry import MODELS


@pytest.mark.parametrize(
    ("fault", "message"),
    [
        ("missing_controls", "Video controls and mode reports"),
        ("unknown_edit", "Unknown video edit operation"),
        ("invalid_fallback", "Enclosure light requires HDMI readback"),
    ],
)
def test_invalid_hdmi_video_declarations_are_rejected(fault: str, message: str) -> None:
    model = MODELS["H8604"].resolve(protocol="3/1")
    spec = model.video_spec
    assert spec and spec.enclosure
    declarations = tuple(item for item in model.declarations if not isinstance(item, Video))
    if fault == "unknown_edit":
        declarations = (*declarations, replace(spec, edit=Operation("unknown")))
    elif fault == "invalid_fallback":
        declarations = (*declarations, replace(spec, enclosure=replace(spec.enclosure, fallback=99)))
    with pytest.raises(ValueError, match=message):
        _ = replace(model, declarations=declarations).video
