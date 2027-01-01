"""Spatial and Graffiti authoring and native layer records for H60A6."""

from typing import Any

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.h60a6.effects import DRAWING
from custom_components.ha_govee_led_ble.models.h60a6.native import painted
from custom_components.ha_govee_led_ble.models.h60a6.spatial import body, defaults
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.runtime.intents import frames
from tests.identified import before_write_interval, resolve_for

MODEL = resolve_for(MODELS["H60A6"])
OTHER = resolve_for(MODELS["H60B2"])
_BASE = {"kind": "spatial", "speed": 50, "palette": [[1, 2, 3]]}


@pytest.mark.parametrize("content", defaults())
def test_saved_activation(content: dict[str, Any]) -> None:
    with pytest.raises(EffectError, match="destination"):
        compile_content(MODEL, content)
    sent = frames(MODEL, compile_content(MODEL, content, diy_code=37).intent)
    assert sent[0][4] == 0x58
    assert sent[-1][:5] == bytes.fromhex("33 05 0a 25 00")


def test_each_motion_starts_with_the_page_choices() -> None:
    starts = {choice["motion"]: choice for choice in defaults()}
    assert [starts[motion]["speed"] for motion in ("breathe", "spin")] == [50, 50]
    assert {choice["speed"] for choice in defaults()} == {50}
    assert [starts[motion]["rebound"] for motion in ("diffuse", "gather")] == [False, False]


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
            {"template": 1, "direction": 4},
            "02010000ff0f 13000132ce00323204000000006464010101010203 130001329c00323204000000006464010101010203",
        ),
        (
            {"template": 1, "direction": 1},
            "02010000ff0f 13000132 00ce323201 ffffffff 6464010101010203 13000132 009c323201 ffffffff 6464010101010203",
        ),
        (
            {"template": 3, "count": 2, "colourful": False, "rebound": True},
            "01010000ff0f 10000232090102013d646401000101010203",
        ),
        ({"template": 5, "count": 4, "rebound": False}, "01010000ff0f 0d0003320104066464010001010203"),
        ({"template": 8, "count": 12, "direction": 9}, "01010000ff0f 0a0004320968010101010203"),
        ({"template": 9, "count": 30}, "01010000ff05 080005321e0101010203"),
        ({"template": 13, "block_min": 3, "count": 7}, "01010000ff0f 08000732030701010203"),
        ({"template": 14}, "01010000ff0f 070008320101010203"),
        (
            {"template": 12, "direction": 9, "count": 30, "trail": 6, "interval": 1},
            "01010000ff05 0b000632091e060100 01010203",
        ),
    ],
)
def test_basic_records(controls: dict[str, Any], payload: str) -> None:
    assert body(_BASE | controls).upload()[2:] == bytes.fromhex(payload)


def test_line_replay() -> None:
    content = dict(_BASE, template=2, count=5, colourful=True, rebound=False)
    assert body(content).upload() == body(dict(content)).upload()


@pytest.mark.parametrize(
    "changes",
    [
        {"count": 6},
        {"points": [0, 119]},
        {"points": [10, 14]},
        {"colourful": 1},
        {"speed": True},
        {"template": 11},
        {"template": 7, "direction": 1},
        {"template": 13, "block_min": 3},
        {"template": 13, "block_min": 7, "count": 7},
        {"template": 13, "count": 1},
        {"template": 11, "direction": 8, "count": 5, "trail": 7, "interval": 5},
        {"palette": []},
    ],
)
def test_invalid_controls(changes: dict[str, Any]) -> None:
    with pytest.raises(EffectError):
        body(dict(_BASE, template=4, count=2, colourful=True, rebound=False) | changes)


def test_background_colour() -> None:
    fade = dict(_BASE, motion="fade", background=[9, 8, 7])
    sent = compile_content(MODEL, fade, diy_code=37)
    assert sent.signature == "diy:37"
    assert body(fade | {"template": 14}).upload()[2:8] == bytes.fromhex("0101 090807 0f")
    with pytest.raises(EffectError):
        compile_content(MODEL, fade | {"background": [1, 2]}, diy_code=37)


# One ring to a row: the centre, then the first ring from its first cell.
_PIXELS: list[Any] = [[255, 0, 0], *([None] * 47), [0, 255, 0], [255, 0, 0], *([None] * 238)]


def _content(mode: str = "overlay", *layers: dict[str, Any]) -> dict[str, Any]:
    base = DRAWING.studio()["drawing"]["content"]
    layer = dict(base["layers"][0], pixels=_PIXELS, speed=50)
    return dict(base, mode=mode, background=[255, 255, 255], layers=[layer | changes for changes in layers or ({},)])


def test_one_layer_matches_paint() -> None:
    expected = painted(1, 50, 100, (255, 255, 255), 100, [((255, 0, 0), (132, 124)), ((0, 255, 0), (125,))])
    assert DRAWING.encode(_content()) == expected
    with pytest.raises(EffectError, match="destination"):
        compile_content(MODEL, _content())
    sent = frames(MODEL, compile_content(MODEL, _content(), diy_code=37).intent)
    assert sent[-1][:5] == bytes.fromhex("33 05 0a 25 00")


def test_carousel_orders_layers_with_their_own_brightness() -> None:
    content = _content("animation", {"role": "frame"}, {"role": "frame", "action": 3, "duration": 900, "brightness": 0})
    body = DRAWING.encode(content)
    assert isinstance(body, bytes)
    assert body.hex() == (
        "20ffffff640102"
        "1c00030f0002000200ff0000847c010000ff007d01326401102700000000"
        "1c00030f0002000200ff0000847c010000ff007d03320002840300000000"
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"action": 0},
        {"action": 8},
        {"brightness": 101},
        {"duration": 1500},
        {"pixels": [*_PIXELS[:1], [1, 2, 3], *_PIXELS[2:]]},
    ],
)
def test_invalid_layers(changes: dict[str, Any]) -> None:
    with pytest.raises(EffectError):
        DRAWING.encode(_content("overlay", changes))


def test_painting_leaves_a_gap_before_each_frame() -> None:
    content = DRAWING.studio()["drawing"]["content"]
    assert before_write_interval(MODEL, compile_content(MODEL, content, diy_code=37).intent) == 0.015
