"""Temporary 8.0 rebuild baseline of pre-rebuild wire bytes and status decoding.

    uv run python -m tools.rebuild_baseline.capture           # rewrite baseline.json
    uv run python -m tools.rebuild_baseline.capture --check   # exit 1 if the current code differs
    uv run python -m tools.rebuild_baseline.capture --compare OLD.json   # what differs from an earlier capture

Delete this directory once the rebuild has been compared against it.
"""

from __future__ import annotations

import dataclasses
import enum
import json
import re
import sys
from collections.abc import Callable, Mapping
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import UUID

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

# ruff: noqa: E402, BLE001
from custom_components.ha_govee_led_ble import light_commands as lc
from custom_components.ha_govee_led_ble import protocol_commands as pc
from custom_components.ha_govee_led_ble import protocol_settings as ps
from custom_components.ha_govee_led_ble.const import (
    MODEL_PROFILES,
    ModelProfile,
    ReadDomain,
    device_profile,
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
from custom_components.ha_govee_led_ble.effect_domain import LibraryItem
from custom_components.ha_govee_led_ble.music_commands import prepare_music_profile_writes
from custom_components.ha_govee_led_ble.music_protocol import music_code_for, music_mode_supports_style
from custom_components.ha_govee_led_ble.music_semantics import music_variant, retained_music_selector_parameters
from custom_components.ha_govee_led_ble.native_scenes import build_native_scene_packets
from custom_components.ha_govee_led_ble.protocol_admission import require_profile_packet
from custom_components.ha_govee_led_ble.scenes import MODEL_SCENES
from tools.rebuild_baseline.identities import identities_for

OUTPUT = Path(__file__).with_name("baseline.json")
MASTER_COMMIT = "7c8d2f9e61b78f2099a266f15af78c691ba3074b"
FORMAT = 3
# Status decoding is recorded for these SKUs and their identities.
DECODED = ("H617A", "H618A", "H6199")
ITEM_ID = UUID("00000000-0000-4000-8000-000000000001")


def _err(exc: BaseException) -> str:
    return f"{type(exc).__name__}: {exc}"


def _wire(packet: bytes, sku: str, p: ModelProfile) -> bytes:
    """Transform selection of GoveeBLECoordinator._async_write_packet; encryption is excluded."""
    if packet[:1] == b"\xaa":
        transform = p.status_query_transform or p.outbound_transform
    elif parse_write_state(packet, sku, profile=p).static is not None:
        transform = p.static_outbound_transform or p.outbound_transform
    else:
        transform = p.outbound_transform
    return transform(packet) if transform else packet


def _record(fn: Callable[[], Any], sku: str, p: ModelProfile) -> dict[str, Any]:
    try:
        result = fn()
        packets = [result] if isinstance(result, bytes) else [e[0] if isinstance(e, tuple) else e for e in result]
    except Exception as exc:
        return {"error": _err(exc)}
    record: dict[str, Any] = {"frames": [bytes(x).hex() for x in packets]}
    wire, admission = [], []
    for packet in packets:
        try:
            wire.append(_wire(packet, sku, p).hex())
        except Exception as exc:
            wire.append(_err(exc))
        try:
            require_profile_packet(packet, p)
            admission.append("ok")
        except Exception as exc:
            admission.append(_err(exc))
    if wire != record["frames"]:
        record["wire"] = wire
    if set(admission) != {"ok"} and admission:
        record["admission"] = admission
    return record


def _intents(sku: str, p: ModelProfile) -> dict[str, Callable[[], Any]]:
    """Intents the profile exposes, built through the same entry points production uses."""
    i: dict[str, Callable[[], Any]] = {
        "power.on": lambda: pc.build_power(True, sku, profile=p),
        "power.off": lambda: pc.build_power(False, sku, profile=p),
        "query.power": lambda: ps.build_power_query(sku, profile=p),
        "query.brightness": lambda: ps.build_brightness_query(sku, profile=p),
        "query.colour_mode": lambda: ps.build_colour_mode_query(sku, profile=p),
        "query.firmware": lambda: ps.build_firmware_query(sku, profile=p),
        "query.hardware": lambda: ps.build_hardware_query(sku, profile=p),
        "query.pact": lambda: ps.build_pact_query(p),
    }
    for pct in (0, 1, 50, 100):
        i[f"brightness.{pct}"] = lambda pct=pct: pc.build_brightness(pct, sku, profile=p)
    if p.supports_rgb:
        for name, rgb in {
            "red": (255, 0, 0),
            "white": (255, 255, 255),
            "123456": (18, 52, 86),
            "black": (0, 0, 0),
        }.items():
            i[f"rgb.{name}"] = lambda rgb=rgb: lc.build_color_rgb(*rgb, sku, profile=p)
    mid = None
    if p.supports_color_temperature and p.color_temp_range:
        low, high = p.color_temp_range
        mid = (low + high) // 200 * 100
        for label, k in {"min": low, "mid": mid, "max": high, "below_min": low - 500, "off_grid": mid + 49}.items():
            i[f"color_temp.{label}"] = lambda k=k: lc.build_color_temp(k, sku, profile=p)
    if p.supports_segments:
        n = p.segment_count
        sel = {"first": (1,), "half": tuple(range(1, n // 2 + 1)) or (1,), "all": tuple(range(1, n + 1))}
        for label, segs in sel.items():
            i[f"segment.color.{label}"] = lambda s=segs: lc.build_segment_paint([(s, (255, 0, 0))], sku, profile=p)
            if p.supports_segment_brightness:
                for pct in (1, 100):
                    i[f"segment.brightness.{label}.{pct}"] = lambda s=segs, v=pct: lc.build_segment_brightness_packets(
                        s, v, sku, profile=p
                    )
            if p.supports_segment_color_temperature and mid:
                i[f"segment.color_temp.{label}"] = lambda s=segs: lc.build_segment_kelvin_packets(
                    s, mid, sku, profile=p
                )
        i["segment.color.two_groups"] = lambda: lc.build_segment_paint(
            [(sel["half"], (0, 0, 255)), ((n,), (0, 255, 0))], sku, profile=p
        )
        i["segment.color.out_of_range"] = lambda: lc.build_segment_paint([((n + 1,), (1, 2, 3))], sku, profile=p)
    if p.bulk_status_grammar:
        i["query.bulk_status"] = lambda: ps.build_bulk_status_query(p)
    if p.can_read(ReadDomain.SEGMENTS):
        for g in range(1, max(1, p.segment_group_count) + 1):
            i[f"query.segments.{g}"] = lambda g=g: ps.build_segment_query(g, sku, profile=p)
    sibling = True if p.setting_grammar_has("paired_bar_settings") else None  # coordinator passes True
    for c in sorted(p.boolean_controls):
        for on in (True, False):
            i[f"boolean.{c}.{'on' if on else 'off'}"] = lambda c=c, on=on: ps.build_boolean_control(
                c, on, sku, profile=p, sibling_enabled=sibling
            )
        i[f"boolean.{c}.query"] = lambda c=c: ps.build_boolean_control_query(c, sku, profile=p)
    if p.supports_power_on_behaviour:
        i["power_on_behaviour.query"] = lambda: ps.build_power_on_behaviour_query(p)
    if p.supports_scenes and MODEL_SCENES.get(sku):
        scenes = MODEL_SCENES[sku]
        keys = list(scenes)
        picked = {keys[0]: None, keys[len(keys) // 2]: None}
        shapes: set[tuple[Any, ...]] = set()
        for key, s in scenes.items():  # first scene of each distinct catalogue shape
            shape = (s.scene_type, s.selector_only, s.local_only, bool(s.param), bool(s.music_code), s.command_version)
            if shape not in shapes:
                shapes.add(shape)
                picked[key] = None
        for key in picked:
            i[f"scene.{key}"] = lambda s=scenes[key]: build_native_scene_packets(sku, s, profile=p)
    catalogue = MODEL_EFFECT_CATALOGUES.get(sku)
    if catalogue is not None:
        seen: set[tuple[str, str]] = set()
        for t in catalogue.templates_for_profile(p):
            if (t.category, type(t.content).__name__) not in seen:
                seen.add((t.category, type(t.content).__name__))
                i[f"effect.{t.category}.{t.id}"] = lambda t=t: _compile(t, sku, p, catalogue.diy_destination_min)
    if p.music_modes:
        state = SimpleNamespace(profile=p)
        _ActiveModeMixin._init_mode_state(state)  # type: ignore[arg-type]  # coordinator defaults
        for slug in p.music_modes:
            i[f"music.{slug}"] = lambda slug=slug: _music(sku, p, slug, state, state.music_sensitivity)
        i[f"music.{p.music_modes[0]}.sensitivity_50"] = lambda: _music(sku, p, p.music_modes[0], state, 50)
    if p.supports_video_mode and p.video_modes:
        soft = min(100, p.video_softness_max)
        params = dict(p.default_video_parameters)
        if not params and p.video_grammar_has("video_embedded_parameters"):
            params = {"left_percent": 50, "top_percent": 60, "right_percent": 70, "bottom_percent": 80}
        for m in p.video_modes:
            i[f"video.mode.{m}"] = lambda m=m: pc.build_video_mode(
                m, True, 100, False, soft, sku, values=params, profile=p
            )
        i["video.mode.part_sound_sat50"] = lambda: pc.build_video_mode(
            p.video_modes[0], False, 50, True, soft, sku, values=params, profile=p
        )
    scalar = p.video_white_balance_representation == "scalar"
    hdmi = p.blank_screen_representation == "hdmi"
    for flag, name, fn in (
        (
            p.supports_white_balance,
            "white_balance",
            lambda: pc.build_white_balance(*((17, None) if scalar else (128, 128)), sku),
        ),
        (
            p.supports_blank_screen,
            "blank_screen.on",
            lambda: pc.build_blank_screen(True, sku, **({"duration_seconds": 30} if hdmi else {})),
        ),
        (p.supports_black_border, "black_border.on", lambda: pc.build_black_border(True, sku)),
        (p.supports_hdr_contrast, "hdr_contrast", lambda: pc.build_hdr_contrast(True, 2, sku)),
        (
            p.supports_relative_brightness,
            "relative_brightness",
            lambda: pc.build_relative_brightness(
                50, 60, 70, 80, sku, *((90, 100) if len(p.video_brightness_zones) == 6 else ())
            ),
        ),
        (
            p.supports_whole_relative_brightness,
            "whole_relative_brightness",
            lambda: ps.build_whole_relative_brightness(50, sku, profile=p),
        ),
        (p.supports_video_sensitivity, "sensitivity", lambda: ps.build_video_sensitivity(50, sku, profile=p)),
        (
            p.supports_video_saturation_register,
            "saturation_register",
            lambda: ps.build_video_saturation(50, sku, profile=p),
        ),
        (p.supports_hdmi_input, "hdmi_input", lambda: ps.build_hdmi_input(1, sku, profile=p)),
        (
            p.supports_hdmi_box_light,
            "hdmi_box_light",
            lambda: ps.build_hdmi_box_light(True, 50, False, 1, sku, profile=p),
        ),
        (
            p.supports_video_color_calibration,
            "color_calibration",
            lambda: ps.build_video_color_calibration((50, 50, 50), sku, profile=p),
        ),
    ):
        if flag:
            i[f"video.{name}"] = fn
    return i


def _compile(template: Any, sku: str, p: ModelProfile, slot: int) -> list[bytes]:
    item = LibraryItem(ITEM_ID, 1, "2026-01-01T00:00:00+00:00", "Template", template.content)
    try:
        compiled = compile_application(item, sku, profile=p)
    except ValueError:
        compiled = compile_application(item, sku, diy_code=slot, profile=p)
    if hasattr(compiled, "packets"):
        return list(compiled.packets)
    # Static and video profiles compile to semantic state; production builds their bytes at apply time.
    return [json.dumps(_plain(compiled), sort_keys=True).encode()]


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


def _geometry(p: ModelProfile) -> dict[str, ModelProfile]:
    """Installed-geometry profiles the coordinator derives from IC-count reads or configured strings."""
    out = {}
    if p.physical_ic_count is None and p.can_read(ReadDomain.PHYSICAL_IC_COUNT):
        n = min(60, p.physical_ic_capacity or 60)
        out[f"ic{n}"] = profile_with_physical_ic_count(
            p, n, segment_count_ceiling=p.segment_count_capacity or p.segment_count
        )
    if p.configured_string_counts:
        s = p.configured_string_counts[0]
        bulbs = s * p.bulbs_per_string
        ic = bulbs if p.configured_string_scene_geometry else p.physical_ic_count
        out[f"strings{s}"] = dataclasses.replace(p, segment_count=bulbs, physical_ic_count=ic)
    return out


def _capture(sku: str, p: ModelProfile) -> dict[str, Any]:
    records = {name: _record(fn, sku, p) for name, fn in _intents(sku, p).items()}
    for label, gp in _geometry(p).items():
        for name, fn in _intents(sku, gp).items():
            if name.startswith(("segment.", "scene.", "effect.", "music.")):
                records[f"geometry.{label}.{name}"] = _record(fn, sku, gp)
    return records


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
            if len(raw) < 20:
                raw = raw.ljust(19, b"\0")
                raw += bytes([__import__("functools").reduce(lambda a, b: a ^ b, raw, 0)])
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


def build() -> dict[str, Any]:
    full: dict[str, Any] = {}
    decode_profiles: dict[str, tuple[str, ModelProfile]] = {}
    for sku, p in sorted(MODEL_PROFILES.items()):
        declared = _capture(sku, p)
        entry: dict[str, Any] = {"declared": declared, "revisions": {}}
        if sku in DECODED:
            decode_profiles[sku] = (sku, p)
        for name, identity in identities_for(sku).items():
            rp = device_profile(
                sku,
                identity.pact_type,
                identity.pact_code,
                firmware=identity.firmware,
                hardware=identity.hardware,
                original_controller=identity.original_controller,
            )
            if sku in DECODED:
                decode_profiles[f"{sku}@{name}"] = (sku, rp)
            records = _capture(sku, rp)
            context: dict[str, Any] = {
                "pact": [identity.pact_type, identity.pact_code],
                "firmware": identity.firmware,
                "hardware": identity.hardware,
            }
            if identity.wifi:
                context["wifi"] = list(identity.wifi)
            if identity.original_controller:
                context["original_controller"] = True
            entry["revisions"][name] = {
                "context": context,
                "changed": {k: v for k, v in records.items() if declared.get(k) != v},
                "removed": sorted(set(declared) - set(records)),
            }
        full[sku] = entry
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


def render(data: dict[str, Any]) -> str:
    """Sorted JSON with one line per leaf entry so diffs stay line-oriented."""

    def emit(value: Any, path: tuple[str, ...], indent: int) -> str:
        # Expand only the structural levels; leaf records are one compact line.
        expand = isinstance(value, dict) and (
            len(path) < 2 or (path[0] == "full" and len(path) < 5 and path[-1] != "context")
        )
        if isinstance(value, list) and path == ("decoding",):
            return (
                "[\n"
                + ",\n".join(" " * (indent + 1) + json.dumps(v, sort_keys=True, separators=(",", ":")) for v in value)
                + "\n"
                + " " * indent
                + "]"
            )
        if not expand:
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


def compare(old: dict[str, Any], new: dict[str, Any]) -> list[str]:
    """Lines naming each SKU, identity and intent whose record differs between two captures."""
    lines = []
    if old.get("master_commit") != new["master_commit"]:
        lines.append(f"master_commit: {old.get('master_commit')} -> {new['master_commit']}")
    for sku in sorted(old["full"].keys() | new["full"].keys()):
        if sku not in old["full"] or sku not in new["full"]:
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
                if was.get(intent) == now.get(intent):
                    continue
                kind = "added" if intent not in was else "removed" if intent not in now else "changed"
                detail = f": {_short(was.get(intent))} -> {_short(now.get(intent))}" if kind == "changed" else ""
                lines.append(f"{sku} {name} {intent}: {kind}{detail}")
    if old.get("decoding") != new["decoding"]:
        lines.append("decoding differs")
    return lines


def main() -> int:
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
