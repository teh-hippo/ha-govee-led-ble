"""Temporary 8.0 rebuild baseline of pre-rebuild wire bytes and status decoding.

    uv run python -m tools.rebuild_baseline.capture           # rewrite baseline.json
    uv run python -m tools.rebuild_baseline.capture --check   # exit 1 if the current code differs
    uv run python -m tools.rebuild_baseline.capture --compare OLD.json   # what differs from an earlier capture
    uv run python -m tools.rebuild_baseline.capture --audit   # identities no recorded command tells apart

Runs only inside an unpacked export of the pinned master commit. Delete this directory once the rebuild has been
compared against it.
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MASTER_COMMIT = "7c8d2f9e61b78f2099a266f15af78c691ba3074b"
# What `git archive` of the pinned commit holds that the capture reads: the integration and the Kaitai sources, with
# what a build adds (generated code, the bundled frontend, bytecode) left out.
MASTER_TREE_DIGEST = "06b828def4261dcb3fc9f6deaaac49fcf4a457c7072fc2b8247fd9c08e298c33"
TREE_ROOTS = ("custom_components/ha_govee_led_ble", "tools/ble/kaitai", "tests")
GENERATED_ROOT = "custom_components/ha_govee_led_ble/generated_protocol"
GENERATED_DIGEST = "2211a65d306d0c547a9a31892cfef6927f7c9b24db9ce7269ecc09e005ea9ffc"
TREE_BUILD_OUTPUT = frozenset({"__pycache__", "generated_protocol", "frontend", ".pytest_cache"})


def tree_digest(root: Path) -> str:
    digest = hashlib.sha256()
    for base in TREE_ROOTS:
        for path in sorted((root / base).rglob("*")):
            relative = path.relative_to(root)
            if path.is_file() and not TREE_BUILD_OUTPUT & set(relative.parts) and path.suffix != ".pyc":
                digest.update(relative.as_posix().encode() + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def generated_digest(root: Path) -> str:
    """What `make protocol` produced, which the capture then imports."""
    digest = hashlib.sha256()
    for path in sorted((root / GENERATED_ROOT).rglob("*.py")):
        digest.update(path.relative_to(root).as_posix().encode() + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def require_pinned_tree(root: Path) -> None:
    if tree_digest(root) != MASTER_TREE_DIGEST:
        raise SystemExit(
            f"{root} is not an export of master {MASTER_COMMIT[:8]} (tree digest {tree_digest(root)}): unpack "
            f"`git archive {MASTER_COMMIT[:8]}` into an empty directory, run `make protocol` there, copy "
            "tools/rebuild_baseline in and run the capture from it"
        )
    if generated_digest(root) != GENERATED_DIGEST:
        raise SystemExit(
            f"the generated protocol code in {root} (digest {generated_digest(root)}) is not what `make protocol` "
            "makes from the pinned sources: run it again"
        )


require_pinned_tree(ROOT)
sys.path.insert(0, str(ROOT))

# ruff: noqa: E402, BLE001
import dataclasses
import enum
import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import reduce
from operator import xor
from types import SimpleNamespace
from typing import Any
from uuid import UUID

from kaitaistruct import ValidationFailedError

from custom_components.ha_govee_led_ble import dreamview as dv
from custom_components.ha_govee_led_ble import light_commands as lc
from custom_components.ha_govee_led_ble import low_blue_light as lbl
from custom_components.ha_govee_led_ble import protocol_commands as pc
from custom_components.ha_govee_led_ble import protocol_settings as ps
from custom_components.ha_govee_led_ble.const import (
    MODEL_PROFILES,
    ModelProfile,
    ReadDomain,
    device_profile,
    get_profile,
    profile_with_physical_ic_count,
)
from custom_components.ha_govee_led_ble.coordinator_expectations import parse_write_state
from custom_components.ha_govee_led_ble.coordinator_modes import _ActiveModeMixin
from custom_components.ha_govee_led_ble.coordinator_status import (
    StatusDomain,
    decode_status_frame_result,
    parse_color_mode,
    status_is_authorized,
)
from custom_components.ha_govee_led_ble.effect_catalogue import MODEL_EFFECT_CATALOGUES
from custom_components.ha_govee_led_ble.effect_compiler import compile_application
from custom_components.ha_govee_led_ble.effect_domain import LibraryItem, VideoProfile
from custom_components.ha_govee_led_ble.music_commands import prepare_music_profile_writes
from custom_components.ha_govee_led_ble.music_protocol import music_code_for, music_mode_supports_style
from custom_components.ha_govee_led_ble.music_semantics import music_variant, retained_music_selector_parameters
from custom_components.ha_govee_led_ble.native_scenes import build_native_scene_packets
from custom_components.ha_govee_led_ble.protocol_admission import require_profile_packet
from custom_components.ha_govee_led_ble.scenes import MODEL_SCENES
from custom_components.ha_govee_led_ble.video_applicability import (
    VideoSaturationRoute,
    requested_video_controls,
    require_video_controls,
    video_saturation_route,
)
from tools.rebuild_baseline.identities import UNIDENTIFIED, Identity, identities_for

OUTPUT = Path(__file__).with_name("baseline.json")
FORMAT = 4
# The record fields earlier formats held; their hashes and byte comparisons cover only these.
BYTE_FIELDS = ("frames", "wire", "admission", "error")
HASH_LENGTH = 16
# Status decoding is recorded for these SKUs and their identities.
DECODED = ("H617A", "H618A", "H6199")
ITEM_ID = UUID("00000000-0000-4000-8000-000000000001")
STATUS_FRAME_SIZE = 19
RGB_SAMPLES = {"red": (255, 0, 0), "white": (255, 255, 255), "123456": (18, 52, 86), "black": (0, 0, 0)}
BRIGHTNESS_SAMPLES = (0, 1, 50, 100)
SEGMENT_BRIGHTNESS_SAMPLES = (1, 100)
KELVIN_MARGIN = 500
KELVIN_OFF_GRID = 49
BLUE, GREEN = (0, 0, 255), (0, 255, 0)
OUT_OF_RANGE_RGB = (1, 2, 3)
EDGE_LEVELS = (50, 60, 70, 80, 90, 100)
PARAMETER_PERCENTS = {"left_percent": 50, "top_percent": 60, "right_percent": 70, "bottom_percent": 80}
VIDEO_SATURATION, VIDEO_SOFTNESS_CAP, SAMPLE_PERCENT = 100, 100, 50
SCALAR_WHITE_BALANCE, RAW_WHITE_BALANCE_GAIN = 17, 128
BLANK_SCREEN_SECONDS = 30
HDR_CONTRAST_LEVEL, HDMI_INPUT = 2, 1
VIDEO_SIX_ZONES = 6
CALIBRATION_CHANNELS = (SAMPLE_PERCENT, SAMPLE_PERCENT, SAMPLE_PERCENT)
LOW_BLUE_LIGHT = (True, 37, 86, 20)
SAMPLE_AREA = 1
SAMPLE_MUSIC = {"music_type": 1, "selector": 1, "second_parameter": 0, "sensitivity": SAMPLE_PERCENT}
DREAMVIEW_VALUES: dict[str, dict[str, Any]] = {
    "switch_group": {"enabled": True},
    "member_brightness": {"level": SAMPLE_PERCENT, "index": 0},
    "same_brightness": {"enabled": True},
    "member_connect": {"index": 0, "connected": True},
    "saturation": {"saturation": SAMPLE_PERCENT},
    "video_settings": {"apply_area": SAMPLE_AREA, "content_mode": SAMPLE_AREA},
    "sound": {"enabled": True, "softness": SAMPLE_PERCENT},
    "delete_group": {},
    "music": SAMPLE_MUSIC,
}
# Installed IC counts where a profile's segment count, scene fit or music parameters change: master's own layout cases
# (tests/test_coordinator_status.py) and each side of the music boundary. Other models read a few counts.
INSTALLED_IC_COUNTS: dict[str, tuple[int, ...]] = {
    "H1A42": (1, 3, 4, 5, 12),
    "H1AB2": (1, 9, 21, 50),
    "H61F5": (21, 50, 80, 81, 100, 101),
    "H705A": (12, 35, 36, 72, 108),
    "H605C": (29, 30, 60),
    "H6099": (29, 30, 60),
}
DEFAULT_IC_COUNTS = (1, 30, 60)
# What the installed geometry changes; the rest of a profile's intents do not depend on it.
GEOMETRY_INTENTS = ("segment.", "scene.", "effect.", "music.", "rgb.", "color_temp.", "query.segments.")
STATUS_QUERIES = {
    "power": ps.build_power_query,
    "brightness": ps.build_brightness_query,
    "colour_mode": ps.build_colour_mode_query,
    "firmware": ps.build_firmware_query,
    "hardware": ps.build_hardware_query,
}


# A refusal is master rejecting a request. Any other exception is a fault in master's own code.
REFUSALS = (ValueError, ValidationFailedError)
# Faults in master's code the capture records instead of stopping: (SKU, intent name prefix) to the reason.
KNOWN_MASTER_FAULTS: dict[tuple[str, str], str] = {
    ("H1771", "query.firmware"): "the query builder looks up a status domain this grammar does not define",
    ("H1771", "query.hardware"): "the query builder looks up a status domain this grammar does not define",
    ("H6199", "effect.video."): "the video compiler indexes a white-balance table that the profile lacks",
}
UNEXPECTED_FAULTS: list[str] = []
ROUTE_CONTROLS = ("saturation_register", "saturation_route")


class Settings(dict[str, Any]):
    """A compiled profile: semantic settings, which production turns into frames only when it applies them."""


def _err(exc: BaseException) -> str:
    return f"{type(exc).__name__}: {exc}"


@dataclass(frozen=True)
class Probe:
    """One request: the arguments it was made with, how master builds it, and the video controls it asks for."""

    args: dict[str, Any]
    build: Callable[[], Any]
    controls: tuple[str, ...] = ()
    admitted: bool = True  # whether production checks the frame against the profile before sending


def _wire(packet: bytes, sku: str, p: ModelProfile) -> bytes:
    """Transform selection of GoveeBLECoordinator._async_write_packet; encryption is excluded."""
    if packet[:1] == b"\xaa":
        transform = p.status_query_transform or p.outbound_transform
    elif parse_write_state(packet, sku, profile=p).static is not None:
        transform = p.static_outbound_transform or p.outbound_transform
    else:
        transform = p.outbound_transform
    return transform(packet) if transform else packet


def _video_identity(identity: Identity) -> SimpleNamespace:
    """The identity master's video controls read: versions from the lamp and its Wi-Fi chip, and the protocol ID."""
    wifi_firmware, wifi_hardware = identity.wifi or (None, None)
    return SimpleNamespace(
        fw_version=identity.firmware,
        hw_version=identity.hardware,
        subordinate_20_version=wifi_hardware,
        subordinate_21_version=wifi_firmware,
        pact_type=identity.pact_type,
        pact_code=identity.pact_code,
        identity_fields_confirmed=lambda fields: True,
    )


def _video_refusal(p: ModelProfile, identity: Identity, controls: tuple[str, ...]) -> str | None:
    seen = _video_identity(identity)
    ordinary = tuple(control for control in controls if control not in ROUTE_CONTROLS)
    try:
        for control in sorted(ordinary):  # one at a time: the first refusal named must not depend on set order
            require_video_controls(p, seen, (control,), require_confirmation=False)
        route = video_saturation_route(p, seen)
        if "saturation_register" in controls and route is not VideoSaturationRoute.REGISTER:
            return "video: the saturation register is not this identity's route"
        if "saturation_route" in controls and route is VideoSaturationRoute.UNKNOWN:
            return "video: the saturation route is not known for this identity"
    except ValueError as exc:
        return f"video: {exc}"
    return None


def _fault(record: dict[str, Any], exc: Exception, sku: str, name: str) -> dict[str, Any]:
    fault = _err(exc)
    reason = next(
        (why for (known, prefix), why in KNOWN_MASTER_FAULTS.items() if known == sku and name.startswith(prefix)), None
    )
    if reason is None:
        UNEXPECTED_FAULTS.append(f"{sku} {name}: {fault}")
    return {**record, "fault": fault, "outcome": "master_fault", "reason": reason}


def _record(probe: Probe, sku: str, p: ModelProfile, identity: Identity, name: str) -> dict[str, Any]:
    """The request, the builder's bytes, and whether master finally sent it or refused it."""
    record: dict[str, Any] = {"args": probe.args}
    refusals: list[str] = []
    try:
        result = probe.build()
    except REFUSALS as exc:
        record["error"] = _err(exc)
        record["outcome"] = "refused"
        record["refusal"] = f"builder: {record['error']}"
        return record
    except Exception as exc:
        return _fault(record, exc, sku, name)
    if isinstance(result, Settings):
        record["settings"] = _plain(result)
    else:
        wire: list[str] = []
        admission: list[str] = []
        try:
            packets = [result] if isinstance(result, bytes) else [e[0] if isinstance(e, tuple) else e for e in result]
            record["frames"] = [bytes(x).hex() for x in packets]
            for packet in packets:
                try:
                    wire.append(_wire(packet, sku, p).hex())
                except REFUSALS as exc:
                    wire.append(_err(exc))
                    refusals.append(f"wire: {wire[-1]}")
                try:
                    if probe.admitted:
                        require_profile_packet(packet, p)
                    admission.append("ok")
                except REFUSALS as exc:
                    admission.append(_err(exc))
                    refusals.append(f"admission: {admission[-1]}")
        except Exception as exc:
            return _fault(record, exc, sku, name)
        if wire != record["frames"]:
            record["wire"] = wire
        if set(admission) != {"ok"} and admission:
            record["admission"] = admission
    if probe.controls and (refusal := _video_refusal(p, identity, probe.controls)):
        refusals.append(refusal)
    record["outcome"] = "refused" if refusals else "sent"
    if refusals:
        record["refusal"] = refusals[0]
    return record


def _selections(p: ModelProfile) -> dict[str, tuple[int, ...]]:
    count = p.segment_count
    return {"first": (1,), "half": tuple(range(1, count // 2 + 1)) or (1,), "all": tuple(range(1, count + 1))}


def _segment_probes(sku: str, p: ModelProfile, mid: int | None) -> dict[str, Probe]:
    i: dict[str, Probe] = {}
    selections = _selections(p)
    paint = (255, 0, 0)
    for label, segments in selections.items():
        groups = [[list(segments), list(paint)]]
        i[f"segment.color.{label}"] = Probe(
            {"groups": groups}, lambda s=segments: lc.build_segment_paint([(s, paint)], sku, profile=p)
        )
        if p.supports_segment_brightness:
            for percent in SEGMENT_BRIGHTNESS_SAMPLES:
                i[f"segment.brightness.{label}.{percent}"] = Probe(
                    {"segments": list(segments), "percent": percent},
                    lambda s=segments, v=percent: lc.build_segment_brightness_packets(s, v, sku, profile=p),
                )
        if p.supports_segment_color_temperature and mid:
            i[f"segment.color_temp.{label}"] = Probe(
                {"segments": list(segments), "kelvin": mid},
                lambda s=segments: lc.build_segment_kelvin_packets(s, mid, sku, profile=p),
            )
    last, half = p.segment_count, selections["half"]
    i["segment.color.two_groups"] = Probe(
        {"groups": [[list(half), list(BLUE)], [[last], list(GREEN)]]},
        lambda: lc.build_segment_paint([(half, BLUE), ((last,), GREEN)], sku, profile=p),
    )
    i["segment.color.out_of_range"] = Probe(
        {"groups": [[[last + 1], list(OUT_OF_RANGE_RGB)]]},
        lambda: lc.build_segment_paint([((last + 1,), OUT_OF_RANGE_RGB)], sku, profile=p),
    )
    return i


def _intents(sku: str, p: ModelProfile, identity: Identity) -> dict[str, Probe]:
    """Intents the profile exposes, built through the same entry points production uses."""
    i: dict[str, Probe] = {}
    for on in (True, False):
        i[f"power.{'on' if on else 'off'}"] = Probe({"on": on}, lambda on=on: pc.build_power(on, sku, profile=p))
    for read, build in STATUS_QUERIES.items():
        i[f"query.{read}"] = Probe({"read": read}, lambda build=build: build(sku, profile=p))
    i["query.pact"] = Probe({"read": "pact"}, lambda: ps.build_pact_query(p))
    for percent in BRIGHTNESS_SAMPLES:
        i[f"brightness.{percent}"] = Probe(
            {"percent": percent}, lambda percent=percent: pc.build_brightness(percent, sku, profile=p)
        )
    if p.supports_rgb:
        for name, rgb in RGB_SAMPLES.items():
            i[f"rgb.{name}"] = Probe({"rgb": list(rgb)}, lambda rgb=rgb: lc.build_color_rgb(*rgb, sku, profile=p))
    mid = None
    if p.supports_color_temperature and p.color_temp_range:
        low, high = p.color_temp_range
        mid = (low + high) // 200 * 100
        kelvins = {
            "min": low,
            "mid": mid,
            "max": high,
            "below_min": low - KELVIN_MARGIN,
            "off_grid": mid + KELVIN_OFF_GRID,
        }
        for label, kelvin in kelvins.items():
            i[f"color_temp.{label}"] = Probe(
                {"kelvin": kelvin}, lambda kelvin=kelvin: lc.build_color_temp(kelvin, sku, profile=p)
            )
    if p.supports_segments:
        i.update(_segment_probes(sku, p, mid))
    if p.bulk_status_grammar:
        i["query.bulk_status"] = Probe({"read": "bulk_status"}, lambda: ps.build_bulk_status_query(p))
    if p.can_read(ReadDomain.SEGMENTS):
        for group in range(1, max(1, p.segment_group_count) + 1):
            i[f"query.segments.{group}"] = Probe(
                {"read": "segments", "group": group},
                lambda group=group: ps.build_segment_query(group, sku, profile=p),
            )
    sibling = True if p.setting_grammar_has("paired_bar_settings") else None  # coordinator passes True
    for control in sorted(p.boolean_controls):
        for on in (True, False):
            i[f"boolean.{control}.{'on' if on else 'off'}"] = Probe(
                {"control": control, "on": on, "sibling_enabled": sibling},
                lambda control=control, on=on: ps.build_boolean_control(
                    control, on, sku, profile=p, sibling_enabled=sibling
                ),
            )
        i[f"boolean.{control}.query"] = Probe(
            {"control": control}, lambda control=control: ps.build_boolean_control_query(control, sku, profile=p)
        )
    if p.supports_power_on_behaviour:
        i["power_on_behaviour.query"] = Probe({}, lambda: ps.build_power_on_behaviour_query(p))
    i.update(_installation_probes(sku, p))
    i.update(_scene_probes(sku, p))
    i.update(_effect_probes(sku, p))
    i.update(_music_probes(sku, p))
    i.update(_video_probes(sku, p, identity))
    i.update(_setting_probes(p))
    return i


def _installation_probes(sku: str, p: ModelProfile) -> dict[str, Probe]:
    i: dict[str, Probe] = {}
    if p.supports_ic_refresh:
        i["installation.refresh_ic"] = Probe({}, lambda: ps.build_ic_refresh(p), admitted=False)
    for count in p.configured_string_counts:
        i[f"installation.configured_strings.{count}"] = Probe(
            {"count": count}, lambda count=count: ps.build_configured_strings(count, p), admitted=False
        )
    return i


def _scene_probes(sku: str, p: ModelProfile) -> dict[str, Probe]:
    if not (p.supports_scenes and MODEL_SCENES.get(sku)):
        return {}
    scenes = MODEL_SCENES[sku]
    keys = list(scenes)
    picked = {keys[0]: None, keys[len(keys) // 2]: None}
    shapes: set[tuple[Any, ...]] = set()
    for key, s in scenes.items():  # first scene of each distinct catalogue shape
        shape = (s.scene_type, s.selector_only, s.local_only, bool(s.param), bool(s.music_code), s.command_version)
        if shape not in shapes:
            shapes.add(shape)
            picked[key] = None
    return {
        f"scene.{key}": Probe({"key": key}, lambda s=scenes[key]: build_native_scene_packets(sku, s, profile=p))
        for key in picked
    }


def _effect_probes(sku: str, p: ModelProfile) -> dict[str, Probe]:
    catalogue = MODEL_EFFECT_CATALOGUES.get(sku)
    if catalogue is None:
        return {}
    i: dict[str, Probe] = {}
    seen: set[tuple[str, str]] = set()
    for t in catalogue.templates_for_profile(p):
        if (t.category, type(t.content).__name__) not in seen:
            seen.add((t.category, type(t.content).__name__))
            args = {"template": t.id, "category": t.category, "slot": catalogue.diy_destination_min}
            controls = tuple(sorted(requested_video_controls(t.content))) if isinstance(t.content, VideoProfile) else ()
            i[f"effect.{t.category}.{t.id}"] = Probe(
                args, lambda t=t: _compile(t, sku, p, catalogue.diy_destination_min), controls
            )
    return i


def _music_probes(sku: str, p: ModelProfile) -> dict[str, Probe]:
    if not p.music_modes:
        return {}
    state = SimpleNamespace(profile=p)
    _ActiveModeMixin._init_mode_state(state)  # type: ignore[arg-type]  # coordinator defaults
    i = {
        f"music.{slug}": Probe(
            {"mode": slug, "sensitivity": state.music_sensitivity},
            lambda slug=slug: _music(sku, p, slug, state, state.music_sensitivity),
        )
        for slug in p.music_modes
    }
    first = p.music_modes[0]
    i[f"music.{first}.sensitivity_50"] = Probe(
        {"mode": first, "sensitivity": SAMPLE_PERCENT}, lambda: _music(sku, p, first, state, SAMPLE_PERCENT)
    )
    return i


def _video_probes(sku: str, p: ModelProfile, identity: Identity) -> dict[str, Probe]:
    i: dict[str, Probe] = {}
    if p.supports_video_mode and p.video_modes:
        softness = min(VIDEO_SOFTNESS_CAP, p.video_softness_max)
        params = dict(p.default_video_parameters)
        if not params and p.video_grammar_has("video_embedded_parameters"):
            params = PARAMETER_PERCENTS
        mode_controls = tuple(
            control
            for control, supported in (
                ("capture_region", p.supports_video_capture_region),
                ("saturation", p.supports_video_saturation),
            )
            if supported
        )
        registered = any(c.control == "saturation_register" for c in p.video_firmware_conditions)
        if registered:
            mode_controls = (*mode_controls, "saturation_route")
        route = video_saturation_route(p, _video_identity(identity)) if registered else VideoSaturationRoute.MODE

        def mode_frames(mode: str, whole: bool, saturation: int, sound: bool) -> list[bytes]:
            """On the register route the mode keeps its entry byte and the requested value is a separate write."""
            on_register = route is VideoSaturationRoute.REGISTER
            inline = p.video_mode_saturation_entry_byte if on_register else saturation
            frames = [pc.build_video_mode(mode, whole, inline, sound, softness, sku, values=params, profile=p)]
            if on_register:
                frames.append(ps.build_video_saturation(saturation, sku, profile=p))
            return frames

        for mode in p.video_modes:
            args = {
                "mode": mode,
                "whole_screen": True,
                "saturation": VIDEO_SATURATION,
                "sound_effects": False,
                "softness": softness,
            }
            i[f"video.mode.{mode}"] = Probe(
                args,
                lambda mode=mode: mode_frames(mode, True, VIDEO_SATURATION, False),
                mode_controls,
            )
        first = p.video_modes[0]
        sound_controls = (*mode_controls, "sound_effects")
        i["video.mode.part_sound_sat50"] = Probe(
            {
                "mode": first,
                "whole_screen": False,
                "saturation": SAMPLE_PERCENT,
                "sound_effects": True,
                "softness": softness,
            },
            lambda: mode_frames(first, False, SAMPLE_PERCENT, True),
            sound_controls,
        )
    scalar = p.video_white_balance_representation == "scalar"
    hdmi = p.blank_screen_representation == "hdmi"
    gains = (SCALAR_WHITE_BALANCE, None) if scalar else (RAW_WHITE_BALANCE_GAIN, RAW_WHITE_BALANCE_GAIN)
    zones = EDGE_LEVELS if len(p.video_brightness_zones) == VIDEO_SIX_ZONES else EDGE_LEVELS[:4]
    blank_args = {"duration_seconds": BLANK_SCREEN_SECONDS} if hdmi else {}
    for flag, name, args, controls, build in (
        (
            p.supports_white_balance,
            "white_balance",
            {"gains": list(gains)},
            ("white_balance",),
            lambda: pc.build_white_balance(*gains, sku),
        ),
        (
            p.supports_blank_screen,
            "blank_screen.on",
            {"on": True, **blank_args},
            ("blank_screen",),
            lambda: pc.build_blank_screen(True, sku, **blank_args),
        ),
        (
            p.supports_black_border,
            "black_border.on",
            {"on": True},
            ("black_border",),
            lambda: pc.build_black_border(True, sku),
        ),
        (
            p.supports_hdr_contrast,
            "hdr_contrast",
            {"level": HDR_CONTRAST_LEVEL},
            ("hdr_contrast",),
            lambda: pc.build_hdr_contrast(True, HDR_CONTRAST_LEVEL, sku),
        ),
        (
            p.supports_relative_brightness,
            "relative_brightness",
            {"levels": list(zones)},
            ("relative_brightness",),
            lambda: pc.build_relative_brightness(*zones[:4], sku, *zones[4:]),
        ),
        (
            p.supports_whole_relative_brightness,
            "whole_relative_brightness",
            {"level": SAMPLE_PERCENT},
            ("whole_relative_brightness",),
            lambda: ps.build_whole_relative_brightness(SAMPLE_PERCENT, sku, profile=p),
        ),
        (
            p.supports_video_sensitivity,
            "sensitivity",
            {"level": SAMPLE_PERCENT},
            ("video_sensitivity",),
            lambda: ps.build_video_sensitivity(SAMPLE_PERCENT, sku, profile=p),
        ),
        (
            p.supports_video_saturation_register,
            "saturation_register",
            {"level": SAMPLE_PERCENT},
            ("saturation_register",),
            lambda: ps.build_video_saturation(SAMPLE_PERCENT, sku, profile=p),
        ),
        (
            p.supports_hdmi_input,
            "hdmi_input",
            {"input": HDMI_INPUT},
            ("hdmi_input",),
            lambda: ps.build_hdmi_input(HDMI_INPUT, sku, profile=p),
        ),
        (
            p.supports_hdmi_box_light,
            "hdmi_box_light",
            {"on": True, "level": SAMPLE_PERCENT, "input": HDMI_INPUT},
            ("hdmi_box_light",),
            lambda: ps.build_hdmi_box_light(True, SAMPLE_PERCENT, False, HDMI_INPUT, sku, profile=p),
        ),
        (
            p.supports_video_color_calibration,
            "color_calibration",
            {"channels": list(CALIBRATION_CHANNELS)},
            ("color_calibration",),
            lambda: ps.build_video_color_calibration(CALIBRATION_CHANNELS, sku, profile=p),
        ),
        (
            p.supports_video_color_calibration,
            "color_calibration_red",
            {"channels": [*CALIBRATION_CHANNELS, SAMPLE_PERCENT]},
            ("color_calibration", "color_calibration_red"),
            lambda: ps.build_video_color_calibration((*CALIBRATION_CHANNELS, SAMPLE_PERCENT), sku, profile=p),
        ),
    ):
        if flag:
            i[f"video.{name}"] = Probe(args, build, controls)
    return i


def _setting_probes(p: ModelProfile) -> dict[str, Probe]:
    """Settings whose commands exist only for some revisions: DreamView and low blue light."""
    i: dict[str, Probe] = {}
    for setting in sorted(p.dreamview_operations & DREAMVIEW_VALUES.keys()):
        values = DREAMVIEW_VALUES[setting]
        i[f"dreamview.{setting}"] = Probe(
            {"setting": setting, "values": values},
            lambda setting=setting, values=values: dv.build_dreamview_command(setting, values, p),
            admitted=False,
        )
    for setting in sorted(p.dreamview_reads & {*dv.DREAMVIEW_READ_SETTINGS, "music"}):
        i[f"dreamview.query.{setting}"] = Probe(
            {"setting": setting}, lambda setting=setting: dv.build_dreamview_query(setting, p), admitted=False
        )
    if p.supports_low_blue_light:
        state = lbl.LowBlueLightState(*LOW_BLUE_LIGHT)
        i["low_blue_light.set"] = Probe(
            {"enabled": state.enabled, "level": state.level}, lambda: lbl.build_setting(state, p), admitted=False
        )
        i["low_blue_light.query"] = Probe({}, lambda: lbl.build_query(p), admitted=False)
    return i


def _compile(template: Any, sku: str, p: ModelProfile, slot: int) -> list[bytes] | Settings:
    item = LibraryItem(ITEM_ID, 1, "2026-01-01T00:00:00+00:00", "Template", template.content)
    try:
        compiled = compile_application(item, sku, profile=p)
    except ValueError:
        compiled = compile_application(item, sku, diy_code=slot, profile=p)
    if hasattr(compiled, "packets"):
        return list(compiled.packets)
    # Static and video profiles compile to semantic state; production builds their bytes at apply time.
    return Settings(_plain(compiled))


def _music(sku: str, p: ModelProfile, slug: str, state: Any, sensitivity: int) -> Any:
    """coordinator_modes.async_select_music_slug for a freshly initialised coordinator."""
    mode_id = music_code_for(sku, slug, profile=p)
    variant = music_variant(p, mode_id)
    style = (variant is not None and variant.supports_style) or music_mode_supports_style(sku, mode_id, profile=p)
    calm = bool(variant and variant.calm_default) if style else False
    return prepare_music_profile_writes(
        sku,
        slug,
        sensitivity,
        variant.fixed_colour_default if variant is not None else None,
        calm,
        retained_music_selector_parameters(state, mode_id, p),
        include_parameters=p.music_upload_before_selector or bool(variant and variant.supports_style),
        profile=p,
    )


def _geometry(sku: str, p: ModelProfile) -> dict[str, tuple[ModelProfile, dict[str, int]]]:
    """Installed-geometry profiles the coordinator derives from IC-count reads or configured strings."""
    out: dict[str, tuple[ModelProfile, dict[str, int]]] = {}
    if p.can_read(ReadDomain.PHYSICAL_IC_COUNT):
        ceiling = p.segment_count_capacity or p.segment_count
        for count in INSTALLED_IC_COUNTS.get(sku, DEFAULT_IC_COUNTS):
            if count != p.physical_ic_count and (p.physical_ic_capacity is None or count <= p.physical_ic_capacity):
                installed = profile_with_physical_ic_count(p, count, segment_count_ceiling=ceiling)
                out[f"ic{count}"] = (installed, {"ic_count": count})
    for strings in p.configured_string_counts:
        bulbs = strings * p.bulbs_per_string
        ic = bulbs if p.configured_string_scene_geometry else p.physical_ic_count
        out[f"strings{strings}"] = (
            dataclasses.replace(p, segment_count=bulbs, physical_ic_count=ic),
            {"strings": strings},
        )
    return out


def _capture(sku: str, p: ModelProfile, identity: Identity) -> dict[str, Any]:
    records = {name: _record(probe, sku, p, identity, name) for name, probe in _intents(sku, p, identity).items()}
    for label, (installed, geometry) in _geometry(sku, p).items():
        for name, probe in _intents(sku, installed, identity).items():
            if name.startswith(GEOMETRY_INTENTS):
                with_geometry = dataclasses.replace(probe, args={**probe.args, "geometry": geometry})
                label_name = f"geometry.{label}.{name}"
                records[label_name] = _record(with_geometry, sku, installed, identity, label_name)
    return records


def original_controller_qualified(sku: str, identity: Identity) -> bool:
    """The coordinator qualifies by the advertised name, or by the profile's own versions (and marker) without an ID."""
    if identity.original_controller != "versions":
        return identity.original_controller == "name"
    revision = get_profile(sku).original_controller_revision
    assert revision is not None, f"{sku} has no original-controller versions"
    return (
        (identity.pact_type, identity.pact_code) == (None, None)
        and (identity.firmware, identity.hardware) == (revision.firmware, revision.hardware)
        and (identity.plaintext_marker or not revision.requires_plaintext_marker)
    )


def revision_profile(sku: str, identity: Identity) -> ModelProfile:
    """The profile master resolves for an identity, as the coordinator's authorisation does for entered versions."""
    firmware, hardware, source = identity.firmware, identity.hardware, None
    if identity.configured:
        policy = get_profile(sku).configured_identity
        assert policy is not None, f"{sku} has no configured identity"
        authorised = (identity.pact_type, identity.pact_code) in policy.configured_authorization_pacts
        if "firmware" in identity.configured:
            source = "configured"
            firmware = firmware if authorised else None
        if "hardware" in identity.configured and not authorised:
            hardware = None
    return device_profile(
        sku,
        identity.pact_type,
        identity.pact_code,
        firmware=firmware,
        firmware_source=source if firmware is not None else None,
        hardware=hardware,
        original_controller=original_controller_qualified(sku, identity),
    )


def _plain(value: Any, depth: int = 0) -> Any:
    if value is None or isinstance(value, bool | int | float | str) or depth > 8:
        return value if depth <= 8 else "<depth>"
    if isinstance(value, enum.Enum):
        return value.name
    if isinstance(value, bytes | bytearray):
        return bytes(value).hex()
    if isinstance(value, Mapping):
        return {str(k): _plain(v, depth + 1) for k, v in value.items()}
    if isinstance(value, set | frozenset):
        return sorted((_plain(v, depth + 1) for v in value), key=repr)
    if isinstance(value, list | tuple):
        return [_plain(v, depth + 1) for v in value]
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        fields = ((f.name, getattr(value, f.name)) for f in dataclasses.fields(value))
        return {k: _plain(v, depth + 1) for k, v in fields if v is not None and k not in {"item_id", "artifact_sha256"}}
    if hasattr(value, "_io"):  # Kaitai struct: public fields only
        return {k: _plain(v, depth + 1) for k, v in vars(value).items() if not k.startswith("_") and not callable(v)}
    return repr(value)


def _sample_frames() -> list[str]:
    """AA/EE status literals in tests; short prefixes are zero-padded to 19 bytes plus XOR checksum."""
    found = set()
    for path in sorted((ROOT / "tests").glob("**/*.py")):
        for m in re.finditer(r"""["']((?:aa|ee)[0-9a-f ]{2,60})["']""", path.read_text(), re.IGNORECASE):
            text = m.group(1).replace(" ", "").lower()
            if len(text) % 2 or len(text) > 40:
                continue
            raw = bytes.fromhex(text)
            if len(raw) <= STATUS_FRAME_SIZE:
                raw = raw.ljust(STATUS_FRAME_SIZE, b"\0")
                raw += bytes([reduce(xor, raw, 0)])
            found.add(raw.hex())
    return sorted(found)


def _decode(frame: bytes, sku: str, p: ModelProfile) -> dict[str, Any]:
    try:
        result = decode_status_frame_result(frame, sku, profile=p)
        env = result.parsed
        if env is None:
            return {"rejection": _plain(result.rejection)}
        out = {"parser": result.parser, "domain": _plain(env.domain), "authorized": status_is_authorized(env, p)}
        if env.domain in {StatusDomain.COLOUR_MODE, StatusDomain.MODE} and p.supports_color_mode_readback:
            out["colour_mode"] = _plain(parse_color_mode(env.generated, sku, profile=p))  # coordinator's gate
        else:  # no semantic decoder outside the coordinator: keep the Kaitai fields
            out["generated"] = _plain(env.generated)
        return out
    except Exception as exc:
        return {"error": _err(exc)}


def _context(identity: Identity) -> dict[str, Any]:
    context: dict[str, Any] = {
        "pact": [identity.pact_type, identity.pact_code],
        "firmware": identity.firmware,
        "hardware": identity.hardware,
    }
    optional = {
        "wifi": list(identity.wifi) if identity.wifi else None,
        "original_controller": identity.original_controller,
        "plaintext_marker": identity.plaintext_marker or None,
        "configured": list(identity.configured) or None,
    }
    return context | {key: value for key, value in optional.items() if value is not None}


def build() -> dict[str, Any]:
    full: dict[str, Any] = {}
    decode_profiles: dict[str, tuple[str, ModelProfile]] = {}
    for sku, p in sorted(MODEL_PROFILES.items()):
        declared = _capture(sku, p, UNIDENTIFIED)
        identities = identities_for(sku, p.revision_policy)
        entry: dict[str, Any] = {
            "declared": declared,
            "identity_independent": len(identities) == 1,  # master's output reads no version or protocol ID
            "revisions": {},
        }
        if sku in DECODED:
            decode_profiles[sku] = (sku, p)
        for name, identity in identities.items():
            rp = revision_profile(sku, identity)
            if sku in DECODED:
                decode_profiles[f"{sku}@{name}"] = (sku, rp)
            records = _capture(sku, rp, identity)
            entry["revisions"][name] = {
                "context": _context(identity),
                "changed": {k: v for k, v in records.items() if declared.get(k) != v},
                "removed": sorted(set(declared) - set(records)),
            }
        full[sku] = entry
    if UNEXPECTED_FAULTS:
        raise SystemExit(
            "master raised outside its validation errors; fix the capture or list each in KNOWN_MASTER_FAULTS with "
            "a reason:\n" + "\n".join(sorted(set(UNEXPECTED_FAULTS)))
        )
    decoding = []
    for frame_hex in _sample_frames():
        groups: dict[str, list[str]] = {}
        for label, (sku, p) in sorted(decode_profiles.items()):
            groups.setdefault(json.dumps(_decode(bytes.fromhex(frame_hex), sku, p), sort_keys=True), []).append(label)
        decoded = [json.loads(k) for k in groups]
        if not any(d.get("authorized") and d.get("domain") != "other" for d in decoded):
            continue  # no decoded profile would act on this frame
        decoding.append(
            {
                "frame": frame_hex,
                "results": [{"profiles": v, "decoded": json.loads(k)} for k, v in sorted(groups.items())],
            }
        )
    return {"format": FORMAT, "master_commit": MASTER_COMMIT, "full": full, "decoding": decoding}


def _expands(path: tuple[str, ...]) -> bool:
    """The structural levels get a line each; an intent's record, an identity's context and removals stay on one."""
    if len(path) < 2:
        return True
    if path[0] != "full":
        return False
    if len(path) <= 3:
        return True
    return path[2] == "revisions" and (len(path) == 4 or path[4:] == ("changed",))


def render(data: dict[str, Any]) -> str:
    """Sorted JSON with one line per leaf entry so diffs stay line-oriented."""

    def emit(value: Any, path: tuple[str, ...], indent: int) -> str:
        if isinstance(value, list) and path == ("decoding",):
            return (
                "[\n"
                + ",\n".join(" " * (indent + 1) + json.dumps(v, sort_keys=True, separators=(",", ":")) for v in value)
                + "\n"
                + " " * indent
                + "]"
            )
        if not (isinstance(value, dict) and _expands(path)):
            return json.dumps(value, sort_keys=True, separators=(",", ":"))
        pad = " " * (indent + 1)
        items = [f"{pad}{json.dumps(k)}: {emit(v, (*path, k), indent + 1)}" for k, v in sorted(value.items())]
        return "{\n" + ",\n".join(items) + "\n" + " " * indent + "}"

    text = emit(data, (), 0) + "\n"
    assert json.loads(text) == json.loads(json.dumps(data))
    return text


SUMMARY_WIDTH = 100


def _identity_records(entry: dict[str, Any], name: str | None) -> dict[str, Any]:
    records = dict(entry["declared"])
    if name is not None:
        revision = entry["revisions"][name]
        records.update(revision["changed"])
        for removed in revision["removed"]:
            records.pop(removed, None)
    return records


def _short(record: Any) -> str:
    text = json.dumps(record, sort_keys=True, separators=(",", ":"))
    return text if len(text) <= SUMMARY_WIDTH else text[: SUMMARY_WIDTH - 3] + "..."


def record_hash(record: Mapping[str, Any]) -> str:
    """The hash earlier files kept for a record: its byte fields, sorted, compact-default JSON."""
    kept = {key: record[key] for key in BYTE_FIELDS if key in record}
    return hashlib.sha256(json.dumps(kept, sort_keys=True).encode()).hexdigest()[:HASH_LENGTH]


def _compared(record: Any, *, bytes_only: bool) -> Any:
    if bytes_only and isinstance(record, dict):
        return {key: record[key] for key in BYTE_FIELDS if key in record}
    return record


def _compare_hashes(old: dict[str, Any], new: dict[str, Any]) -> list[str]:
    """Earlier files kept a hash per intent for SKUs they did not record in full; check them against the new records."""
    lines = []
    for sku, hashes in sorted(old.get("hashes", {}).items()):
        if sku not in new["full"]:
            lines.append(f"{sku}: removed")
            continue
        declared = new["full"][sku]["declared"]
        for intent, was in sorted(hashes.items()):
            if intent not in declared:
                lines.append(f"{sku} declared {intent}: removed")
            elif record_hash(declared[intent]) != was:
                lines.append(f"{sku} declared {intent}: hash changed")
        lines.extend(f"{sku} declared {intent}: added" for intent in sorted(declared.keys() - hashes.keys()))
    return lines


def _compare_entry_fields(sku: str, before: dict[str, Any] | None, after: dict[str, Any] | None) -> list[str]:
    """Everything an entry holds besides its records, such as the flag that changes how it is graded."""
    if before is None or after is None:
        return []
    keys = (before.keys() | after.keys()) - {"declared", "revisions"}
    return [
        f"{sku}: {key} {before.get(key)} -> {after.get(key)}"
        for key in sorted(keys)
        if before.get(key) != after.get(key)
    ]


def compare(old: dict[str, Any], new: dict[str, Any]) -> list[str]:
    """Lines naming each SKU, identity and intent whose record differs between two captures."""
    lines = []
    if old.get("format") != new["format"]:
        lines.append(f"format: {old.get('format')} -> {new['format']}")
    bytes_only = old.get("format") != new["format"]  # records of another format agree only on what both hold
    if old.get("master_commit") != new["master_commit"]:
        lines.append(f"master_commit: {old.get('master_commit')} -> {new['master_commit']}")
    lines.extend(_compare_hashes(old, new))
    for sku in sorted(old["full"].keys() | new["full"].keys()):
        lines.extend(_compare_entry_fields(sku, old["full"].get(sku), new["full"].get(sku)))
        if sku not in old["full"] or sku not in new["full"]:
            if sku not in old.get("hashes", {}):
                lines.append(f"{sku}: {'added' if sku in new['full'] else 'removed'}")
            continue
        before, after = old["full"][sku], new["full"][sku]
        names = {None: "declared", **{n: n for n in before["revisions"].keys() | after["revisions"].keys()}}
        for key, name in sorted(names.items(), key=lambda item: item[1]):
            if key is not None and (key not in before["revisions"] or key not in after["revisions"]):
                lines.append(f"{sku} {name}: {'added' if key in after['revisions'] else 'removed'} identity")
                continue
            if key is not None and before["revisions"][key]["context"] != after["revisions"][key]["context"]:
                lines.append(f"{sku} {name}: context differs")
            was, now = _identity_records(before, key), _identity_records(after, key)
            for intent in sorted(was.keys() | now.keys()):
                old_record, new_record = was.get(intent), now.get(intent)
                if _compared(old_record, bytes_only=bytes_only) == _compared(new_record, bytes_only=bytes_only):
                    continue
                kind = "added" if intent not in was else "removed" if intent not in now else "changed"
                detail = f": {_short(old_record)} -> {_short(new_record)}" if kind == "changed" else ""
                lines.append(f"{sku} {name} {intent}: {kind}{detail}")
    if old.get("decoding") != new["decoding"]:
        lines.append("decoding differs")
    return lines


def audit() -> list[str]:
    """Identities whose profiles differ although every recorded command is the same: no command tells them apart."""
    lines = []
    for sku, p in sorted(MODEL_PROFILES.items()):
        groups: dict[str, list[tuple[str, ModelProfile]]] = {}
        for name, identity in identities_for(sku, p.revision_policy).items():
            rp = revision_profile(sku, identity)
            groups.setdefault(json.dumps(_capture(sku, rp, identity), sort_keys=True), []).append((name, rp))
        for members in groups.values():
            first_name, first = members[0]
            for name, rp in members[1:]:
                differing = [f.name for f in dataclasses.fields(rp) if getattr(rp, f.name) != getattr(first, f.name)]
                if differing:
                    lines.append(f"{sku} {first_name} = {name}: {', '.join(differing)}")
    return lines


def main() -> int:
    if "--audit" in sys.argv:
        lines = audit()
        print("\n".join(lines) if lines else "every identity is told apart")
        return 0
    data = build()
    text = render(data)
    if "--compare" in sys.argv:
        lines = compare(json.loads(Path(sys.argv[sys.argv.index("--compare") + 1]).read_text()), data)
        print("\n".join(lines) if lines else "no differences")
        return 1 if lines else 0
    if "--check" in sys.argv:
        same = OUTPUT.read_text() == text
        print("baseline matches" if same else "baseline differs", file=sys.stderr)
        return 0 if same else 1
    OUTPUT.write_text(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
