"""Every registered model sends or refuses what master did, for each lamp identity the baseline recorded.

A record holds the request's arguments, master's final outcome (sent or refused) and its bytes. Each is replayed against
the model with the identity's rules applied: a sent record must produce the same bytes, a refused one must be refused.
An identity the rules cannot resolve yet is not ready: it is tested to be refused, never graded as bytes. Records the
rebuild has no command for are listed in UNGRADED with the reason.

Where a frame is rewritten on its way out, the baseline keeps what goes on the wire. effect.* records compile the
model's Studio template for the lowest DIY destination the baseline used. Video templates are recorded as compiled
settings, not frames; video.* frames are recorded with a video mode brightness of 0, where the integration sends the
lamp's own.
"""

import json
from collections.abc import Callable
from dataclasses import replace
from functools import cache
from pathlib import Path
from typing import Any

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.models.catalogue import studio
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import (
    IdentityUnknownError,
    Model,
    Read,
    VideoSetting,
    apply_rules,
)
from custom_components.ha_govee_led_ble.protocol.writers import video_settings
from custom_components.ha_govee_led_ble.runtime.intents import (
    BlankScreen,
    Brightness,
    Colour,
    ColourTemp,
    DreamviewSameBrightness,
    DreamviewSaturation,
    DreamviewSound,
    DreamviewSwitch,
    EdgeBrightness,
    Intent,
    MusicIntent,
    Power,
    Query,
    Scene,
    SegmentBrightness,
    SegmentColour,
    SegmentColourTemp,
    VideoIntent,
    WhiteBalance,
    frames,
    parts,
)

BASELINE = json.loads((Path(__file__).parents[2] / "tools/rebuild_baseline/baseline.json").read_text())["full"]
VIDEO_TEMPLATES = "effect.video."
# The baseline's context keys the rules can take; any other key is an input the rebuild lacks, which fails the test.
RULE_INPUTS = {"pact", "firmware", "hardware", "wifi"}
# A lamp newer than any rule's cut-off: the identity a model gets where master reads no version or protocol ID.
READY_VERSION = "99.99.99"
# video.* builders were called without the lamp's video brightness, so their frames carry 0.
BUILDER_BRIGHTNESS = 0
VIDEO_SETTINGS = {
    "video.white_balance": VideoSetting.WHITE_BALANCE,
    "video.relative_brightness": VideoSetting.RELATIVE_BRIGHTNESS,
    "video.blank_screen.on": VideoSetting.BLANK_SCREEN,
}
DREAMVIEW_INTENTS: dict[str, Callable[[dict[str, Any]], Intent]] = {
    "switch_group": lambda a: DreamviewSwitch(a["values"]["enabled"]),
    "same_brightness": lambda a: DreamviewSameBrightness(a["values"]["enabled"]),
    "saturation": lambda a: DreamviewSaturation(a["values"]["saturation"]),
    "sound": lambda a: DreamviewSound(a["values"]["enabled"], a["values"]["softness"]),
}
# Records the rebuild has no command for, by name prefix. A model that gains one removes its line and is graded.
UNGRADED = {
    "boolean.": "the rebuild has no boolean controls",
    "geometry.": "the rebuild has no installed geometry: a model's segment count and IC count are fixed",
    "installation.": "the rebuild has no installation commands",
    "power_on_behaviour.": "the rebuild has no power-on behaviour",
    "low_blue_light.": "the rebuild has no low blue light",
    "query.pact": "the rebuild takes the protocol ID from advertisements only",
    "query.bulk_status": "the rebuild has no bulk status query",
    "dreamview.query.": "the rebuild's DreamView reads are not mapped",
    "dreamview.member_": "the rebuild numbers DreamView members from the lamp itself, master from its first member",
    "dreamview.video_settings": "the rebuild names DreamView sample areas and contents, master numbers them",
    "dreamview.delete_group": "the rebuild has no DreamView group deletion",
    "dreamview.music": "the rebuild has no DreamView music",
    "video.black_border": "the rebuild has no black border",
    "video.hdr_contrast": "the rebuild has no HDR contrast",
    "video.whole_relative_brightness": "the rebuild has no whole-screen relative brightness",
    "video.sensitivity": "the rebuild has no video sensitivity",
    "video.saturation_register": "the rebuild has no saturation register",
    "video.hdmi_": "the rebuild has no HDMI settings",
    "video.color_calibration": "the rebuild has no colour calibration",
}
# Cases the rebuild's model does not yet reproduce, as (sku, label prefix, name prefix, reason). Remove one when fixed:
# each is strict, so a fixed case fails until its line is gone.
EARLY_NO_SOUND = (
    "master's 1/1 profile has no video sound effects, so master refuses them; the rebuild grants them to 1/1 from "
    "firmware 1.06.01 on hardware 1.x and 1.07.02 on hardware 3.x"
)
EARLY_NO_WHITE_BALANCE = (
    "master's 1/1 profile exposes no video white balance; the rebuild grants it by version on any protocol ID"
)
UNLISTED_DREAMVIEW = (
    "master grants DreamView only on 1/1, 2/1, 3/1 and 4/1; the rebuild treats an unlisted protocol ID like its newest "
    "and keeps DreamView"
)
SEGMENT_PAGE_LIMIT = (
    "master offers four segment pages on 3/1 hardware 3.x, which answers four records per page; the rebuild's query "
    "accepts any page number"
)
KNOWN_FAILURES: tuple[tuple[str, str, str, str], ...] = (
    ("H6199", "pact1-telink-fw1.6.1", "video.mode.part_sound_sat50", EARLY_NO_SOUND),
    ("H6199", "pact1.1-fw1.07.02-hw3.02.01", "video.mode.part_sound_sat50", EARLY_NO_SOUND),
    ("H6199", "pact1.1-fw1.10.04-hw3.03.99", "video.mode.part_sound_sat50", EARLY_NO_SOUND),
    ("H6199", "pact1.1-fw1.10.04-hw3.05.00", "video.mode.part_sound_sat50", EARLY_NO_SOUND),
    ("H6199", "pact1.1-fw1.10.04-hw3.03.99", "video.white_balance", EARLY_NO_WHITE_BALANCE),
    ("H6199", "pact1.1-fw1.10.04-hw3.04.00", "video.white_balance", EARLY_NO_WHITE_BALANCE),
    ("H6199", "pact1.1-fw1.10.04-hw3.05.00", "video.white_balance", EARLY_NO_WHITE_BALANCE),
    ("H6199", "pact5.1-", "dreamview.", UNLISTED_DREAMVIEW),
    ("H618A", "pact3-hw3", "query.segments.5", SEGMENT_PAGE_LIMIT),
)


@cache
def _facts(sku: str) -> dict[str, Any]:
    facts = studio(MODELS[sku].folder)
    assert facts is not None
    return facts


def _templates(sku: str) -> dict[str, Any]:
    return {template["id"]: template["content"] for template in _facts(sku)["catalogue"]["templates"]}


def _ungraded(name: str) -> str | None:
    return next((reason for prefix, reason in UNGRADED.items() if name.startswith(prefix)), None)


def _records(sku: str, label: str) -> dict[str, dict[str, Any]]:
    """Every record of an identity: the declared ones, replaced by the identity's changes, without its removals."""
    entry = BASELINE[sku]["revisions"][label]
    records = {**BASELINE[sku]["declared"], **entry["changed"]}
    for name in entry["removed"]:
        records.pop(name, None)
    return records


def _removed(sku: str, label: str) -> dict[str, dict[str, Any]]:
    return {name: BASELINE[sku]["declared"][name] for name in BASELINE[sku]["revisions"][label]["removed"]}


def _inputs(sku: str, label: str) -> dict[str, Any]:
    context = BASELINE[sku]["revisions"][label]["context"]
    unknown = context.keys() - RULE_INPUTS
    assert not unknown, f"{sku} {label} depends on {sorted(unknown)}, which the rebuild's rules cannot take yet"
    protocol_type, protocol_code = context["pact"]
    assert (protocol_type is None) == (protocol_code is None), f"{sku} {label} has a partial protocol ID"
    wifi_firmware, wifi_hardware = context.get("wifi", (None, None))
    return {
        "firmware": context["firmware"],
        "hardware": context["hardware"],
        "protocol_id": None if protocol_type is None else (protocol_type, protocol_code),
        "wifi_firmware": wifi_firmware,
        "wifi_hardware": wifi_hardware,
    }


@cache
def _resolved(sku: str, label: str) -> Model | None:
    """The model with the identity's rules applied; None where a rule needs a value the identity lacks."""
    inputs = _inputs(sku, label)
    try:
        return apply_rules(MODELS[sku], **inputs)
    except IdentityUnknownError:
        if not BASELINE[sku]["identity_independent"]:
            return None
    protocol_ids = MODELS[sku].protocol_ids
    ready = inputs | {"firmware": READY_VERSION, "hardware": READY_VERSION}
    return apply_rules(MODELS[sku], **ready | {"protocol_id": max(protocol_ids, default=None)})


def intent(model: Model, name: str, args: dict[str, Any]) -> Intent:
    """The request a record was made with, rebuilt from its arguments against the resolved model."""
    family, _, rest = name.partition(".")
    kind = rest.split(".")[0]
    match family, kind:
        case "power", _:
            return Power(args["on"])
        case "brightness", _:
            return Brightness(args["percent"])
        case "rgb", _:
            return Colour(tuple(args["rgb"]))
        case "color_temp", _:
            return ColourTemp(args["kelvin"])
        case "segment", "color":
            return SegmentColour(tuple((tuple(segments), tuple(rgb)) for segments, rgb in args["groups"]))
        case "segment", "brightness":
            return SegmentBrightness(tuple(args["segments"]), args["percent"])
        case "segment", "color_temp":
            return SegmentColourTemp(tuple(args["segments"]), args["kelvin"])
        case "query", _:
            return Query(Read(args["read"]), args.get("group", 0))
        case "scene", _:
            return Scene(args["key"])
        case "music", _:
            return MusicIntent(args["mode"], args["sensitivity"])
        case "dreamview", _:
            return DREAMVIEW_INTENTS[args["setting"]](args)
        case "effect", _:
            compiled = compile_content(model, _templates(model.sku.upper())[args["template"]], diy_code=args["slot"])
            intent_ = compiled.intent
            return replace(intent_, brightness=BUILDER_BRIGHTNESS) if isinstance(intent_, VideoIntent) else intent_
        case "video", "mode":
            return VideoIntent(
                args["mode"],
                whole_screen=args["whole_screen"],
                saturation=args["saturation"],
                sound_effects=args["sound_effects"],
                softness=args["softness"],
                brightness=BUILDER_BRIGHTNESS,
            )
        case "video", "relative_brightness":
            return EdgeBrightness(tuple(args["levels"]))
        case "video", "blank_screen":
            return BlankScreen(args["on"])
        case "video", "white_balance":
            return WhiteBalance(1)
    raise AssertionError(f"unmapped baseline record {name}")


def _frames(model: Model, sent: Intent) -> list[bytes]:
    return [frame for part in parts(sent) for frame in frames(model, part)]


def _ready_cases() -> list[tuple[str, str, str]]:
    return [
        (sku, label, name)
        for sku in sorted(MODELS.keys() & BASELINE.keys())
        for label in BASELINE[sku]["revisions"]
        if _resolved(sku, label) is not None
        for name in sorted(_records(sku, label))
        if _ungraded(name) is None
    ]


def _known_failure(sku: str, label: str, name: str) -> Any:
    for known_sku, label_prefix, name_prefix, reason in KNOWN_FAILURES:
        if (known_sku, label.startswith(label_prefix), name.startswith(name_prefix)) == (sku, True, True):
            return pytest.mark.xfail(reason=reason, strict=True)
    return ()


def _param(case: tuple[str, str, str]) -> Any:
    return pytest.param(*case, marks=_known_failure(*case))


CASES = _ready_cases()


@pytest.mark.parametrize(("sku", "label", "name"), [_param(case) for case in CASES])
def test_matches_baseline(sku: str, label: str, name: str) -> None:
    record, model = _records(sku, label)[name], _resolved(sku, label)
    assert model is not None
    if record["outcome"] == "refused":
        with pytest.raises(ValueError):  # noqa: PT011 - the baseline's messages differ
            _graded_frames(model, name, record)
        return
    assert _graded_frames(model, name, record) == record.get("wire", record["frames"])


def _graded_frames(model: Model, name: str, record: dict[str, Any]) -> list[str]:
    if name in VIDEO_SETTINGS:
        return _video_setting_frames(model, name, record)
    if name.startswith(VIDEO_TEMPLATES):
        return _video_template(model, name, record)
    return [frame.hex() for frame in _frames(model, intent(model, name, record["args"]))]


def _video_setting_frames(model: Model, name: str, record: dict[str, Any]) -> list[str]:
    """A video setting is sent only where the identity's rules grant it, in the bytes master's builder made."""
    setting = VIDEO_SETTINGS[name]
    if setting not in model.video_settings:
        raise ValueError(f"{model.sku} does not grant {setting}")
    if name == "video.white_balance":  # master's builder takes raw gains; the rebuild's intents take a position
        return [video_settings.white_balance(*record["args"]["gains"]).hex()]
    return [frame.hex() for frame in _frames(model, intent(model, name, record["args"]))]


def _video_template(model: Model, name: str, record: dict[str, Any]) -> list[str]:
    """Compiled settings, not bytes: the template's mode and settings must be the baseline's."""
    profile = intent(model, name, record["args"])
    if record["outcome"] == "refused":
        return [frame.hex() for frame in _frames(model, profile)]
    assert isinstance(profile, VideoIntent) and model.video is not None
    payload = json.loads(bytes.fromhex(record["frames"][0]))
    given = {type(setting): setting for setting in profile.settings}
    white_balance, edges, blank = given[WhiteBalance], given[EdgeBrightness], given[BlankScreen]
    assert isinstance(white_balance, WhiteBalance) and isinstance(edges, EdgeBrightness)
    assert isinstance(blank, BlankScreen)
    assert (profile.mode, white_balance.position, blank.enabled) == (
        payload["mode"],
        payload["white_balance_position"],
        payload["blank_screen"],
    )
    assert (profile.whole_screen, profile.saturation, profile.sound_effects, profile.softness) == (
        payload["full_screen"],
        payload["saturation"],
        payload["sound_effects"],
        payload["sound_effects_softness"],
    )
    assert model.video.white_balance[white_balance.position - 1] == tuple(payload["white_balance_wire"])
    assert edges.levels == tuple(payload["relative_brightness"])
    return json.loads(json.dumps(record["frames"]))


def _removed_cases() -> list[tuple[str, str, str]]:
    return [
        (sku, label, name)
        for sku in sorted(MODELS.keys() & BASELINE.keys())
        for label in BASELINE[sku]["revisions"]
        if _resolved(sku, label) is not None
        for name in sorted(_removed(sku, label))
        if _ungraded(name) is None and not name.startswith(VIDEO_TEMPLATES) and name not in VIDEO_SETTINGS
    ]


@pytest.mark.parametrize(("sku", "label", "name"), [_param(case) for case in _removed_cases()])
def test_commands_the_baseline_removed_are_refused(sku: str, label: str, name: str) -> None:
    model = _resolved(sku, label)
    assert model is not None
    with pytest.raises(ValueError):  # noqa: PT011 - the baseline's messages differ
        _frames(model, intent(model, name, _removed(sku, label)[name]["args"]))


def _removed_video_settings() -> list[tuple[str, str, str]]:
    return [
        (sku, label, name)
        for sku in sorted(MODELS.keys() & BASELINE.keys())
        for label in BASELINE[sku]["revisions"]
        if _resolved(sku, label) is not None
        for name in sorted(_removed(sku, label))
        if name in VIDEO_SETTINGS
    ]


@pytest.mark.parametrize(("sku", "label", "name"), [_param(case) for case in _removed_video_settings()])
def test_video_settings_the_baseline_removed_are_not_granted(sku: str, label: str, name: str) -> None:
    model = _resolved(sku, label)
    assert model is not None
    assert VIDEO_SETTINGS[name] not in model.video_settings


NOT_READY = [
    (sku, label)
    for sku in sorted(MODELS.keys() & BASELINE.keys())
    for label in BASELINE[sku]["revisions"]
    if _resolved(sku, label) is None
]


@pytest.mark.parametrize(("sku", "label"), NOT_READY)
def test_an_identity_missing_what_the_rules_need_is_not_ready(sku: str, label: str) -> None:
    with pytest.raises(IdentityUnknownError):
        apply_rules(MODELS[sku], **_inputs(sku, label))


def test_every_registered_model_contributes_byte_cases() -> None:
    assert {sku for sku, _label, name in CASES if "frames" in _records(sku, _label)[name]} == set(MODELS)


def test_every_record_is_graded_or_listed_as_ungraded() -> None:
    names = {name for sku in MODELS.keys() & BASELINE.keys() for name in BASELINE[sku]["declared"]}
    unmapped = []
    for name in sorted(names):
        if _ungraded(name) is None:
            record = next(BASELINE[sku]["declared"][name] for sku in MODELS if name in BASELINE[sku]["declared"])
            model = MODELS[next(sku for sku in MODELS if name in BASELINE[sku]["declared"])]
            try:
                if name not in VIDEO_SETTINGS and not name.startswith(VIDEO_TEMPLATES):
                    intent(model, name, record["args"])
            except AssertionError:
                unmapped.append(name)
    assert not unmapped, f"records neither graded nor listed in UNGRADED: {unmapped}"


def test_every_model_has_a_baseline() -> None:
    missing = set(MODELS) - set(BASELINE)
    assert not missing, f"no full baseline for {sorted(missing)}: capture it first (tools/rebuild_baseline)"
