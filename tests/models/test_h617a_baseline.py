"""H617A frames match the pre-rebuild byte baseline, declared and per revision.

effect.* entries compile the model's Studio template; the baseline recorded them with DIY code 0.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.models.catalogue import studio
from custom_components.ha_govee_led_ble.models.h617a import MODEL
from custom_components.ha_govee_led_ble.models.vocab import Read, Revision, revision_for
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
REVISIONS = {"unidentified": "pending", "fw1.5": "legacy", "fw1.6-hw1.0.2": "hw102", "fw1.6-hw1.0.3": "modern"}

RED, GREEN, BLUE = (255, 0, 0), (0, 255, 0), (0, 0, 255)
SELECTION = {"first": (1,), "half": tuple(range(1, 8)), "all": tuple(range(1, 16))}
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
            return SegmentColour(((SELECTION["half"], BLUE), ((15,), GREEN)))
        case "segment", ["color", "out_of_range"]:
            return SegmentColour((((16,), (1, 2, 3)),))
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


def _expected(revision: str | None) -> dict[str, dict[str, Any]]:
    records = {k: v for k, v in BASELINE["declared"].items() if k.startswith(INTENT_PREFIXES)}
    if revision is not None:
        entry = BASELINE["revisions"][revision]
        records.update({k: v for k, v in entry["changed"].items() if k.startswith(INTENT_PREFIXES)})
        for name in entry["removed"]:
            records.pop(name, None)
    return records


def _cases() -> list[tuple[str | None, str]]:
    return [(rev, name) for rev in (None, *REVISIONS) for name in sorted(_expected(rev))]


def _revision(label: str | None) -> Revision | None:
    if label is None:
        return None
    context = BASELINE["revisions"][label]["context"]
    revision = revision_for(MODEL, context["firmware"], context["hardware"])
    assert revision.name == REVISIONS[label]
    return revision


@pytest.mark.parametrize(("revision", "name"), _cases())
def test_matches_baseline(revision: str | None, name: str) -> None:
    record = _expected(revision)[name]
    assert "wire" not in record and "admission" not in record
    if "error" in record:
        with pytest.raises(ValueError):
            frames(MODEL, _revision(revision), intent(name))
        return
    assert [frame.hex() for frame in frames(MODEL, _revision(revision), intent(name))] == record["frames"]
