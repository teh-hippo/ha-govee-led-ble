"""Fetch a model's scene catalogue from the vendor's per-SKU catalogue download."""

from __future__ import annotations

import base64
import json
import urllib.parse
import urllib.request
from typing import Any, cast

from custom_components.ha_govee_led_ble.models.catalogue import SceneType
from custom_components.ha_govee_led_ble.protocol.frame import parse
from custom_components.ha_govee_led_ble.protocol.writers.effect_bodies import EffectBodies

API_URL = "https://app2.govee.com/appsku/v1/light-effect-libraries"
APP_VERSION = "9999999"
TIMEOUT_SECONDS = 30
OVERRIDE_FIELDS = frozenset({"shared_identity", "music_code"})
CURATION_FIELDS = ("speed", "excluded")
_PAGE_FIELDS = (("moveIn", "move_in"), ("moveAll", "move_all"), ("color", "colour_speed"))
_RIPPLE_FIELDS = (("shuiBoWenLiudongSpeed", "ripple_move"), ("shuiBoWenColorSpeed", "ripple_colour"))


def fetch_raw(sku: str) -> dict[str, Any]:
    request = urllib.request.Request(f"{API_URL}?sku={urllib.parse.quote(sku)}", headers={"AppVersion": APP_VERSION})  # noqa: S310
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310
        return cast(dict[str, Any], json.load(response))


def _resolved_effect(effect: dict[str, Any], sku: str) -> dict[str, Any]:
    special = next((s for s in effect.get("specialEffect") or [] if sku in (s.get("supportSku") or [])), None)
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


def _native_speed(config: dict[str, Any], label: str) -> dict[str, Any] | None:
    if "speeds" not in config:
        return None  # per-layer overlay speeds have no catalogue speed control
    rows = config["speeds"]
    default = int(config["defSpeedIndex"])
    if not isinstance(rows, list) or not rows or any(not isinstance(row, list) or not row for row in rows):
        raise ValueError(f"{label}: native speed needs non-empty option rows")
    if not 0 <= default < len(rows):
        raise ValueError(f"{label}: default speed outside the option rows")
    if all(isinstance(layer, dict) for row in rows for layer in row):
        return {
            "default_index": default,
            "projector_speeds": [
                [
                    {"aurora": [int(v) for v in layer["auroraSpeeds"]], "stars": [int(v) for v in layer["laserSpeeds"]]}
                    for layer in row
                ]
                for row in rows
            ],
        }
    return {"default_index": default, "layer_speeds": [[int(value) for value in row] for row in rows]}


def _matrix_speed(config: dict[str, Any], label: str) -> dict[str, Any] | None:
    if config.get("speedType") != 2:
        return None  # option rows alone are not a matrix speed control
    settings = config["speed"]
    low, high = settings["range"]
    roles = {role: value for value, role in settings["speeds"]}
    default = roles.get(1, 0)
    if default <= 0:
        default = roles.get(2)
    if not all(type(n) is int for n in (low, high, default)) or not 0 <= low <= default <= high <= 255:
        raise ValueError(f"{label}: invalid matrix speed range or default")
    return {"minimum": low, "maximum": high, "default": default}


def _layered_speed(
    config: list[dict[str, Any]], param: str, label: str, *, compose: bool, inherited: bool
) -> dict[str, Any] | None:
    data_bytes = base64.b64decode(param, validate=True)
    ripple = compose and data_bytes.startswith(b"\x51")
    fields = (*_PAGE_FIELDS, *_RIPPLE_FIELDS) if ripple else _PAGE_FIELDS
    entries = [entry for entry in config if any(entry.get(key) for key, _ in (*fields, ("bright", "")))]
    if not entries:
        return None
    defaults = {int(entry["defaultIndex"]) for entry in entries}
    if len(defaults) != 1:
        raise ValueError(f"{label}: inconsistent default speed positions")
    default = defaults.pop()
    if ripple:
        root = parse(EffectBodies.RippleCatalogue, data_bytes).side.body
    else:
        root = (
            parse(EffectBodies.ComposeScene, data_bytes).body
            if compose
            else parse(EffectBodies.LayeredEffect, data_bytes)
        )
    records = root.records
    # Shorter layered variants can inherit speed pages for absent trailing layers.
    if inherited and not compose and any(0 <= int(entry["page"]) < len(records) for entry in entries):
        entries = [entry for entry in entries if int(entry["page"]) < len(records)]
    pages = []
    counts: set[int] = set()
    for entry in entries:
        page = int(entry["page"])
        if not 0 <= page < len(records):
            return None  # a page beyond the scene's layers cannot be applied; the scene keeps its built-in speed
        brightness: list[dict[str, Any]] = [
            {"block": int(item["brightPage"]), "values": [int(value) for value in item["brightValue"]]}
            for item in entry.get("bright", [])
        ]
        if any(not 0 <= int(item["block"]) < len(records[page].body.brightness_blocks) for item in brightness):
            raise ValueError(f"{label}: speed brightness block outside layer {page}")
        data: dict[str, Any] = {"page": page}
        for source, target in fields:
            if values := entry.get(source):
                data[target] = [int(value) for value in values]
        if brightness:
            data["brightness"] = brightness
        counts.update(
            len(values)
            for values in (*(data.get(target, []) for _, target in fields), *(b["values"] for b in brightness))
            if values
        )
        pages.append(data)
    if len(counts) != 1 or not 0 <= default < min(counts):
        raise ValueError(f"{label}: speed options are inconsistent or exclude the default")
    return {"default_index": default, "pages": pages}


def _speed(effect: dict[str, Any], scene_type: int, label: str, *, inherited: bool) -> dict[str, Any] | None:
    if not effect.get("speedInfo", {}).get("supSpeed"):
        return None
    config = json.loads(effect["speedInfo"].get("config") or "[]")
    if scene_type == SceneType.NATIVE and isinstance(config, dict):
        if effect.get("diyEffectCode") == [693]:
            return _matrix_speed(config, label)
        return _native_speed(config, label)
    if scene_type in {SceneType.LAYERED, SceneType.COMPOSE} and isinstance(config, list):
        return _layered_speed(
            config, str(effect["scenceParam"]), label, compose=scene_type == SceneType.COMPOSE, inherited=inherited
        )
    raise ValueError(f"{label}: speed config does not suit scene type {scene_type}")


def build_catalogue(raw: dict[str, Any], sku: str) -> dict[str, Any]:
    if raw.get("status") != 200:
        raise ValueError(f"{sku}: download refused, status={raw.get('status')} message={raw.get('message')!r}")
    categories: list[dict[str, Any]] = []
    effects: list[dict[str, Any]] = []
    identities: set[tuple[int, int]] = set()
    for category in raw.get("data", {}).get("categories", []):
        category_id = int(category["categoryId"])
        categories.append({"id": category_id, "name": str(category["categoryName"])})
        for scene in category.get("scenes", []):
            scene_id, name = int(scene["sceneId"]), str(scene["sceneName"])
            variants = scene.get("lightEffects", [])
            for index, source in enumerate(variants):
                effect = _resolved_effect(source, sku)
                effect_id = int(effect["scenceParamId"])
                if (scene_id, effect_id) in identities:
                    raise ValueError(f"{sku}: duplicate scene identity {(scene_id, effect_id)}")
                identities.add((scene_id, effect_id))
                scene_type = int(effect.get("sceneType", scene.get("sceneType", 2)))
                SceneType(scene_type)
                variant = str(effect.get("scenceName") or "") or (f"#{index}" if len(variants) > 1 else "")
                entry: dict[str, Any] = {
                    "category_id": category_id,
                    "scene_id": scene_id,
                    "effect_id": effect_id,
                    "name": name,
                    "code": int(effect["sceneCode"]),
                    "scene_type": scene_type,
                }
                if command_version := int(effect.get("cmdVersion") or 0):
                    entry["command_version"] = command_version
                if variant:
                    entry["variant"] = variant
                if param := str(effect.get("scenceParam") or ""):
                    entry["param"] = param
                if codes := effect.get("diyEffectCode"):
                    entry["diy_effect_codes"] = [int(code) for code in codes]
                if speed := _speed(
                    effect,
                    scene_type,
                    f"{name}-{variant}" if variant else name,
                    inherited=param != source.get("scenceParam"),
                ):
                    entry["speed"] = speed
                effects.append(entry)
    if not effects:
        raise ValueError(f"{sku}: the download holds no scenes")
    return {"schema_version": 1, "sku": sku, "categories": categories, "effects": effects}


def _identity(effect: dict[str, Any]) -> tuple[int, int]:
    return effect["scene_id"], effect["effect_id"]


def curate(catalogue: dict[str, Any], previous: dict[str, Any]) -> dict[str, Any]:
    """Apply the committed file's curation: excluded scene identities and, with `"speed": false`, no speed options."""
    excluded = {(scene_id, effect_id) for scene_id, effect_id in previous.get("excluded", [])}
    effects = [effect for effect in catalogue["effects"] if _identity(effect) not in excluded]
    if previous.get("speed") is False:
        effects = [{key: value for key, value in effect.items() if key != "speed"} for effect in effects]
    curation = {key: previous[key] for key in CURATION_FIELDS if key in previous}
    return {
        "schema_version": catalogue["schema_version"],
        "sku": catalogue["sku"],
        **curation,
        "categories": catalogue["categories"],
        "effects": effects,
    }


def removed_identities(catalogue: dict[str, Any], previous: dict[str, Any]) -> list[tuple[int, int]]:
    kept = {_identity(effect) for effect in catalogue["effects"]}
    return sorted({_identity(effect) for effect in previous.get("effects", [])} - kept)


def retain_overrides(catalogue: dict[str, Any], previous: dict[str, Any]) -> list[tuple[int, int]]:
    """Carry hand-set fields onto unchanged entries; return the identities of held entries whose content changed."""
    if previous.get("sku") != catalogue["sku"]:
        return []
    now = {_identity(effect): effect for effect in catalogue["effects"]}
    unsafe = []
    for old in previous.get("effects", []):
        held = {key: old[key] for key in OVERRIDE_FIELDS if key in old}
        if not held or (effect := now.get(_identity(old))) is None:
            continue
        if {key: value for key, value in old.items() if key not in OVERRIDE_FIELDS} == effect:
            effect.clear()
            effect.update(old)
        else:
            unsafe.append(_identity(old))
    return sorted(unsafe)


def render(catalogue: dict[str, Any]) -> str:
    def dump(value: Any) -> str:
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))

    fields = []
    for key, value in catalogue.items():
        if key in {"categories", "effects"} and value:
            rendered = "[\n" + ",\n".join(f"    {dump(record)}" for record in value) + "\n  ]"
        else:
            rendered = dump(value)
        fields.append(f"  {json.dumps(key)}: {rendered}")
    return "{\n" + ",\n".join(fields) + "\n}\n"
