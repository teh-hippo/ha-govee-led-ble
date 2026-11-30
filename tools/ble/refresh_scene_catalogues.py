#!/usr/bin/env python3
"""Refresh the committed per-model scene snapshots from Govee's catalogue API.

Run ``make protocol`` first.  Refresh a new SKU's snapshot before registering its runtime profile:
runtime imports load every registered catalogue, so the tool may fail to start otherwise.  Commit the full
snapshot; catalogue availability proves scene identity only, not transport, activation or readback.
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import math
import sys
import urllib.parse
import urllib.request
import warnings
from importlib import import_module
from pathlib import Path
from typing import Any, cast

from kaitaistruct import KaitaiStream

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

SceneBody = cast(
    Any,
    import_module("custom_components.ha_govee_led_ble.generated_protocol.scene_body").SceneBody,
)

API_URL = "https://app2.govee.com/appsku/v1/light-effect-libraries"
APP_VERSION = "9999999"
SNAPSHOT_DIR = Path(__file__).parents[2] / "custom_components" / "ha_govee_led_ble" / "scene_catalogues"
DEFAULT_SKUS = tuple(sorted(path.stem for path in SNAPSHOT_DIR.glob("*.json")))

_SPEED_METADATA_SKUS = frozenset(
    {
        "H1771",
        "H1AB2",
        "H6046",
        "H605C",
        "H6072",
        "H607C",
        "H6093",
        "H6097",
        "H60A1",
        "H60A6",
        "H60B0",
        "H60B2",
        "H6117",
        "H617A",
        "H618A",
        "H619A",
        "H7020",
        "H7029",
        "H7025",
        "H705A",
        "H70C2",
    }
)

# These models derive the initial speed selection from metadata and rewrite every
# configured field before upload, so embedded field values are not the default-speed invariant.
_METADATA_DEFAULT_SPEED_SKUS = frozenset(
    {"H1AB2", "H1771", "H607C", "H60A1", "H60B0", "H60B2", "H7020", "H7029", "H7025", "H705A", "H70C2"}
)

# Glacier's application path rewrites its stale stored movement fields.
_VERIFIED_SPEED_DEFAULT_REWRITES = frozenset({("H617A", 1026, 1088), ("H618A", 1026, 12758), ("H618A", 1071, 12787)})


def fetch_library(sku: str) -> dict[str, Any]:
    url = f"{API_URL}?sku={urllib.parse.quote(sku)}"
    request = urllib.request.Request(  # noqa: S310
        url,
        headers={"AppVersion": APP_VERSION},
    )
    with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310
        return cast(dict[str, Any], json.load(response))


def _special_effect(effect: dict[str, Any], sku: str) -> dict[str, Any] | None:
    return next(
        (special for special in effect.get("specialEffect") or [] if sku in (special.get("supportSku") or [])),
        None,
    )


def _resolved_effect(effect: dict[str, Any], sku: str) -> dict[str, Any]:
    special = _special_effect(effect, sku)
    if special is None:
        return effect

    resolved = dict(effect)
    resolved["cmdVersion"] = special.get("cmdVersion", 0)
    if special.get("sceneCode", 0) > 0:
        resolved["sceneCode"] = special["sceneCode"]
    if special.get("scenceParam"):
        resolved["scenceParam"] = special["scenceParam"]
    if special.get("scenceParamId", 0) != 0:
        resolved["scenceParamId"] = special["scenceParamId"]
    if special.get("sceneCode", 0) > 0 or (special.get("sceneType", 0) > 0 and special.get("scenceParam")):
        resolved["sceneType"] = special.get("sceneType", 0)
    return resolved


def _speed_config(effect: dict[str, Any]) -> list[dict[str, Any]] | dict[str, Any]:
    config = effect.get("speedInfo", {}).get("config") or ""
    if not config:
        return []
    parsed = json.loads(config)
    if not isinstance(parsed, list | dict):
        raise ValueError("scene speed config must be a list or per-layer object")
    return cast(list[dict[str, Any]] | dict[str, Any], parsed)


def _parse_scene_records(param: str) -> list[Any]:
    payload = base64.b64decode(param)
    used = 3 + len(payload)
    num_chunks = max(2, math.ceil(used / 17))
    body = bytes((1, num_chunks, 2)) + payload
    body += bytes(num_chunks * 17 - len(body))
    parsed = SceneBody(KaitaiStream(io.BytesIO(body)))
    parsed._read()
    return cast(list[Any], parsed.records)


def _parse_native_scene_layers(param: str) -> list[Any]:
    body_type = import_module("custom_components.ha_govee_led_ble.generated_protocol.h60a6_diy_body").H60a6DiyBody
    parsed = body_type(KaitaiStream(io.BytesIO(base64.b64decode(param, validate=True))))
    parsed._read()
    return cast(list[Any], parsed.payload.layers)


def _parse_scene_v2_records(param: str) -> list[Any]:
    from custom_components.ha_govee_led_ble.generated_protocol_adapter import parse_scene_body
    from custom_components.ha_govee_led_ble.protocol_core import H607cSceneBody

    payload = base64.b64decode(param, validate=True)
    if payload[:1] == b"\x51":
        from custom_components.ha_govee_led_ble.h60b0_effects import parse_combined_scene

        return cast(list[Any], parse_combined_scene(payload).rgbic.body.records)
    parsed, _padding = parse_scene_body(
        payload,
        scene_type=int(H607cSceneBody.CatalogueType.layered_scene),
    )
    return cast(list[Any], parsed.records)


def _snapshot_layer_speed(
    effect: dict[str, Any],
    config: dict[str, Any],
    label: str,
) -> dict[str, Any]:
    if effect.get("diyEffectCode") != [797]:
        raise ValueError(f"{label}: per-layer Speed requires native DIY family metadata")
    rows = config.get("speeds")
    if not isinstance(rows, list) or not rows or any(not isinstance(row, list) or not row for row in rows):
        raise ValueError(f"{label}: per-layer Speed requires non-empty option rows")
    default_index = int(config["defSpeedIndex"])
    if not 0 <= default_index < len(rows):
        raise ValueError(f"{label}: default Speed position outside option list")
    layers = _parse_native_scene_layers(str(effect["scenceParam"]))
    if any(len(row) != len(layers) for row in rows):
        raise ValueError(f"{label}: Speed rows must each contain {len(layers)} layer values")
    if any(not hasattr(layer.body, "speed") for layer in layers):
        raise ValueError(f"{label}: Speed refers to a native DIY layer without a known speed field")
    return {
        "default_index": default_index,
        "layer_speeds": [[int(value) for value in row] for row in rows],
    }


def _snapshot_speed(
    effect: dict[str, Any],
    label: str,
    *,
    metadata_default_applied: bool = False,
    model: str | None = None,
) -> dict[str, Any] | None:
    if not effect.get("speedInfo", {}).get("supSpeed"):
        return None
    config = _speed_config(effect)
    if model == "H6093":
        from custom_components.ha_govee_led_ble.projector_protocol import decode_projector
        from custom_components.ha_govee_led_ble.scenes import ProjectorSpeed, SceneSpeed

        if not isinstance(config, dict) or not config.get("speeds") or config.get("defSpeedIndex", -1) < 0:
            return None
        rows = config["speeds"]
        body = decode_projector(base64.b64decode(effect["scenceParam"], validate=True))
        options = tuple(
            tuple(ProjectorSpeed(tuple(layer["auroraSpeeds"]), tuple(layer["laserSpeeds"])) for layer in row)
            for row in rows
        )
        speed = SceneSpeed(int(config["defSpeedIndex"]), projector_speeds=options)
        _ = speed.option_count
        if any(len(row) > len(body.projector_layers) for row in options):
            raise ValueError(f"{label}: projector Speed addresses an absent scene layer")
        return {
            "default_index": speed.default_index,
            "projector_speeds": [
                [{"aurora": list(layer.aurora), "stars": list(layer.stars)} for layer in row] for row in options
            ],
        }
    if int(effect.get("sceneType", 2)) == 5:
        if not isinstance(config, dict):
            raise ValueError(f"{label}: native DIY Speed config must be a per-layer object")
        return _snapshot_layer_speed(effect, config, label)
    scene_type = int(effect.get("sceneType", 2))
    if scene_type not in {2, 6}:
        raise ValueError(f"{label}: only layered scenes can expose page Speed")
    if not isinstance(config, list):
        raise ValueError(f"{label}: layered Speed config must be a page list")

    combined = model == "H60B0"
    keys = (
        ("moveIn", "moveAll", "color", "bright", "shuiBoWenColorSpeed", "shuiBoWenLiudongSpeed")
        if combined
        else ("moveIn", "moveAll", "color", "bright")
    )
    entries = [entry for entry in config if any(key in entry for key in keys)]
    if not entries:
        return None

    default_indices = {int(entry["defaultIndex"]) for entry in entries}
    if len(default_indices) != 1:
        raise ValueError(f"{label}: inconsistent default Speed positions")
    default_index = default_indices.pop()
    records = (_parse_scene_v2_records if scene_type == 6 else _parse_scene_records)(str(effect["scenceParam"]))
    pages: list[dict[str, Any]] = []
    option_counts: set[int] = set()

    for entry in entries:
        page = int(entry["page"])
        rgbic_fields = any(entry.get(key) for key in ("moveIn", "moveAll", "color", "bright"))
        if rgbic_fields and not 0 <= page < len(records):
            warnings.warn(
                f"{label}: Speed page {page} outside {len(records)} records; omitting Speed",
                stacklevel=2,
            )
            return None

        brightness = [
            {
                "block": int(item["brightPage"]),
                "values": [int(value) for value in item["brightValue"]],
            }
            for item in entry.get("bright", [])
        ]
        option_lists = [
            entry.get("moveIn", []),
            entry.get("moveAll", []),
            entry.get("color", []),
            entry.get("shuiBoWenColorSpeed", []) if combined else [],
            entry.get("shuiBoWenLiudongSpeed", []) if combined else [],
            *(item["values"] for item in brightness),
        ]
        for values in option_lists:
            if not values:
                continue
            option_counts.add(len(values))
            if not 0 <= default_index < len(values):
                raise ValueError(f"{label}: default Speed position outside option list")

        num_blocks = cast(int, records[page].body.num_brightness_blocks) if rgbic_fields else 0
        if any(not 0 <= cast(int, item["block"]) < num_blocks for item in brightness):
            raise ValueError(f"{label}: brightness block outside parsed record")

        page_data: dict[str, Any] = {"page": page}
        for source, target in (
            ("moveIn", "move_in"),
            ("moveAll", "move_all"),
            ("color", "colour_speed"),
            *(
                (
                    ("shuiBoWenColorSpeed", "ripple_colour_speed"),
                    ("shuiBoWenLiudongSpeed", "ripple_movement_speed"),
                )
                if combined
                else ()
            ),
        ):
            if values := entry.get(source):
                page_data[target] = [int(value) for value in values]
        if brightness:
            page_data["brightness"] = brightness
        pages.append(page_data)

    if len(option_counts) != 1:
        raise ValueError(f"{label}: inconsistent Speed option counts")

    mismatches: list[str] = []
    for page_spec in pages:
        if not any(key in page_spec for key in ("move_in", "move_all", "colour_speed", "brightness")):
            continue
        body = records[page_spec["page"]].body
        for field, actual in (
            ("move_in", body.selected_area_movement.speed),
            ("move_all", body.overall_movement.speed),
            ("colour_speed", body.colour_speed),
        ):
            if values := page_spec.get(field):
                expected = values[default_index]
                if actual != expected:
                    mismatches.append(f"page {page_spec['page']} {field} stores {actual}, default is {expected}")
        for brightness_spec in page_spec.get("brightness", []):
            actual = body.brightness_blocks[brightness_spec["block"]].brightness_speed
            expected = brightness_spec["values"][default_index]
            if actual != expected:
                mismatches.append(
                    f"page {page_spec['page']} brightness block {brightness_spec['block']} "
                    f"stores {actual}, default is {expected}"
                )

    if mismatches and not metadata_default_applied:
        warnings.warn(
            f"{label}: default Speed metadata does not reproduce the stored scene body "
            f"({'; '.join(mismatches)}); omitting Speed",
            stacklevel=2,
        )
        return None
    return {"default_index": default_index, "pages": pages}


def build_snapshot(raw: dict[str, Any], sku: str) -> dict[str, Any]:
    if raw.get("status") != 200:
        raise ValueError(f"{sku}: API returned status={raw.get('status')} message={raw.get('message')!r}")

    categories = []
    effects = []
    identities: set[tuple[int, int]] = set()

    for category in raw.get("data", {}).get("categories", []):
        category_id = int(category["categoryId"])
        categories.append({"id": category_id, "name": str(category["categoryName"])})
        for scene in category.get("scenes", []):
            scene_id = int(scene["sceneId"])
            name = str(scene["sceneName"])
            light_effects = scene.get("lightEffects", [])
            for index, source_effect in enumerate(light_effects):
                effect = _resolved_effect(source_effect, sku)
                effect_id = int(effect["scenceParamId"])
                identity = (scene_id, effect_id)
                if identity in identities:
                    raise ValueError(f"{sku}: duplicate scene/effect identity {identity}")
                identities.add(identity)

                entry: dict[str, Any] = {
                    "category_id": category_id,
                    "scene_id": scene_id,
                    "effect_id": effect_id,
                    "name": name,
                    "code": int(effect["sceneCode"]),
                    "scene_type": int(effect.get("sceneType", scene.get("sceneType", 2))),
                }
                if sku == "H6199":
                    entry["music_code"] = 0
                if command_version := int(effect.get("cmdVersion") or 0):
                    entry["command_version"] = command_version
                variant = str(effect.get("scenceName") or "")
                if variant or len(light_effects) > 1:
                    entry["variant"] = variant or f"#{index}"
                if param := str(effect.get("scenceParam") or ""):
                    entry["param"] = param
                if codes := effect.get("diyEffectCode"):
                    entry["diy_effect_codes"] = [int(code) for code in codes]
                if sku in _SPEED_METADATA_SKUS and (
                    speed := _snapshot_speed(
                        effect,
                        f"{name}-{variant}" if variant else name,
                        model=sku,
                        metadata_default_applied=sku in _METADATA_DEFAULT_SPEED_SKUS
                        or (sku, scene_id, effect_id) in _VERIFIED_SPEED_DEFAULT_REWRITES,
                    )
                ):
                    entry["speed"] = speed
                effects.append(entry)

    return {
        "schema_version": 1,
        "sku": sku,
        "categories": categories,
        "effects": effects,
    }


def retain_shared_identities(snapshot: dict[str, Any], previous: dict[str, Any]) -> None:
    if previous.get("sku") != snapshot["sku"]:
        return
    originals = {
        (entry["scene_id"], entry["effect_id"]): entry
        for entry in previous.get("effects", [])
        if entry.get("shared_identity")
    }
    defaults: dict[str, Any] = {
        "code": None,
        "param": "",
        "scene_type": None,
        "music_code": 0,
        "variant": "",
        "command_version": 0,
        "speed": None,
        "diy_effect_codes": [],
    }
    for entry in snapshot["effects"]:
        source = originals.get((entry["scene_id"], entry["effect_id"]))
        if source is not None and all(
            source.get(key, default) == entry.get(key, default) for key, default in defaults.items()
        ):
            entry["shared_identity"] = source["shared_identity"]


def render_snapshot(snapshot: dict[str, Any]) -> str:
    fields = []
    for key, value in snapshot.items():
        if key in {"categories", "effects"} and value:
            records = ",\n".join(
                "    " + json.dumps(record, ensure_ascii=False, separators=(",", ":")) for record in value
            )
            rendered = f"[\n{records}\n  ]"
        else:
            rendered = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        fields.append(f"  {json.dumps(key)}: {rendered}")
    return "{\n" + ",\n".join(fields) + "\n}\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skus", nargs="*", default=DEFAULT_SKUS)
    parser.add_argument("--out-dir", type=Path, default=SNAPSHOT_DIR)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Fail instead of overwriting snapshots that differ from the API",
    )
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    stale = False
    for sku in args.skus:
        snapshot = build_snapshot(fetch_library(sku), sku)
        path = args.out_dir / f"{sku}.json"
        if path.exists():
            retain_shared_identities(snapshot, json.loads(path.read_text(encoding="utf-8")))
        rendered = render_snapshot(snapshot)
        if args.check:
            if not path.exists() or path.read_text(encoding="utf-8") != rendered:
                stale = True
                print(f"{path}: stale")
            else:
                print(f"{path}: current")
            continue
        path.write_text(rendered, encoding="utf-8")
        print(f"{path}: wrote {len(snapshot['effects'])} effects")
    if stale:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
