"""Spatial authoring and native layer records for H60A6."""

from typing import Any

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.content import EffectError
from custom_components.ha_govee_led_ble.effects.spatial import body, defaults
from custom_components.ha_govee_led_ble.models.h60a6 import MODEL
from custom_components.ha_govee_led_ble.models.h60b2 import MODEL as OTHER
from custom_components.ha_govee_led_ble.protocol.writers.native_bodies import encode
from custom_components.ha_govee_led_ble.runtime.intents import frames

_BASE = {"kind": "spatial", "speed": 50, "palette": [[1, 2, 3]]}


@pytest.mark.parametrize("content", defaults(MODEL))
def test_saved_activation(content: dict[str, Any]) -> None:
    with pytest.raises(EffectError, match="destination"):
        compile_content(MODEL, content)
    sent = frames(MODEL, compile_content(MODEL, content, diy_code=37).intent)
    assert sent[0][4] == 0x58
    assert sent[-1][:5] == bytes.fromhex("33 05 0a 25 00")


def test_spatial_reuse_requires_exact_support() -> None:
    scan = dict(_BASE, motion="scanning", direction="anticlockwise", rebound=True, angle=120)
    compiled = compile_content(MODEL, scan, diy_code=37)
    assert compiled.signature == "diy:37"
    with pytest.raises(EffectError, match="upload route"):
        compile_content(OTHER, scan, diy_code=37)
    for invalid in ({"angle": 35}, {"direction": "up"}, {"count": 2}, {"rebound": 1}):
        with pytest.raises(EffectError):
            compile_content(MODEL, scan | invalid, diy_code=37)


@pytest.mark.parametrize(
    ("controls", "payload"),
    [
        (
            {"variant": 1, "direction": 4},
            "02010000ff0f 13000132ce00323204000000006464010101010203 130001329c00323204000000006464010101010203",
        ),
        (
            {"variant": 3, "points": [1, 61], "count": 2, "colourful": False, "rebound": True},
            "01010000ff0f 10000232090102013d646401000101010203",
        ),
        ({"variant": 5, "count": 4, "rebound": False}, "01010000ff0f 0d0003320104066464010001010203"),
        ({"variant": 8, "count": 12, "direction": 9}, "01010000ff0f 0a0004320968010101010203"),
        ({"variant": 9, "count": 30}, "01010000ff05 080005321e0101010203"),
        ({"variant": 13, "block_min": 3, "count": 7}, "01010000ff0f 08000732030701010203"),
        ({"variant": 14}, "01010000ff0f 070008320101010203"),
    ],
)
def test_basic_records(controls: dict[str, Any], payload: str) -> None:
    assert encode(body(_BASE | controls))[3:] == bytes.fromhex(payload)


def test_line_replay() -> None:
    content = dict(_BASE, variant=2, count=5, colourful=True, rebound=False)
    assert encode(body(content)) == encode(body(dict(content)))


@pytest.mark.parametrize(
    "changes",
    [
        {"count": 6},
        {"points": [0, 119]},
        {"points": [10, 14]},
        {"colourful": 1},
        {"speed": True},
        {"variant": 11},
        {"variant": 7, "direction": 1},
        {"variant": 13, "block_min": 3},
        {"palette": []},
    ],
)
def test_invalid_controls(changes: dict[str, Any]) -> None:
    with pytest.raises(EffectError):
        body(dict(_BASE, variant=4, count=2, colourful=True, rebound=False) | changes)
