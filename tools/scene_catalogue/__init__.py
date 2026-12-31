"""Fetch a model's scene catalogue from the vendor's per-SKU catalogue download."""

from __future__ import annotations

import base64
import json
import urllib.parse
import urllib.request
from collections import Counter
from typing import Any, cast

from custom_components.ha_govee_led_ble.models.catalogue import SceneType
from custom_components.ha_govee_led_ble.protocol.frame import parse
from custom_components.ha_govee_led_ble.protocol.writers.effect_bodies import EffectBodies

from .rules import annotations_for, normalise

_SINGLE_SPEED_FAMILIES = frozenset({891, 894, 895})  # their speed lists hold one number for each option
API_URL = "https://app2.govee.com/appsku/v1/light-effect-libraries"
APP_VERSION = "9999999"
TIMEOUT_SECONDS = 30
OVERRIDE_FIELDS = frozenset({"shared_identity", "music_code"})
# The painted scene's layer groups, in the order its body holds them.
_PAINTED_GROUPS = ("backgroud", "overly", "foregroud")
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
    elif not special.get("scenceParam") and effect.get("scenceParamId", 0) > 0:
        resolved["sceneType"] = SceneType.PLAIN
    return resolved


def _native_speed(config: dict[str, Any], label: str) -> dict[str, Any]:
    rows = config["speeds"]
    default = int(config["defSpeedIndex"])
    if not isinstance(rows, list) or not rows or any(not isinstance(row, list) or not row for row in rows):
        raise ValueError(f"{label}: native speed needs non-empty option rows")
    if not 0 <= default < len(rows):
        raise ValueError(f"{label}: default speed outside the option rows")
    if all(isinstance(layer, dict) for row in rows for layer in row):
        if any(len(layer["auroraSpeeds"]) != 3 or len(layer["laserSpeeds"]) != 2 for row in rows for layer in row):
            raise ValueError(f"{label}: invalid projector speed layer")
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
    return _ranged_speed(low, high, default, label)


def _sprite_speed(config: dict[str, Any], label: str) -> dict[str, Any] | None:
    if (settings := config.get("speed")) is None:
        return None  # a direction choice alone is not a speed control
    low, high = settings["speedRange"]
    return _ranged_speed(low, high, settings["defSpeed"], label)


def _painted_speed(config: dict[str, Any], label: str) -> dict[str, Any] | None:
    # A layer flagged 1 or 2 follows the chosen speed, in proportion to its own value.
    layers = [
        [group, int(layer["layerIndex"]), int(layer["speedValue"])]
        for group, name in enumerate(_PAINTED_GROUPS)
        for layer in config.get(name) or []
        if layer.get("layerFlag") in (1, 2)
    ]
    if not layers:
        return None
    low, high, default = (config[key] for key in ("minSpeedValue", "maxSpeedValue", "currentSpeedValue"))
    return {**_ranged_speed(low, high, default, label), "layers": layers}


def _ranged_speed(low: int, high: int, default: int, label: str) -> dict[str, int]:
    if not all(type(n) is int for n in (low, high, default)) or not 0 <= low <= default <= high <= 255:
        raise ValueError(f"{label}: invalid scene speed range or default")
    return {"minimum": low, "maximum": high, "default": default}


def _layered_speed(config: list[dict[str, Any]], param: str, label: str, *, compose: bool) -> dict[str, Any] | None:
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
    # A page beyond the scene's layers has nothing to adjust; the remaining pages still apply.
    entries = [entry for entry in entries if 0 <= int(entry["page"]) < len(records)]
    if not entries:
        return None
    pages = []
    counts: set[int] = set()
    for entry in entries:
        page = int(entry["page"])
        # The nth entry sets the nth block, whatever block number the entry names.
        blocks = len(records[page].body.brightness_blocks)
        brightness: list[dict[str, Any]] = [
            {"block": block, "values": [int(value) for value in item["brightValue"]]}
            for block, item in enumerate(entry.get("bright", [])[:blocks])
        ]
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


def _speed_info(effect: dict[str, Any], sku: str) -> dict[str, Any]:
    specials = [s for s in effect.get("specialEffect") or [] if sku in (s.get("supportSku") or [])]
    override = (specials[-1].get("speedInfo") or {}) if specials else {}
    return override if override.get("config") else effect.get("speedInfo") or {}


def _speed(effect: dict[str, Any], speed_info: dict[str, Any], scene_type: int, label: str) -> dict[str, Any] | None:
    if not speed_info.get("supSpeed"):
        return None
    config = json.loads(speed_info.get("config") or "[]")
    if scene_type == SceneType.NATIVE and isinstance(config, dict):
        if effect.get("diyEffectCode") == [764]:
            return _sprite_speed(config, label)
        if effect.get("diyEffectCode") == [770]:
            return _painted_speed(config, label)
        if effect.get("diyEffectCode") == [712] and "speeds" not in config and config.get("defSpeedIndex") == -1:
            return None
        if effect.get("diyEffectCode") == [693]:
            return _matrix_speed(config, label)
        if effect.get("diyEffectCode") == [892] and config == {"speeds": [{"speeds": [], "defIndex": 0}]}:
            return None
        codes = effect.get("diyEffectCode") or []
        if len(codes) == 1 and codes[0] in _SINGLE_SPEED_FAMILIES:
            values = config["speeds"]
            if not isinstance(values, list) or not all(type(value) is int and 0 <= value <= 0xFF for value in values):
                raise ValueError(f"{label}: invalid scene speeds")
            config = {**config, "speeds": [[value] for value in values]}
        return _native_speed(config, label)
    if scene_type in {SceneType.LAYERED, SceneType.COMPOSE} and isinstance(config, list):
        return _layered_speed(config, str(effect["scenceParam"]), label, compose=scene_type == SceneType.COMPOSE)
    raise ValueError(f"{label}: speed config does not suit scene type {scene_type}")


def _directions(effect: dict[str, Any], speed_info: dict[str, Any]) -> list[int]:
    """The directions a drawn scene offers; its body already holds the default."""
    if effect.get("diyEffectCode") != [764]:
        return []
    config = json.loads(speed_info.get("config") or "{}")
    return [int(code) for code in (config.get("direction") or {}).get("supportDirections", ())]


def name_scenes(categories: list[dict[str, Any]], effects: list[dict[str, Any]]) -> None:
    """Give each scene the one name it is listed by; a name several share gains its category, then its ids."""
    for effect in effects:
        if variant := effect.pop("effect_name", ""):
            effect["name"] = f"{effect['name']}-{variant}"
    keys = [" ".join(effect["name"].split()).casefold() for effect in effects]
    named = Counter(keys)
    in_category = Counter((key, effect["category_id"]) for key, effect in zip(keys, effects, strict=True))
    called = {category["id"]: category["name"] for category in categories}
    for key, effect in zip(keys, effects, strict=True):
        if named[key] > 1:
            qualifier = called[effect["category_id"]]
            if in_category[key, effect["category_id"]] > 1:
                qualifier = f"{qualifier}, {effect['scene_id']}:{effect['effect_id']}"
            effect["name"] = f"{effect['name']} [{qualifier}]"


def build_catalogue(raw: dict[str, Any], sku: str) -> dict[str, Any]:
    if raw.get("status") != 200:
        raise ValueError(f"{sku}: download refused, status={raw.get('status')} message={raw.get('message')!r}")
    categories: list[dict[str, Any]] = []
    effects: list[dict[str, Any]] = []
    identities: set[tuple[int, int]] = set()
    data = raw["data"]
    speeds_offered = data["supportSpeed"] > 0  # whether the lamp's page has a speed control at all
    for category in data.get("categories", []):
        category_id = int(category["categoryId"])
        categories.append({"id": category_id, "name": str(category["categoryName"])})
        for scene in category.get("scenes", []):
            scene_id, name = int(scene["sceneId"]), str(scene["sceneName"])
            light_effects = scene.get("lightEffects", [])
            for index, source in enumerate(light_effects):
                effect = _resolved_effect(source, sku)
                effect_id = int(effect["scenceParamId"])
                if (scene_id, effect_id) in identities:
                    raise ValueError(f"{sku}: duplicate scene identity {(scene_id, effect_id)}")
                identities.add((scene_id, effect_id))
                scene_type = int(effect.get("sceneType", scene.get("sceneType", 2)))
                SceneType(scene_type)
                effect_name = str(effect.get("scenceName") or "") or (f"#{index}" if len(light_effects) > 1 else "")
                entry: dict[str, Any] = {
                    "category_id": category_id,
                    "scene_id": scene_id,
                    "effect_id": effect_id,
                    "name": name,
                    "code": int(effect["sceneCode"]),
                    "scene_type": scene_type,
                }
                entry.update(annotations_for(sku, scene_id, effect_id))
                if command_version := int(effect.get("cmdVersion") or 0):
                    entry["command_version"] = command_version
                if effect_name:
                    entry["effect_name"] = effect_name
                if scene_type != SceneType.PLAIN:
                    if param := str(effect.get("scenceParam") or ""):
                        entry["param"] = param
                    if codes := effect.get("diyEffectCode"):
                        entry["diy_effect_codes"] = [int(code) for code in codes]
                    # Only a scene's first effect is confirmed to offer a speed or direction.
                    if (
                        speeds_offered
                        and index == 0
                        and (
                            speed := _speed(
                                effect,
                                _speed_info(source, sku),
                                scene_type,
                                f"{name}-{effect_name}" if effect_name else name,
                            )
                        )
                    ):
                        entry["speed"] = speed
                    if index == 0 and (directions := _directions(effect, _speed_info(source, sku))):
                        entry["directions"] = directions
                effects.append(entry)
    normalise(sku, categories, effects)
    name_scenes(categories, effects)
    if not effects:
        raise ValueError(f"{sku}: the download holds no scenes")
    return {"schema_version": 1, "sku": sku, "categories": categories, "effects": effects}


def _identity(effect: dict[str, Any]) -> tuple[int, int]:
    return effect["scene_id"], effect["effect_id"]


def removed_identities(catalogue: dict[str, Any], previous: dict[str, Any]) -> list[tuple[int, int]]:
    kept = {_identity(effect) for effect in catalogue["effects"]}
    return sorted({_identity(effect) for effect in previous.get("effects", [])} - kept)


def changed_overrides(catalogue: dict[str, Any], previous: dict[str, Any]) -> list[tuple[int, int]]:
    """Held entries that differ in more than their name, which depends on the scenes beside them."""
    if previous.get("sku") != catalogue["sku"]:
        return []
    now = {_identity(effect): effect for effect in catalogue["effects"]}
    return sorted(
        _identity(old)
        for old in previous.get("effects", [])
        if OVERRIDE_FIELDS.intersection(old)
        and _identity(old) in now
        and old | {"name": ""} != now[_identity(old)] | {"name": ""}
    )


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
