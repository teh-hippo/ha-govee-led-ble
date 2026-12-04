"""H617A frames match the pre-rebuild byte baseline for each firmware and hardware it recorded.

effect.* entries compile the model's Studio template; the baseline recorded them with DIY code 0.
"""

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.content import EffectError
from custom_components.ha_govee_led_ble.models.catalogue import studio
from custom_components.ha_govee_led_ble.models.h617a import MODEL
from custom_components.ha_govee_led_ble.models.vocab import Model, Read, apply_rules
from custom_components.ha_govee_led_ble.runtime.intents import (
    Brightness,
    Colour,
    ColourTemp,
    Intent,
    MusicIntent,
    Power,
    Query,
    Scene,
    SegmentBrightness,
    SegmentColour,
    SegmentColourTemp,
    frames,
)

BASELINE = json.loads((Path(__file__).parents[2] / "tools/rebuild_baseline/baseline.json").read_text())["full"]["H617A"]
INTENT_PREFIXES = ("power.", "brightness.", "rgb.", "color_temp.", "segment.", "query.", "scene.", "music.", "effect.")
_STUDIO = studio("h617a")
assert _STUDIO is not None
TEMPLATES = {template["id"]: template["content"] for template in _STUDIO["catalogue"]["templates"]}
# The baseline's contexts with firmware and hardware known; its "unidentified" context no longer sends anything.
IDENTITIES = ("fw1.5", "fw1.6-hw1.0.2", "fw1.6-hw1.0.3")

SEGMENTS = MODEL.commands.segments
RED, GREEN, BLUE = (255, 0, 0), (0, 255, 0), (0, 0, 255)
SELECTION = {"first": (1,), "half": tuple(range(1, 8)), "all": tuple(range(1, SEGMENTS + 1))}
RGB = {"red": RED, "white": (255, 255, 255), "123456": (0x12, 0x34, 0x56), "black": (0, 0, 0)}
KELVIN = {"min": 2000, "mid": 5500, "max": 9000, "below_min": 1500, "off_grid": 5549}


def intent(name: str) -> Intent:
    family, _, rest = name.partition(".")
    parts = rest.split(".")
    match family, parts:
        case "power", [state]:
            return Power(state == "on")
        case "brightness", [percent]:
            return Brightness(int(percent))
        case "rgb", [colour]:
            return Colour(RGB[colour])
        case "color_temp", [label]:
            return ColourTemp(KELVIN[label])
        case "segment", ["color", "two_groups"]:
            return SegmentColour(((SELECTION["half"], BLUE), ((SEGMENTS,), GREEN)))
        case "segment", ["color", "out_of_range"]:
            return SegmentColour((((SEGMENTS + 1,), (1, 2, 3)),))
        case "segment", ["color", selection]:
            return SegmentColour(((SELECTION[selection], RED),))
        case "segment", ["brightness", selection, percent]:
            return SegmentBrightness(SELECTION[selection], int(percent))
        case "segment", ["color_temp", selection]:
            return SegmentColourTemp(SELECTION[selection], KELVIN["mid"])
        case "query", ["segments", group]:
            return Query(Read.SEGMENTS, int(group))
        case "query", [read]:
            return Query(Read(read))
        case "scene", _:
            return Scene(rest)
        case "music", [mode]:
            return MusicIntent(mode)
        case "music", [mode, "sensitivity_50"]:
            return MusicIntent(mode, 50)
        case "effect", _:
            return compile_content(MODEL, TEMPLATES[rest.split(".", 1)[1]], diy_code=0).intent
    raise AssertionError(f"unmapped baseline intent {name}")


def _expected(label: str) -> dict[str, dict[str, Any]]:
    records = {k: v for k, v in BASELINE["declared"].items() if k.startswith(INTENT_PREFIXES)}
    entry = BASELINE["revisions"][label]
    records.update({k: v for k, v in entry["changed"].items() if k.startswith(INTENT_PREFIXES)})
    for name in entry["removed"]:
        records.pop(name, None)
    return records


def _model(label: str) -> Model:
    context = BASELINE["revisions"][label]["context"]
    return apply_rules(MODEL, context["firmware"], context["hardware"])


@pytest.mark.parametrize(
    ("label", "name"), [(label, name) for label in IDENTITIES for name in sorted(_expected(label))]
)
def test_matches_baseline(label: str, name: str) -> None:
    record = _expected(label)[name]
    assert "wire" not in record and "admission" not in record
    if "error" in record:
        with pytest.raises(ValueError):  # noqa: PT011 - the baseline holds the previous release's messages
            frames(_model(label), intent(name))
        return
    assert [frame.hex() for frame in frames(_model(label), intent(name))] == record["frames"]


def test_rules_need_firmware_and_hardware() -> None:
    with pytest.raises(ValueError, match="version unknown"):
        apply_rules(MODEL, "1.06.00", None)


@pytest.mark.parametrize("extensions", [0x80, 0x01])
def test_distribution_extensions_cannot_set_direction_or_method(extensions: int) -> None:
    content = copy.deepcopy(TEMPLATES["template:native-diy:501"])
    content["layers"][0]["distribution"]["extensions"] = extensions
    with pytest.raises(EffectError, match="extensions"):
        compile_content(MODEL, content, diy_code=0)
