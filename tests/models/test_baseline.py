"""Every model's frames match the pre-rebuild byte baseline for each identity it recorded.

effect.* entries compile the model's Studio template; the baseline recorded them with the model's lowest DIY
destination (0 where it has none). Where the previous release rewrote a frame on its way out, the baseline keeps what
went on the wire, which is what the rebuild sends. The previous release built video templates' bytes when applied, so
the baseline holds their compiled settings, not frames. It built video.* frames without asking the lamp's identity.
"""

import json
from dataclasses import replace
from functools import cache
from pathlib import Path
from typing import Any

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.models.catalogue import studio
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import Model, Read, VideoSetting, VideoSettings, apply_rules
from custom_components.ha_govee_led_ble.protocol.writers import video_settings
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
    VideoIntent,
    frames,
)

BASELINE = json.loads((Path(__file__).parents[2] / "tools/rebuild_baseline/baseline.json").read_text())["full"]
INTENT_PREFIXES = ("power.", "brightness.", "rgb.", "color_temp.", "segment.", "query.", "scene.", "music.", "effect.")
RED, GREEN, BLUE = (255, 0, 0), (0, 255, 0), (0, 0, 255)
RGB = {"red": RED, "white": (255, 255, 255), "123456": (0x12, 0x34, 0x56), "black": (0, 0, 0)}
KELVIN = {"min": 2000, "mid": 5500, "max": 9000, "below_min": 1500, "off_grid": 5549}
HALF = 7  # the baseline's "half" selection
VIDEO_TEMPLATES = "effect.video."
VIDEO = "video."
REFUSED = "ValueError"
# What the baseline's video.* frames asked for.
GAIN = 0x80
EDGES = (50, 60, 70, 80)
PART_SOUND_SAT50 = VideoSettings(whole_screen=False, saturation=50, sound_effects=True)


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
    records = {k: v for k, v in BASELINE[sku]["declared"].items() if k.startswith(INTENT_PREFIXES)}
    entry = BASELINE[sku]["revisions"][label]
    records.update({k: v for k, v in entry["changed"].items() if k.startswith(INTENT_PREFIXES)})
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


@pytest.mark.parametrize(("sku", "label", "name"), CASES)
def test_matches_baseline(sku: str, label: str, name: str) -> None:
    record = _expected(sku, label)[name]
    assert "admission" not in record
    if "error" in record:
        with pytest.raises(ValueError):  # noqa: PT011 - the baseline holds the previous release's messages
            frames(_model(sku, label), intent(sku, name))
        return
    if name.startswith(VIDEO_TEMPLATES):
        _video_template(sku, label, name, record)
        return
    wire = record.get("wire", record["frames"])
    if any(sent.startswith(REFUSED) for sent in wire):  # the previous release built the frame, then refused to send it
        with pytest.raises(ValueError):  # noqa: PT011 - the baseline holds the previous release's messages
            frames(_model(sku, label), intent(sku, name))
        return
    assert [frame.hex() for frame in frames(_model(sku, label), intent(sku, name))] == wire


def _video_template(sku: str, label: str, name: str, record: dict[str, Any]) -> None:
    profile = intent(sku, name)
    model = _model(sku, label)
    if "error" in record:  # the previous release could not build it for this lamp
        with pytest.raises(ValueError):  # noqa: PT011 - the baseline holds the previous release's messages
            frames(model, profile)
        return
    assert isinstance(profile, VideoIntent)
    assert model.video is not None and profile.settings is not None and profile.white_balance is not None
    payload = json.loads(bytes.fromhex(record["frames"][0]))
    assert (profile.mode, profile.white_balance, profile.blank_screen) == (
        payload["mode"],
        payload["white_balance_position"],
        payload["blank_screen"],
    )
    settings = profile.settings
    assert (settings.whole_screen, settings.saturation, settings.sound_effects, settings.softness) == (
        payload["full_screen"],
        payload["saturation"],
        payload["sound_effects"],
        payload["sound_effects_softness"],
    )
    assert model.video.white_balance[profile.white_balance - 1] == tuple(payload["white_balance_wire"])
    assert profile.edges == tuple(payload["relative_brightness"])


def _video_frame(sku: str, name: str) -> list[bytes]:
    """Every setting granted: the baseline did not ask the lamp's identity."""
    model = MODELS[sku]
    assert model.video is not None and model.video.blank_screen is not None
    granted = replace(model, video_sound_effects=True, video_registers=frozenset(VideoSetting))
    policy = model.video.blank_screen
    match name.split("."):
        case ["video", "mode", "part_sound_sat50"]:
            return frames(granted, VideoIntent("movie", PART_SOUND_SAT50))
        case ["video", "mode", slug]:
            return frames(granted, VideoIntent(slug))
        case ["video", "white_balance"]:  # raw gains, not a position on the scale
            return [video_settings.white_balance(GAIN, GAIN)]
        case ["video", "relative_brightness"]:
            return frames(granted, VideoIntent("movie", edges=EDGES))[1:]
        case ["video", "blank_screen", "on"]:
            return [
                video_settings.blank_screen(
                    True, policy.detection, policy.low_brightness_seconds, policy.same_tone_seconds
                )
            ]
    raise AssertionError(f"unmapped baseline video frame {name}")


VIDEO_CASES = [
    (sku, name)
    for sku in sorted(MODELS.keys() & BASELINE.keys())
    for name in BASELINE[sku]["declared"]
    if name.startswith(VIDEO)
]


@pytest.mark.parametrize(("sku", "name"), VIDEO_CASES)
def test_video_frames_match_baseline(sku: str, name: str) -> None:
    assert [frame.hex() for frame in _video_frame(sku, name)] == BASELINE[sku]["declared"][name]["frames"]


REGISTER_RECORDS = {
    "video.white_balance": VideoSetting.WHITE_BALANCE,
    "video.relative_brightness": VideoSetting.RELATIVE_BRIGHTNESS,
    "video.blank_screen.on": VideoSetting.BLANK_SCREEN,
}


@pytest.mark.parametrize(
    ("sku", "label"), sorted({(sku, label) for sku, label, name in CASES if name.startswith(VIDEO_TEMPLATES)})
)
def test_video_registers_the_baseline_removed_are_refused(sku: str, label: str) -> None:
    removed = {
        REGISTER_RECORDS[name] for name in BASELINE[sku]["revisions"][label]["removed"] if name in REGISTER_RECORDS
    }
    assert not removed & _model(sku, label).video_settings


def test_every_model_has_a_baseline() -> None:
    assert set(MODELS) <= set(BASELINE)
