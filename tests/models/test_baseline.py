"""Every model's frames match the pre-rebuild byte baseline for each identity it recorded.

effect.* entries compile the model's Studio template; the baseline recorded them with the model's lowest DIY
destination (0 where it has none). Where the previous release rewrote a frame on its way out, the baseline keeps what
went on the wire, which is what the rebuild sends. Video templates are left out: the previous release built their
bytes when applied, so the baseline holds their settings, not frames.
"""

import json
from functools import cache
from pathlib import Path
from typing import Any

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.models.catalogue import studio
from custom_components.ha_govee_led_ble.models.registry import MODELS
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

BASELINE = json.loads((Path(__file__).parents[2] / "tools/rebuild_baseline/baseline.json").read_text())["full"]
INTENT_PREFIXES = ("power.", "brightness.", "rgb.", "color_temp.", "segment.", "query.", "scene.", "music.", "effect.")
RED, GREEN, BLUE = (255, 0, 0), (0, 255, 0), (0, 0, 255)
RGB = {"red": RED, "white": (255, 255, 255), "123456": (0x12, 0x34, 0x56), "black": (0, 0, 0)}
KELVIN = {"min": 2000, "mid": 5500, "max": 9000, "below_min": 1500, "off_grid": 5549}
HALF = 7  # the baseline's "half" selection
VIDEO_TEMPLATES = "effect.video."


@cache
def _facts(sku: str) -> dict[str, Any]:
    facts = studio(MODELS[sku].folder)
    assert facts is not None
    return facts


def _templates(sku: str) -> dict[str, Any]:
    return {template["id"]: template["content"] for template in _facts(sku)["catalogue"]["templates"]}


def intent(sku: str, name: str) -> Intent:
    family, _, rest = name.partition(".")
    parts = rest.split(".")
    segments = MODELS[sku].commands.segments
    selection = {"first": (1,), "half": tuple(range(1, HALF + 1)), "all": tuple(range(1, segments + 1))}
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
            return SegmentColour(((selection["half"], BLUE), ((segments,), GREEN)))
        case "segment", ["color", "out_of_range"]:
            return SegmentColour((((segments + 1,), (1, 2, 3)),))
        case "segment", ["color", chosen]:
            return SegmentColour(((selection[chosen], RED),))
        case "segment", ["brightness", chosen, percent]:
            return SegmentBrightness(selection[chosen], int(percent))
        case "segment", ["color_temp", chosen]:
            return SegmentColourTemp(selection[chosen], KELVIN["mid"])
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
            slot = _facts(sku)["catalogue"].get("diy_destination_min", 0)
            return compile_content(MODELS[sku], _templates(sku)[rest.split(".", 1)[1]], diy_code=slot).intent
    raise AssertionError(f"unmapped baseline intent {name}")


def _expected(sku: str, label: str) -> dict[str, dict[str, Any]]:
    records = {
        k: v
        for k, v in BASELINE[sku]["declared"].items()
        if k.startswith(INTENT_PREFIXES) and not k.startswith(VIDEO_TEMPLATES)
    }
    entry = BASELINE[sku]["revisions"][label]
    records.update(
        {
            k: v
            for k, v in entry["changed"].items()
            if k.startswith(INTENT_PREFIXES) and not k.startswith(VIDEO_TEMPLATES)
        }
    )
    for name in entry["removed"]:
        records.pop(name, None)
    return records


def _model(sku: str, label: str) -> Model:
    context = BASELINE[sku]["revisions"][label]["context"]
    protocol_id = tuple(context["pact"]) if None not in context["pact"] else None
    return apply_rules(MODELS[sku], context["firmware"], context["hardware"], protocol_id)


# The baseline's contexts with firmware and hardware known; an unidentified lamp no longer gets any command.
CASES = [
    (sku, label, name)
    for sku in sorted(MODELS.keys() & BASELINE.keys())
    for label, entry in BASELINE[sku]["revisions"].items()
    if entry["context"]["firmware"] and entry["context"]["hardware"]
    for name in sorted(_expected(sku, label))
]


# Protocol 1/1 speaks its own command language, which is not built yet: until it is, those lamps power on and off,
# answer queries and refuse everything the previous release refused, and nothing else.
PENDING = {("H6199", "pact1-telink-fw1.6.0"), ("H6199", "pact1-telink-fw1.6.1")}
POWER_ONLY = ("power.", "query.")


@pytest.mark.parametrize(
    ("sku", "label", "name"),
    [
        pytest.param(
            *case,
            marks=pytest.mark.xfail(
                case[:2] in PENDING
                and not case[2].startswith(POWER_ONLY)
                and "error" not in _expected(*case[:2])[case[2]],
                reason="protocol 1/1 language",
                strict=True,
            ),
        )
        for case in CASES
    ],
)
def test_matches_baseline(sku: str, label: str, name: str) -> None:
    record = _expected(sku, label)[name]
    assert "admission" not in record
    if "error" in record:
        with pytest.raises(ValueError):  # noqa: PT011 - the baseline holds the previous release's messages
            frames(_model(sku, label), intent(sku, name))
        return
    sent = [frame.hex() for frame in frames(_model(sku, label), intent(sku, name))]
    assert sent == record.get("wire", record["frames"])


def test_every_model_has_a_baseline() -> None:
    assert set(MODELS) <= set(BASELINE)
