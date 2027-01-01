"""Matrix editor payloads omit the saved effect marker and count only the body."""

from typing import Any

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.h6020.motion import defaults, encode
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.runtime.intents import frames
from tests.identified import resolve_for

MODEL = resolve_for(MODELS["H6020"], protocol="1/3")


@pytest.mark.parametrize("content", defaults(), ids=lambda content: content["motion"])
def test_motion_activation(content: dict[str, Any]) -> None:
    sent = frames(MODEL, compile_content(MODEL, content, diy_code=37).intent)
    assert sent[0][4] == 0x58
    assert sent[-1][:5] == bytes.fromhex("33 05 0a 25 00")


def _motion(name: str) -> dict[str, Any]:
    return next(item for item in defaults() if item["motion"] == name)


@pytest.mark.parametrize(
    ("name", "changes", "expected"),
    [
        ("dream", {"direction": "down", "speed": 0}, "0700 05 00 02 01 123456"),
        ("stripes", {"direction": "anticlockwise", "width": 5}, "0800 15 32 09 05 01 123456"),
        ("stacking_shape", {"shape": "square", "width": 4}, "0a00 0f 32 05 02 04 00 01 123456"),
        (
            "bouncing_ball",
            {"count": 1, "trail": False, "background": [2, 3, 4]},
            "0c00 12 32 01 03 00 020304 01 123456",
        ),
    ],
)
def test_motion_controls(name: str, changes: dict[str, Any], expected: str) -> None:
    assert encode(_motion(name) | changes | {"palette": [[18, 52, 86]]}) == bytes.fromhex(expected)


def test_every_motion_starts_on_seven_colours() -> None:
    seven = [[255, 0, 0], [255, 127, 0], [255, 255, 0], [0, 255, 0], [0, 0, 255], [0, 255, 255], [139, 0, 255]]
    assert all(content["palette"] == seven for content in defaults())
    assert _motion("stripes")["width"] == 1


def test_flexing_shape_has_fixed_direction_and_reserved_fields() -> None:
    assert encode(_motion("flexing_shape")) == bytes.fromhex(
        "1d00 0c 32 04 03 0000 00 07 ff0000 ff7f00 ffff00 00ff00 0000ff 00ffff 8b00ff"
    )


@pytest.mark.parametrize(
    ("name", "changes"),
    [
        ("fireworks", {"palette": [[0, 1, 2]]}),
        ("snake", {"speed": 0}),
        ("kaleidoscope", {"direction": "up"}),
        ("stacking", {"width": True}),
        ("bouncing_ball", {"trail": 1}),
        ("alternate_shape", {"direction": "gather"}),
        ("stripes", {"motion": "drawing"}),
    ],
)
def test_motion_rejects_unavailable_controls(name: str, changes: dict[str, Any]) -> None:
    with pytest.raises(EffectError):
        encode(_motion(name) | changes)
