"""Video controls require matching reports and supported edit operations."""

from dataclasses import replace

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.product import Operation, Video
from custom_components.ha_govee_led_ble.models.registry import MODELS


@pytest.mark.parametrize(
    ("fault", "message"),
    [
        ("missing_controls", "Video controls and mode reports"),
        ("unknown_edit", "Unknown video edit operation"),
        ("invalid_fallback", "Enclosure light requires HDMI and a valid fallback"),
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


@pytest.mark.parametrize(
    ("sku", "identity"),
    [
        ("H605C", {"protocol": "1/1", "wifi_firmware": "1.00.08"}),
        (
            "H6199",
            {
                "protocol": "2/1",
                "firmware": "1.10.02",
                "hardware": "3.02.01",
                "wifi_firmware": "1.00.30",
                "wifi_hardware": "1.03.00",
            },
        ),
    ],
)
@pytest.mark.parametrize(
    ("low", "same", "offered"),
    [(5, 120, True), (300, 1800, True), (4, 120, False), (61, 120, False), (5, 60, False), (5, 1860, False)],
)
def test_camera_lamps_take_only_the_offered_blank_screen_delays(
    sku: str, identity: dict[str, str], low: int, same: int, offered: bool
) -> None:
    content = {
        "kind": "video",
        "mode": "movie",
        "blank_screen": True,
        "blank_screen_detection": 1,
        "blank_screen_low_brightness_duration_seconds": low,
        "blank_screen_same_tone_duration_seconds": same,
    }
    model = MODELS[sku].resolve(**identity)
    if offered:
        compile_content(model, content)
        return
    with pytest.raises(EffectError, match="not an offered duration"):
        compile_content(model, content)


@pytest.mark.parametrize(("seconds", "offered"), [(14, False), (15, True), (300, True), (301, False)])
def test_hdmi_blank_screen_delay_stays_in_the_offered_range(seconds: int, offered: bool) -> None:
    model = MODELS["H8604"].resolve(protocol="1/1")
    content = {"kind": "video", "mode": "movie", "blank_screen": True, "blank_screen_duration_seconds": seconds}
    if offered:
        compile_content(model, content)
        return
    with pytest.raises(EffectError, match="blank_screen_duration_seconds"):
        compile_content(model, content)
