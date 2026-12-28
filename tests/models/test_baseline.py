"""Every registered model sends or refuses what master did, for each lamp identity the baseline recorded.

A record holds the request's arguments, master's final outcome (sent or refused) and its bytes. Each is replayed against
the model with the identity resolved: a sent record must produce the same bytes, a refused one must be refused.
An identity the rules cannot resolve yet is not ready. An inadmissible identity is graded on the refusal to resolve
instead of on bytes. Records the rebuild has no command for are listed in UNGRADED with the reason.

Where a frame is rewritten on its way out, the baseline keeps what goes on the wire. effect.* records compile the
model's Studio template for the lowest DIY destination the baseline used. Video templates are recorded as compiled
settings, not frames; video.* frames are recorded with a video mode brightness of 0, where the integration sends the
lamp's own.
"""

import inspect
import json
import re
from collections.abc import Callable, Iterable
from contextlib import suppress
from dataclasses import dataclass, replace
from functools import cache
from pathlib import Path
from typing import Any

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content, content_route
from custom_components.ha_govee_led_ble.effects.content import PAINTED_KIND, PALETTE_COMBINED_KIND, PALETTE_KIND
from custom_components.ha_govee_led_ble.effects.templates import music_template, video_template
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.h605c.video import CaptureStyle, InlineVideoState
from custom_components.ha_govee_led_ble.models.identity import (
    Advertised,
    IdentityUnresolvedError,
    IdentityValue,
    NameChosen,
    ProtocolRules,
)
from custom_components.ha_govee_led_ble.models.product import Product, Resolved
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.video import WhiteBalanceScale
from custom_components.ha_govee_led_ble.models.vocab import (
    MUSIC_PALETTE,
    ProtocolId,
    Read,
    Register,
    VideoSetting,
    part_mask_bits,
)
from custom_components.ha_govee_led_ble.protocol.writers import video_settings
from custom_components.ha_govee_led_ble.runtime.encryption import EncryptionLatch, EncryptionSession
from custom_components.ha_govee_led_ble.runtime.identity import Identity
from custom_components.ha_govee_led_ble.runtime.intents import (
    BlackBorder,
    BlankScreen,
    Brightness,
    Colour,
    ColourTemp,
    DreamviewSameBrightness,
    DreamviewSample,
    DreamviewSaturation,
    DreamviewSound,
    DreamviewSwitch,
    EdgeBrightness,
    Intent,
    MusicIntent,
    PartPower,
    Power,
    Query,
    RunAction,
    Scene,
    SegmentBrightness,
    SegmentColour,
    SegmentColourTemp,
    SetOwn,
    SetRegister,
    VideoIntent,
    VideoRegister,
    WhiteBalance,
    WholeRelativeBrightness,
    complete,
    edit_video,
    frames,
    steps,
)
from tests.fake_lamp import frame
from tests.identified import names, protocol_ids, resolve_for
from tests.lamps import DIRECT_VIDEO, HRGBIC
from tests.templates import templates as lamp_templates
from tools.rebuild_baseline.expectations import (
    KNOWN_FAILURES,
    NOT_READY_PINNED,
    REFERENCE_FRAMES,
    UNGRADED,
)
from tools.rebuild_baseline.identities import HISTORICAL_SKUS, MASTER_COMMIT, identities_for, identity_context

CAPTURE = json.loads((Path(__file__).parents[2] / "tools/rebuild_baseline/baseline.json").read_text())
BASELINE = CAPTURE["full"]
REGISTERED = frozenset(MODELS)  # Before fixtures install synthetic lamps.
VIDEO_TEMPLATES = "effect.video."
# A lamp past every rule's cut-off: the identity a model gets where master reads no version or protocol ID.
READY_VERSION = "99.99.99"
LOWEST_VERSION = "0.0.0"
QUALIFYING_BOARD = ("2.04.00", "2.01.00")  # firmware and hardware that open a board-gated rule
VERSIONS_ONLY_GATE_THE_ADVERTISED_CONTROLLER = frozenset({"H6179"})  # its recorded identities carry no versions
# video.* builders were called without the lamp's video brightness, so their frames carry 0.
BUILDER_BRIGHTNESS = 0
VIDEO_SETTINGS = {
    "video.white_balance": VideoSetting.WHITE_BALANCE,
    "video.relative_brightness": VideoSetting.RELATIVE_BRIGHTNESS,
    "video.whole_relative_brightness": VideoSetting.WHOLE_RELATIVE_BRIGHTNESS,
    "video.blank_screen.on": VideoSetting.BLANK_SCREEN,
    "video.black_border.on": VideoSetting.BLACK_BORDER,
    "video.hdr_contrast": "hdr_contrast",
}
DREAMVIEW_INTENTS: dict[str, Callable[[dict[str, Any]], Intent]] = {
    "video_settings": lambda a: DreamviewSample(
        ("all", "part")[a["values"]["apply_area"]], ("game", "movie")[a["values"]["content_mode"]]
    ),
    "switch_group": lambda a: DreamviewSwitch(a["values"]["enabled"]),
    "same_brightness": lambda a: DreamviewSameBrightness(a["values"]["enabled"]),
    "saturation": lambda a: DreamviewSaturation(a["values"]["saturation"]),
    "sound": lambda a: DreamviewSound(a["values"]["enabled"], a["values"]["softness"]),
}


def _installed(model: Resolved, *, lights: int | None = None, configured_strings: int | None = None) -> Resolved:
    unit = model.unit
    return resolve_for(
        model.product,
        protocol=unit.protocol,
        firmware=unit.firmware.text,
        hardware=unit.hardware.text,
        wifi_firmware=unit.wifi_firmware.text,
        wifi_hardware=unit.wifi_hardware.text,
        lights=lights,
        configured_strings=configured_strings,
    )


def _resolve_record(
    product: Product,
    firmware: str | None,
    hardware: str | None,
    protocol_id: tuple[int, int] | None,
    wifi_firmware: str | None = None,
    wifi_hardware: str | None = None,
    name: str | None = None,
) -> Resolved:
    """Without a name, a recorded ID must select rules by itself: no name form may admit it instead."""
    pair = ProtocolId(*protocol_id) if protocol_id else None
    candidates = [
        product.identified(Advertised(each, pair, settled=True)) for each in ((name,) if name else names(product.sku))
    ]
    by_id = pair is not None and bool(product.protocols) and not name

    def admits(decision: object) -> bool:
        if isinstance(decision, NameChosen):
            return not by_id or decision.reported == pair
        return isinstance(decision, ProtocolRules)

    chosen = next((each for each in candidates if admits(each.decision)), None)
    if chosen is None:
        chosen = next(each for each in candidates if not isinstance(each.decision, (ProtocolRules, NameChosen)))
    return product.resolve(
        chosen,
        firmware=firmware,
        hardware=hardware,
        wifi_firmware=wifi_firmware,
        wifi_hardware=wifi_hardware,
    )


@cache
def _templates(sku: str, lights: int | None = None) -> dict[str, Any]:
    templates: dict[str, Any] = {}
    candidates = [
        _installed(m, lights=lights) if lights is not None and Read.PHYSICAL_IC_COUNT in m.reads else m
        for m in MODELS[sku].variants
    ]
    for resolved in candidates:
        authored = dict(lamp_templates(resolved))
        if resolved.sku == "H60B2":
            authored["template:native-diy:fade"] = {
                "kind": PALETTE_KIND,
                "family": 0,
                "style": 0,
                "speed": 50,
                "palette": [list(colour) for colour in MUSIC_PALETTE],
            }
        if resolved.paint is not None:
            capacity = resolved.lights if resolved.paint.addressing == "lights" else resolved.segments
            if capacity:
                authored["template:paint"] = {
                    "kind": PAINTED_KIND,
                    "effect": resolved.paint.default_style,
                    "speed": resolved.paint.speed.start,
                    "brightness": resolved.paint.brightness.start,
                    "segments": [None] * capacity,
                }
                if resolved.paint.background_brightness is not None:
                    authored["template:paint"]["background_brightness"] = resolved.paint.background_brightness.start
                if sku == "H6072":
                    authored["template:paint"]["background"] = [255, 255, 255]
        if resolved.palette is not None:
            for family in resolved.palette.families:
                for style in family.substyles:
                    content = {
                        "kind": PALETTE_KIND,
                        "family": family.code,
                        "style": style.code,
                        "speed": 50,
                        "palette": [list(colour) for colour in resolved.palette.default_colours[: family.palette_max]],
                    }
                    authored[f"template:single:{family.code}:{style.code}"] = content
                    if family.supports_multi:
                        authored[f"template:multi:{family.code}:{style.code}"] = {
                            **content,
                            "kind": PALETTE_COMBINED_KIND,
                            "effects": [{"family": family.code, "style": style.code}],
                        }
        if resolved.music is not None:
            authored.update(
                {f"template:music:{mode.slug}": music_template(resolved, mode.slug) for mode in resolved.music.modes}
            )
        if resolved.video is not None:
            authored.update(
                {f"template:video:{mode.slug}": video_template(resolved, mode.slug) for mode in resolved.video.modes}
            )
        for template_id, content in authored.items():
            current = templates.get(template_id)
            score = (content.get("sensitivity", 0), sum(value is not None for value in content.values()))
            current_score = (
                (-1, -1)
                if current is None
                else (current.get("sensitivity", 0), sum(value is not None for value in current.values()))
            )
            if score > current_score:
                templates[template_id] = content
    return templates


_DREAMVIEW_QUERY = {
    "switch_group": Read.DREAMVIEW,
    "member_brightness": Read.DREAMVIEW_BRIGHTNESS,
    "same_brightness": Read.DREAMVIEW_SAME_BRIGHTNESS,
    "member_connect": Read.DREAMVIEW_MEMBERS,
    "saturation": Read.DREAMVIEW_SATURATION,
    "video_settings": Read.DREAMVIEW_SAMPLE,
    "sound": Read.DREAMVIEW_SOUND,
}


def _ungraded(name: str, sku: str = "") -> str | None:
    if sku == "H66A0" and name.startswith("dreamview."):
        return {
            "dreamview.member_brightness": "Master recorded a member index, not a group-brightness request.",
            "dreamview.member_connect": "No fresh member roster identifies the target of master's connection request.",
            "dreamview.delete_group": "Destructive group management is excluded.",
        }.get(name)
    return next((reason for prefix, reason in UNGRADED.items() if name.startswith(prefix)), None)


def _geometry_target(model: Resolved, name: str, args: dict[str, Any]) -> tuple[Resolved, str]:
    """Resolve geometry records against their installed light count or configured strings."""
    geometry = args.get("geometry", {})
    if name.startswith("geometry.strings") and "strings" in geometry:
        if model.geometry.configured_strings is None:
            raise ValueError(f"{model.sku} has no configured strings")
        return _installed(model, configured_strings=geometry["strings"]), name.split(".", 2)[2]
    if name.startswith("geometry.ic") and "ic_count" in args.get("geometry", {}):
        if Read.PHYSICAL_IC_COUNT not in model.reads:
            raise ValueError(f"{model.sku} does not read an installed light count")
        _, _, rest = name.partition(".")
        _, _, inner = rest.partition(".")
        return _installed(model, lights=geometry["ic_count"]), inner
    if model.sku == "H7020":
        # The unlabelled vectors address 30 bulbs, including sections 16 through 30.
        return _installed(model, configured_strings=2), name
    return model, name


def _records(sku: str, label: str) -> dict[str, dict[str, Any]]:
    """Every record of an identity: the declared ones, replaced by the identity's changes, without its removals."""
    entry = BASELINE[sku]["revisions"][label]
    records = {**BASELINE[sku]["declared"], **entry["changed"]}
    for name in entry["removed"]:
        records.pop(name, None)
    return records


@pytest.mark.parametrize("label", [label for label in BASELINE["H8604"]["revisions"] if "-wifi-" in label])
def test_hdmi_video_wire_formats(label: str) -> None:
    """Replay the two historical encodings, not the transposed version gate that selected them."""
    records = _records("H8604", label)
    for name in ("video.mode.movie", "video.mode.part_sound_sat50"):
        args = records[name]["args"]
        separate = label == "pact1.1-wifi-fw2.01.11-hw2.02.11"
        mode = frame(
            0x33,
            5,
            0,
            0,
            9 if args["whole_screen"] else 8,
            100 if separate else args["saturation"],
            int(args["sound_effects"]),
            2,
            args["softness"],
        )
        frames = [mode.hex()]
        if separate:
            frames.append(frame(0x33, 0xA9, 14, 1, args["saturation"]).hex())
        assert frames == records[name]["frames"]


@pytest.mark.parametrize("hdr", [False, True])
def test_hdmi_selection_keeps_mode_settings_without_rewriting_independent_saturation(hdr: bool) -> None:
    model = resolve_for(MODELS["H8604"], wifi_firmware="2.02.11" if hdr else None, wifi_hardware="2.01.11")
    assert model.video and bool(model.video.contract.apart) is hdr
    reported = {
        "video_whole_screen": True,
        "video_saturation": 73,
        "video_mode_saturation": 41,
        "video_sound_effects": True,
        "video_softness": 27,
    }
    intent = complete(VideoIntent("movie"), reported.get, model=model)

    assert [packet for step in steps(model, intent) for packet in frames(model, step)] == [
        frame(0x33, 5, 0, 0, 9, 41 if hdr else 73, 1, 2, 27)
    ]


def _union(sku: str) -> dict[str, dict[str, Any]]:
    """A representative record of every request any identity of the SKU, or its declaration, made."""
    union = dict(BASELINE[sku]["declared"])
    for entry in BASELINE[sku]["revisions"].values():
        for name, record in entry["changed"].items():
            union.setdefault(name, record)
    return union


def _absent(sku: str, label: str) -> dict[str, dict[str, Any]]:
    """Requests master never granted this identity, whether or not the declaration did."""
    granted = _records(sku, label)
    return {
        name: record
        for name, record in _union(sku).items()
        if name not in granted and record["outcome"] != "master_fault"
    }


H6182_COMMAND_PROFILES = {
    (None, None): None,
    (1, None): None,
    (1, 1): ProtocolId(1, 1),
    (2, 1): ProtocolId(2, 1),
    (2, 2): ProtocolId(2, 2),
}


def test_h6182_discovery_is_ungraded_without_observed_names() -> None:
    revisions = BASELINE["H6182"]["revisions"]
    assert len(revisions) == 34
    assert all("name" not in revision["context"] for revision in revisions.values())


def _inputs(sku: str, label: str) -> dict[str, Any]:
    """The identity as product inputs: whatever master was given, with no invented value."""
    context = BASELINE[sku]["revisions"][label]["context"]
    protocol_type, protocol_code = context["pact"]
    wifi_firmware, wifi_hardware = context.get("wifi", (None, None))
    inputs: dict[str, Any] = {
        "firmware": context["firmware"],
        "hardware": context["hardware"],
        "protocol_id": None if protocol_type is protocol_code is None else (protocol_type, protocol_code),
        "wifi_firmware": wifi_firmware,
        "wifi_hardware": wifi_hardware,
    }
    controller = context.get("identified_by")
    if sku == "H6182":
        # Replay the command profile directly.  No discovery name was recorded.
        inputs["protocol_id"] = H6182_COMMAND_PROFILES[protocol_type, protocol_code]
        controller = None
    elif controller is not None and sku in {"H6138", "H6139", "H6159", "H6181"}:
        if controller == "name":
            complete = protocol_code is not None
            inputs |= {"protocol_id": inputs["protocol_id"] if complete else None, "name": f"ihoment_{sku}_EEFF"}
        controller = None  # master qualified "versions" from the pact, versions and marker the rules already take
    configured = context.get("configured")
    if sku == "H6102":
        identity = Identity(MODELS[sku])
        identity.update({name: context[name] for name in ("firmware", "hardware") if context[name] is not None})
        inputs.update(firmware=identity.firmware, hardware=identity.hardware)
        configured = None
    marker = context.get("plaintext_marker")
    if sku == "H6181" and marker:
        session = EncryptionSession("00:00:00:00:00:00", EncryptionLatch())
        session.select(b"\x00")
        assert session.ready and session.encode(b"query") == (b"query",)
        marker = None
    qualification = {
        "identified_by": controller,  # "name", "versions" or absent
        "plaintext_marker": marker,
        "configured": configured,
    }
    return inputs | {key: value for key, value in qualification.items() if value is not None}


def _missing_required(sku: str, label: str) -> list[IdentityValue]:
    """The values setup waits for that the identity lacks (protocol ID and light count come from the record itself)."""
    inputs = _inputs(sku, label)
    needs = {value for value in IdentityValue if Read(value.value) in MODELS[sku].required_reads} - {
        IdentityValue.PROTOCOL_ID,
        IdentityValue.PHYSICAL_IC_COUNT,
        IdentityValue.CONFIGURED_STRINGS,
    }
    if sku == "H6182" and inputs["protocol_id"] is None:
        needs -= {IdentityValue.FIRMWARE}
    if not MODELS[sku].name_chosen and "name" not in inputs:
        needs |= {IdentityValue.PROTOCOL_ID}
    return [value for value in sorted(needs) if inputs[value.value] is None]


def _missing_inputs(sku: str, label: str) -> list[str]:
    taken = inspect.signature(_resolve_record).parameters
    return sorted(key for key in _inputs(sku, label) if key not in taken)


def _records_version(sku: str, field: str) -> bool:
    return any(entry["context"][field] is not None for entry in BASELINE[sku]["revisions"].values())


def _version_independent(sku: str, inputs: dict[str, Any]) -> bool:
    """Whether no version changes what this recorded identity resolves to (its ID fails every versioned case)."""
    probes = ((LOWEST_VERSION, LOWEST_VERSION), (READY_VERSION, READY_VERSION), QUALIFYING_BOARD)
    try:
        resolved = [_resolve_record(MODELS[sku], **inputs | {"firmware": fw, "hardware": hw}) for fw, hw in probes]
    except IdentityUnresolvedError:
        return False
    return all(model == resolved[0] for model in resolved)


def _refused(sku: str, label: str) -> bool:
    """Identification refuses a missing or unlisted protocol ID unless the model chooses rules by name for it."""
    product, pid = MODELS[sku], _inputs(sku, label)["protocol_id"]
    pair = ProtocolId(*pid) if pid else None
    by_name = NameChosen(pair) if pair else NameChosen()
    return pid not in protocol_ids(product) and all(
        product.identify(Advertised(name, pair, settled=True)) != by_name for name in names(sku)
    )


@cache
def _resolved(sku: str, label: str) -> Resolved | None:
    """The model with the identity resolved; None where a rule needs a value the identity lacks, or an input
    the rebuild cannot take yet (which fails test_the_rebuild_takes_every_recorded_input)."""
    if _missing_inputs(sku, label) or _refused(sku, label):
        return None
    inputs = _inputs(sku, label)
    missing = _missing_required(sku, label)
    if not missing:
        return _resolve_record(MODELS[sku], **inputs)
    if all(not _records_version(sku, value.value) for value in missing):
        probes = [
            _resolve_record(MODELS[sku], **inputs | {value.value: version for value in missing})
            for version in (LOWEST_VERSION, READY_VERSION)
        ]
        if probes[0] == probes[1]:
            return probes[1]
    if sku in VERSIONS_ONLY_GATE_THE_ADVERTISED_CONTROLLER and _version_independent(sku, inputs):
        return _resolve_record(MODELS[sku], **inputs | {"firmware": READY_VERSION, "hardware": READY_VERSION})
    if not BASELINE[sku]["identity_independent"]:
        return None
    return _resolve_record(MODELS[sku], **inputs | {"firmware": READY_VERSION, "hardware": READY_VERSION})


def _music_name(model: Resolved, name: str) -> str:
    if model.music is not None and name.startswith("mode_") and name[5:].isdigit():
        return next((mode.slug for mode in model.music.modes if mode.code == int(name[5:])), name)
    return name


_BOOLEAN_REGISTERS = {
    "gradual": Register.GRADUAL,
    "power_off_memory": Register.POWER_ON_BEHAVIOUR,
    "limit": Register.CURRENT_LIMIT,
    "local_sound_enabled": "local_sound_enabled",
    "quiet_start": "quiet_start",
    "pairing_prompt": "pairing_prompt",
    "dreamview_laser": "dreamview_laser",
}


def _effect_template(model: Resolved, template_id: str, lights: int | None) -> dict[str, Any]:
    if template_id.startswith("template:music:"):
        with suppress(KeyError):  # A mode this identity lacks is refused when it is compiled.
            return music_template(model, template_id.removeprefix("template:music:"))
    template = _templates(model.sku.upper(), lights).get(template_id)
    if template is None:
        raise ValueError(f"{model.sku} has no template {template_id}")
    # The SKU-wide cache can supply a later controller's palette for an editor that predates it.
    if template_id.startswith("template:single:") and model.palette is not None:
        for family in model.palette.families:
            if family.code == template["family"]:
                return {**template, "palette": template["palette"][: family.palette_max]}
    return template


def intent(model: Resolved, name: str, args: dict[str, Any]) -> Intent:
    """The request a record was made with, rebuilt from its arguments against the resolved model."""
    family, _, rest = name.partition(".")
    kind = rest.split(".")[0]
    match family, kind:
        case "boolean", _ if (register := _BOOLEAN_REGISTERS.get(kind)) is not None:
            if (read := model.register_read(register)) is None and register not in Read:
                raise ValueError(f"{model.sku} lacks {kind}")
            return Query(read or register) if rest.endswith(".query") else SetRegister(register, int(args["on"]))
        case "boolean", _:
            if rest.endswith(".query"):
                return Query(Read.PARTS)
            key = args["control"].removesuffix("_enabled")
            mask = None
            if model.commands.writers.part_mask is not None and len(model.parts) == 2 and "sibling_enabled" in args:
                mask = sum(
                    1 << part.enable
                    for part in model.parts
                    if (args["on"] if part.key == key else args["sibling_enabled"])
                )
            return PartPower(key, args["on"], mask)
        case "power_on_behaviour" | "low_blue_light", "query":
            return Query(family)
        case "low_blue_light", "set":
            return SetOwn(family, {name: args[name] for name in ("enabled", "level") if args[name] is not None})
        case "installation", "refresh_ic":
            return RunAction("refresh_installation")
        case "installation", "configured_strings":
            return SetRegister(Register.CONFIGURED_STRINGS, args["count"])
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
            return Query(args["read"], args.get("group", 0))
        case "scene", _:
            return Scene(args["key"])
        case "music", _:
            return MusicIntent(_music_name(model, args["mode"]), args["sensitivity"])
        case "dreamview", "query":
            return Query(_DREAMVIEW_QUERY[args["setting"]])
        case "dreamview", _:
            return DREAMVIEW_INTENTS[args["setting"]](args)
        case "effect", _:
            lights = args.get("geometry", {}).get("ic_count")
            template_id = args["template"]
            if template_id == "template:h7025:16":
                template_id = "template:single:12:5"
            if template_id.startswith("template:music:"):
                template_id = f"template:music:{_music_name(model, template_id.removeprefix('template:music:'))}"
            template = _effect_template(model, template_id, lights)
            try:
                compiled = compile_content(model, template, diy_code=args["slot"], draft=True)
            except EffectError:  # a fixed-route effect refuses the recorded fallback destination; master took none
                route = content_route(model, template)
                if route is None or route.fixed_code is None:
                    raise
                compiled = compile_content(model, template, draft=True)
            intent_ = compiled.intent
            if model.video and model.video.inline_zones:
                return intent_
            if not isinstance(intent_, VideoIntent):
                return intent_
            return replace(intent_, brightness=BUILDER_BRIGHTNESS, reported=frozenset({"brightness"}))
        case "video", _:
            return _video_intent(model, kind, args)
    raise AssertionError(f"unmapped baseline record {name}")


def _video_intent(model: Resolved, kind: str, args: dict[str, Any]) -> Intent:
    match kind:
        case "hdmi_input":
            return VideoRegister("hdmi_input", args["input"])
        case "hdmi_box_light":
            return VideoRegister("hdmi_box_light", (args["on"], args["level"], False, args["input"]))
        case "color_calibration" | "color_calibration_red":
            return VideoRegister("colour_calibration", tuple(args["channels"]))
        case "saturation_register":
            return VideoRegister("video_saturation", args["level"])
        case "sensitivity":
            return VideoRegister("video_sensitivity", args["level"])
        case "mode":
            return VideoIntent(
                args["mode"],
                whole_screen=args["whole_screen"],
                saturation=args["saturation"],
                sound_effects=args["sound_effects"],
                softness=args["softness"],
                brightness=None if model.video and model.video.fresh else BUILDER_BRIGHTNESS,
                reported=frozenset({"brightness"}),
            )
        case "relative_brightness":
            return EdgeBrightness(tuple(args["levels"]))
        case "whole_relative_brightness":
            return WholeRelativeBrightness(args["level"])
        case "blank_screen":
            return BlankScreen(args["on"])
        case "black_border":
            return BlackBorder(args["on"])
        case "hdr_contrast":
            return VideoRegister("hdr_contrast", args["level"])
        case "white_balance":
            return WhiteBalance(1)
    raise AssertionError(f"unmapped video record {kind}")


def _frames(model: Resolved, sent: Intent) -> list[bytes]:
    if isinstance(sent, EdgeBrightness) and model.sku in {"H6097", "H6099"}:
        # Replay the four-slot camera builder with a fresh zero pair matching its padding.
        return sent.frames(model, retained=bytes(2), count=4)
    if isinstance(sent, VideoIntent) and model.video and model.video.fresh and not sent.settings:
        # A recorded builder call supplies every setting but the H605C's zones. Never invent more than those.
        shown = InlineVideoState(CaptureStyle.SOLID, 0, 50, False, 50, (50, 60, 70, 80))
        return edit_video(model, sent, shown if model.video.inline_zones else None)[0]
    if isinstance(sent, PartPower) and model.commands.writers.part_mask:
        part = next(part for part in model.parts if part.key == sent.key)
        sent = replace(sent, mask=part_mask_bits(model.parts) & ~(int(not sent.on) << part.enable))
    return [frame for step in steps(model, sent) for frame in frames(model, step)]


def _ready_identities() -> list[tuple[str, str]]:
    return [
        (sku, label)
        for sku in sorted(MODELS.keys() & BASELINE.keys())
        for label in BASELINE[sku]["revisions"]
        if _resolved(sku, label) is not None
    ]


def _matches(value: str, pattern: str) -> bool:
    return value == pattern[1:] if pattern.startswith("=") else value.startswith(pattern)


def _known_failures(sku: str, label: str, names: Iterable[str]) -> dict[str, str]:
    """The kind of difference each known failure predicts, by record name."""
    rules = [
        (name_prefix, kind)
        for known_sku, label_prefix, name_prefix, kind, _reason in KNOWN_FAILURES
        if known_sku == sku and _matches(label, label_prefix)
    ]
    expected: dict[str, str] = {}
    for name in names:
        for pattern, kind in rules:
            if _matches(name, pattern):
                assert name not in expected, f"overlapping replay exceptions: {sku} {label} {name}"
                expected[name] = kind
    return expected


def _kind(problem: str) -> str:
    if problem.startswith("refused"):
        return "refused"
    return "differs" if problem.startswith("sent [") else "extra"


def _graded(record: dict[str, Any], name: str, sku: str) -> bool:
    return _ungraded(name, sku) is None and record["outcome"] != "master_fault"


def _mismatches(model: Resolved, sku: str, label: str) -> dict[str, str]:
    """Every record the rebuild gets wrong for this identity, and every request it grants that master never did."""
    found: dict[str, str] = {}
    for name, record in _records(sku, label).items():
        if not _graded(record, name, sku):
            continue
        try:
            sent = _graded_frames(model, name, record)
        except ValueError as exc:
            if record["outcome"] != "refused":
                found[name] = f"refused ({exc}); master sent it"
            continue
        except AssertionError as exc:
            if model.video and model.video.inline_zones and VIDEO_TEMPLATES in name:
                raise
            found[name] = f"compiled settings differ: {exc}"
            continue
        if record["outcome"] == "refused":
            found[name] = "sent; master refused it"
            continue
        expected = [] if "settings" in record else record.get("wire", record["frames"])
        expected = REFERENCE_FRAMES.get((sku, name), expected)
        if sent != expected:
            found[name] = f"sent {sent}; master sent {expected}"
    for name, record in _absent(sku, label).items():
        if _ungraded(name, sku) is not None or name.startswith(VIDEO_TEMPLATES):
            continue
        try:
            target, inner = _geometry_target(model, name, record["args"])
        except ValueError:
            continue
        if inner in VIDEO_SETTINGS:
            if VIDEO_SETTINGS[inner] in target.video_settings:
                found[name] = "granted; master never granted it to this identity"
            continue
        try:
            _frames(target, intent(target, inner, record["args"]))
        except ValueError:
            continue
        found[name] = "sent; master never granted it to this identity"
    return found


@pytest.mark.parametrize(("sku", "label"), _ready_identities())
def test_matches_baseline(sku: str, label: str) -> None:
    """Every graded record for one identity, reported together; a known failure that passes is reported too."""
    model = _resolved(sku, label)
    assert model is not None
    found = _mismatches(model, sku, label)
    checked = {name for name, record in _records(sku, label).items() if _graded(record, name, sku)} | {
        name for name in _absent(sku, label) if _ungraded(name, sku) is None and not name.startswith(VIDEO_TEMPLATES)
    }
    known = _known_failures(sku, label, checked)
    unexpected = {name: problem for name, problem in sorted(found.items()) if name not in known}
    fixed = sorted(name for name in known if name not in found)
    wrong_kind = {name: found[name] for name, kind in known.items() if name in found and _kind(found[name]) != kind}
    assert not unexpected, "\n".join(f"{name}: {problem}" for name, problem in unexpected.items())
    assert not fixed, f"known failures that now pass, remove them from KNOWN_FAILURES: {fixed}"
    assert not wrong_kind, f"known failures that differ in another way than their reason says: {wrong_kind}"


@pytest.mark.parametrize("sku", ["H6102", "H6117", "H6127"])
def test_assigned_paint_changes_only_the_activation_destination(sku: str) -> None:
    name = "effect.single-layer.template:paint"
    for product, label in _ready_identities():
        if product != sku or not (record := _records(sku, label).get(name)):
            continue
        if sku == "H6117" and label in {"pact2.1-fw1.03.17-hw1.00.01", "pact2.1-fw1.03.18-hw1.00.01"}:
            continue  # No Paint editor on these boards.
        model = _resolved(sku, label)
        assert model is not None
        with pytest.raises(EffectError, match="DIY destination from 1 to 240"):
            _graded_frames(model, name, record)
        assigned = {**record, "args": {**record["args"], "slot": 1}}
        original = record.get("wire", record["frames"])
        assert _graded_frames(model, name, assigned) == [*original[:-1], "33050a010000000000000000000000000000003d"]


def _graded_frames(model: Resolved, name: str, record: dict[str, Any]) -> list[str]:
    model, name = _geometry_target(model, name, record["args"])
    if name in VIDEO_SETTINGS:
        return _video_setting_frames(model, name, record)
    if name.startswith(VIDEO_TEMPLATES):
        return _video_template(model, name, record)
    return [frame.hex() for frame in _frames(model, intent(model, name, record["args"]))]


def _video_setting_frames(model: Resolved, name: str, record: dict[str, Any]) -> list[str]:
    """A video setting is sent only where the identity's rules grant it, in the bytes master's builder made."""
    setting = VIDEO_SETTINGS[name]
    if setting not in model.video_settings:
        raise ValueError(f"{model.sku} does not grant {setting}")
    if name == "video.white_balance":
        red, blue = record["args"]["gains"]
        if model.video and isinstance(model.video.white_balance, WhiteBalanceScale):
            if blue is not None:
                raise ValueError("a direct white balance takes a single position, not two gains")
            return [frame.hex() for frame in _frames(model, WhiteBalance(red))]
        if blue is None:
            raise ValueError("gain-based white balance needs two gains")
        return [video_settings.white_balance(red, blue).hex()]
    return [frame.hex() for frame in _frames(model, intent(model, name, record["args"]))]


def test_scalar_white_balance_record_uses_position_and_rejects_a_gain_pair() -> None:
    name = "video.white_balance"
    assert _graded_frames(resolve_for(DIRECT_VIDEO), name, {"args": {"gains": [17, None]}}) == [
        "33a906011100000000000000000000000000008c"
    ]
    with pytest.raises(ValueError, match="not two gains"):
        _graded_frames(resolve_for(DIRECT_VIDEO), name, {"args": {"gains": [17, 17]}})


def test_installed_count_record_requires_a_count_read_not_variable_sections() -> None:
    record = {"geometry": {"ic_count": 29}}
    name = "geometry.ic29.music.hopping"
    lamp = resolve_for(MODELS["H8604"], protocol="1/1")
    installed, inner = _geometry_target(lamp, name, record)
    assert (inner, installed.segments, installed.lights) == ("music.hopping", lamp.segments, 29)
    with pytest.raises(ValueError, match="does not read"):
        _geometry_target(resolve_for(HRGBIC), name, record)


def _video_template(model: Resolved, name: str, record: dict[str, Any]) -> list[str]:
    """Compiled settings, not bytes: the template's mode and settings must be the baseline's."""
    profile = intent(model, name, record["args"])
    if model.video and model.video.inline_zones:
        _check_inline_template(model, profile, record["settings"])
        return []
    if record["outcome"] == "refused":
        return [frame.hex() for frame in _frames(model, profile)]
    assert isinstance(profile, VideoIntent) and model.video is not None
    payload = record["settings"]
    given = {type(setting): setting for setting in profile.settings}
    if model.video.controls:
        assert set(given) == {EdgeBrightness, BlankScreen}
        assert payload["color_calibration"] == [50, 50, 50]
        assert payload["hdmi_input"] == 1
        assert payload["video_sensitivity"] == 50
    elif "white_balance_position" in payload:
        assert WhiteBalance not in given  # untouched gain-table templates do not write white-balance gains
        assert model.video.white_balance is not None
        gains = bytes(payload["white_balance_wire"])
        assert model.video.white_balance.encode(payload["white_balance_position"])[5:7] == gains
    else:
        assert isinstance(model.video.white_balance, WhiteBalanceScale), "template has no scalar white balance"
        assert set(given) == {WhiteBalance, EdgeBrightness, BlankScreen}, "scalar template setting set differs"
        assert given.get(WhiteBalance) == WhiteBalance(*payload["white_balance_wire"]), (
            "scalar white-balance setting differs"
        )
    assert EdgeBrightness in given and BlankScreen in given, (
        "template preserves observed settings instead of replacing them"
    )
    edges, blank = given[EdgeBrightness], given[BlankScreen]
    assert isinstance(edges, EdgeBrightness) and isinstance(blank, BlankScreen)
    assert (profile.mode, blank.enabled) == (payload["mode"], payload["blank_screen"])
    assert (profile.whole_screen, profile.saturation, profile.sound_effects, profile.softness) == (
        payload["full_screen"],
        payload["saturation"],
        payload["sound_effects"],
        payload["sound_effects_softness"],
    )
    assert edges.levels == tuple(payload["relative_brightness"])
    return []


def _check_inline_template(model: Resolved, profile: Intent, payload: dict[str, Any]) -> None:
    """Replay Movie over Game, retaining non-default settings rather than applying historical resets."""
    assert payload["mode"] == "movie"
    assert isinstance(profile, VideoIntent)
    assert profile == VideoIntent("movie")
    before = InlineVideoState(CaptureStyle.VIVID, 1, 37, True, 24, (11, 32, 53, 74))
    activation, shown = edit_video(model, profile, before)
    assert shown == {"video_inline": replace(before, source=0)}
    assert len(activation) == 1
    assert activation[0][:13] == bytes.fromhex("3305000000250118000b20354a")


@pytest.mark.parametrize(
    "profile",
    [
        VideoIntent("game"),
        VideoIntent("movie", settings=(BlankScreen(False),)),
        VideoIntent("movie", zones=(100, 100, 100, 100)),
        VideoIntent("movie", saturation=50),
    ],
)
def test_inline_template_rejects_wrong_source_or_unrequested_resets(profile: VideoIntent) -> None:
    with pytest.raises(AssertionError):
        _check_inline_template(MODELS["H605C"], profile, {"mode": "movie"})


NOT_READY = sorted(
    (sku, label)
    for sku in sorted(MODELS.keys() & BASELINE.keys())
    for label in BASELINE[sku]["revisions"]
    if not _refused(sku, label) and _resolved(sku, label) is None and not _missing_inputs(sku, label)
)


def test_the_rebuild_takes_every_recorded_input() -> None:
    missing = {
        f"{sku} {label}": _missing_inputs(sku, label)
        for sku in sorted(MODELS.keys() & BASELINE.keys())
        for label in BASELINE[sku]["revisions"]
        if _missing_inputs(sku, label)
    }
    assert not missing, f"resolve lacks these inputs; add them, never drop them: {missing}"


def _byte_cases(sku: str, label: str) -> list[str]:
    return [name for name, record in _records(sku, label).items() if _graded(record, name, sku) and "frames" in record]


def test_every_recorded_identity_and_model_contributes_ready_byte_cases() -> None:
    assert sorted(NOT_READY_PINNED) == NOT_READY
    assert all(_missing_required(sku, label) for sku, label in NOT_READY_PINNED)
    ready = _ready_identities()
    assert all(_byte_cases(sku, label) for sku, label in ready)
    unrecorded = {
        sku
        for sku in BASELINE
        if all(_refused(sku, label) or (sku, label) in NOT_READY_PINNED for label in BASELINE[sku]["revisions"])
    }
    assert {sku for sku, label in ready if _byte_cases(sku, label)} == set(MODELS) & set(BASELINE) - unrecorded


@pytest.mark.parametrize(
    ("sku", "label"),
    [
        (sku, label)
        for sku in sorted(MODELS.keys() & BASELINE.keys())
        for label in BASELINE[sku]["revisions"]
        if _refused(sku, label)
    ],
)
def test_an_inadmissible_baseline_identity_cannot_resolve(sku: str, label: str) -> None:
    with pytest.raises(IdentityUnresolvedError, match="protocol ID"):
        _resolve_record(MODELS[sku], **_inputs(sku, label))


def test_every_record_is_graded_or_listed_as_ungraded() -> None:
    names = {name for sku in MODELS.keys() & BASELINE.keys() for name in BASELINE[sku]["declared"]}
    unmapped = []
    for name in sorted(names):
        if _ungraded(name) is None:
            sku = next(sku for sku in MODELS if sku in BASELINE and name in BASELINE[sku]["declared"])
            record = BASELINE[sku]["declared"][name]
            for candidate in MODELS[sku].variants:
                try:
                    target, inner = _geometry_target(candidate, name, record["args"])
                    if inner not in VIDEO_SETTINGS and not inner.startswith(VIDEO_TEMPLATES):
                        intent(target, inner, record["args"])
                    break
                except ValueError:
                    continue
                except EffectError:
                    if not any(
                        _known_failures(sku, label, (name,)).get(name) == "refused"
                        for label in BASELINE[sku]["revisions"]
                    ):
                        raise
                    break
                except AssertionError:
                    unmapped.append(name)
                    break
    assert not unmapped, f"records neither graded nor listed in UNGRADED: {unmapped}"


def test_every_ungraded_prefix_is_used_by_a_migrated_model() -> None:
    names = {name for sku in MODELS.keys() & BASELINE.keys() for name in _union(sku)}
    unused = [prefix for prefix in UNGRADED if not any(name.startswith(prefix) for name in names)]
    assert not unused, f"UNGRADED prefixes matching no migrated model: {unused}"


def test_historical_inventory() -> None:
    assert CAPTURE["master_commit"] == MASTER_COMMIT
    assert BASELINE.keys() == HISTORICAL_SKUS
    for sku, model in BASELINE.items():
        identities = identities_for(sku, None)
        assert model["identity_independent"] is (len(identities) == 1), sku
        assert {label: entry["context"] for label, entry in model["revisions"].items()} == {
            label: identity_context(identity) for label, identity in identities.items()
        }, sku


@dataclass(frozen=True)
class NewModelEvidence:
    release_history: str
    branch_history: str
    reference: str
    firmware: str | None
    hardware: str | None
    protocol_id: ProtocolId | None
    accepted: Intent
    expected_frames: tuple[bytes, ...]
    refused: Intent
    refusal_reason: str


NEW_MODELS: dict[str, NewModelEvidence] = {
    "H6008": NewModelEvidence(
        release_history="No H6008 registration in v7.41.0 or v10.0.0-rc.2.",
        branch_history="No H6008 registration in the history of master at df9f0acc or this branch.",
        reference="Forest uploads over A3 subtype 01 and starts with mode 04 and code 100. The bulb has no segments.",
        firmware="1.00.59",
        hardware="1.02.01",
        protocol_id=ProtocolId(1, 1),
        accepted=Scene("forest"),
        expected_frames=tuple(
            bytes.fromhex(packet)
            for packet in (
                "a3000103018306ffe3320500ffe4ba0800ffd58d",
                "a301290600ffe7e70a00fff3ff0500ffedff086b",
                "a3ff000300ff00aeff00ffff00000000000000f1",
                "3305046400000000000000000000000000000056",
            )
        ),
        refused=SegmentColour((((1,), (17, 34, 51)),)),
        refusal_reason="H6008 does not support segment_rgb",
    ),
    "H705F": NewModelEvidence(
        release_history="No H705F registration in v7.41.0 or an earlier release candidate.",
        branch_history="No H705F registration on master at 3543eb96 or in the local branch history.",
        reference="The reference groups four physical lights per colour section, with up to 27 sections.",
        firmware="1.02.04",
        hardware="3.06.01",
        protocol_id=ProtocolId(1, 1),
        accepted=SegmentColour((((27,), (17, 34, 51)),)),
        expected_frames=(bytes.fromhex("33 05 15 01 11 22 33 00 00 00 00 00 00 00 00 04 00 00 00 26"),),
        refused=SegmentColour((((28,), (17, 34, 51)),)),
        refusal_reason="segment 28 out of range 1..27",
    ),
    "H6006": NewModelEvidence(
        release_history="No H6006 registration in v7.41.0 or an earlier release candidate.",
        branch_history="No H6006 registration on master at 73a02ccf.",
        reference="The bulb uploads Forest over A3 subtype 01, then selects scene 0x0064. It has no segment selector.",
        firmware="1.00.59",
        hardware="1.02.00",
        protocol_id=(1, 1),
        accepted=Scene("forest"),
        expected_frames=tuple(
            bytes.fromhex(packet)
            for packet in (
                "a3000103018306ffe3320500ffe4ba0800ffd58d",
                "a301290600ffe7e70a00fff3ff0500ffedff086b",
                "a3ff000300ff00aeff00ffff00000000000000f1",
                "3305046400000000000000000000000000000056",
            )
        ),
        refused=SegmentColour((((1,), (17, 34, 51)),)),
        refusal_reason="H6006 does not support segment_rgb",
    ),
    "H6195": NewModelEvidence(
        release_history="No H6195 registration in v7.41.0 or an earlier release candidate.",
        branch_history="No H6195 registration on master at a94657c7 or in the local branch history.",
        reference="Mode 0D has zero Kelvin and companion for RGB. Both strips share one colour without a mask.",
        firmware="1.07.01",
        hardware="1.00.01",
        protocol_id=ProtocolId(1, 1),
        accepted=Colour((17, 34, 51)),
        expected_frames=(bytes.fromhex("33 05 0d 11 22 33 00 00 00 00 00 00 00 00 00 00 00 00 00 3b"),),
        refused=SegmentColour((((1,), (17, 34, 51)),)),
        refusal_reason="H6195 does not support segment_rgb",
    ),
    "H613B": NewModelEvidence(
        release_history="No H613B registration in an earlier release candidate.",
        branch_history="No H613B registration on master at a94657c7.",
        reference="Protocol 10/2 selects whole-strip RGB with zero Kelvin and companion, not a section mask.",
        firmware="2.04.00",
        hardware="2.01.01",
        protocol_id=ProtocolId(10, 2),
        accepted=Colour((17, 34, 51)),
        expected_frames=(bytes.fromhex("33 05 0d 11 22 33 00 00 00 00 00 00 00 00 00 00 00 00 00 3b"),),
        refused=SegmentColour((((1,), (17, 34, 51)),)),
        refusal_reason="H613B does not support segment_rgb",
    ),
    **{
        sku: NewModelEvidence(
            release_history=f"No {sku} registration in v10.0.0-rc.2.",
            branch_history=f"No {sku} registration on master at df9f0acc.",
            reference="The advertised controller writes whole-strip RGB with zero Kelvin and no section mask.",
            firmware="3.00.03",
            hardware="3.01.10",
            protocol_id=ProtocolId(10, 2),
            accepted=Colour((17, 34, 51)),
            expected_frames=(bytes.fromhex("33 05 0d 11 22 33 00 00 00 00 00 00 00 00 00 00 00 00 00 3b"),),
            refused=SegmentColour((((1,), (17, 34, 51)),)),
            refusal_reason=f"{sku} does not support segment_rgb",
        )
        for sku in ("H613C", "H613D", "H613E")
    },
    "H6042": NewModelEvidence(
        release_history="No H6042 registration in v7.41.0 or an earlier release candidate.",
        branch_history="No H6042 registration on master at a94657c7.",
        reference="Both protocols expose five colour sections, not the 14 physical lights.  The fifth uses bit four.",
        firmware="1.00.06",
        hardware="3.05.01",
        protocol_id=ProtocolId(1, 1),
        accepted=SegmentColour((((5,), (17, 34, 51)),)),
        expected_frames=(bytes.fromhex("33 05 15 01 11 22 33 00 00 00 00 00 10 00 00 00 00 00 00 32"),),
        refused=SegmentColour((((6,), (17, 34, 51)),)),
        refusal_reason="segment 6 out of range 1..5",
    ),
    "H600B": NewModelEvidence(
        release_history="No H600B registration in v7.41.0 or an earlier release candidate.",
        branch_history="No H600B registration on master through 70db191c.",
        reference="Both bulb protocols write whole-light RGB under selector 0x0d without a section mask.",
        firmware="1.00.11",
        hardware="4.01.01",
        protocol_id=ProtocolId(2, 1),
        accepted=Colour((17, 34, 51)),
        expected_frames=(bytes.fromhex("33 05 0d 11 22 33 00 00 00 00 00 00 00 00 00 00 00 00 00 3b"),),
        refused=SegmentColour((((1,), (17, 34, 51)),)),
        refusal_reason="H600B does not support segment_rgb",
    ),
    "H6144": NewModelEvidence(
        release_history="No H6144 registration in an earlier release candidate.",
        branch_history="No H6144 registration on master at a94657c7.",
        reference="Fifteen colour sections use a two-byte mask; Telink selects colour dialect 15 at firmware 1.08.06.",
        firmware="1.08.06",
        hardware="1.00.01",
        protocol_id=ProtocolId(1, 1),
        accepted=SegmentColour((((1,), (17, 34, 51)),)),
        expected_frames=(bytes.fromhex("33 05 15 01 11 22 33 00 00 00 00 00 01 00 00 00 00 00 00 23"),),
        refused=SegmentColour((((16,), (17, 34, 51)),)),
        refusal_reason="segment 16 out of range 1..15",
    ),
    "H60A4": NewModelEvidence(
        release_history="No H60A4 registration in an earlier release candidate.",
        branch_history="No H60A4 registration on master at b1a38af52.",
        reference="Eleven colour sections use a two-byte mask, lowest section first.",
        firmware="1.00.00",
        hardware="1.00.00",
        protocol_id=ProtocolId(1, 2),
        accepted=SegmentColour((((11,), (17, 34, 51)),)),
        expected_frames=(bytes.fromhex("33 05 15 01 11 22 33 00 00 00 00 00 00 04 00 00 00 00 00 26"),),
        refused=SegmentColour((((12,), (17, 34, 51)),)),
        refusal_reason="segment 12 out of range 1..11",
    ),
    "H7046": NewModelEvidence(
        release_history="No H7046 registration in an earlier release candidate.",
        branch_history="No H7046 registration on master at b4e257ad.",
        reference="Each bulb occupies one selection bit, not 55.  The 1100-light string ends at bulb 20.",
        firmware="1.01.26",
        hardware="3.07.01",
        protocol_id=ProtocolId(1, 3),
        accepted=SegmentColour((((20,), (17, 34, 51)),)),
        expected_frames=(bytes.fromhex("33 05 15 01 11 22 33 00 00 00 00 00 00 00 08 00 00 00 00 2a"),),
        refused=SegmentColour((((21,), (17, 34, 51)),)),
        refusal_reason="segment 21 out of range 1..20",
    ),
    "H70B1": NewModelEvidence(
        release_history="No H70B1 registration in an earlier release candidate.",
        branch_history="No H70B1 registration on master at 7def26b4.",
        reference="Both protocols select whole-curtain RGB with zero Kelvin and companion, not a strand mask.",
        firmware="1.00.28",
        hardware="3.04.01",
        protocol_id=ProtocolId(1, 1),
        accepted=Colour((17, 34, 51)),
        expected_frames=(bytes.fromhex("33 05 0d 11 22 33 00 00 00 00 00 00 00 00 00 00 00 00 00 3b"),),
        refused=SegmentColour((((1,), (17, 34, 51)),)),
        refusal_reason="H70B1 does not support segment_rgb",
    ),
}


def test_every_model_has_reviewed_evidence() -> None:
    assert NEW_MODELS.keys() == REGISTERED - HISTORICAL_SKUS
    for sku, case in NEW_MODELS.items():
        assert case.release_history.strip() and case.branch_history.strip() and case.reference.strip(), sku
        model = _resolve_record(MODELS[sku], case.firmware, case.hardware, case.protocol_id)
        assert case.expected_frames and tuple(_frames(model, case.accepted)) == case.expected_frames, sku
        assert case.refusal_reason.strip(), sku
        with pytest.raises(ValueError, match=rf"\A{re.escape(case.refusal_reason)}\Z"):
            _frames(model, case.refused)
