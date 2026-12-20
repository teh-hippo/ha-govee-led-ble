"""Generation inputs independent of the previous snapshot."""

from __future__ import annotations

import base64
from typing import Any

from custom_components.ha_govee_led_ble.models.catalogue import SceneType, speed_pages
from custom_components.ha_govee_led_ble.protocol.writers.effect_bodies import layered_scene

EXCLUDED = {"H1A42": {(13256, 41587), (13257, 41584)}}
RASTER_FAMILIES = ([764], [770])
EMBEDDED_DEFAULTS = {"H6076", "H61E5", "H617A"}
RENAMED = {("H6179", SceneType.PLAIN, 8): "Blinking"}  # the name the original controller already shows
SHARED_CANDLELIGHT = {("H617A", 1042, 1104), ("H6199", 153, 135)}
METADATA_DEFAULTS = {("H617A", 1026, 1088)}  # Glacier rewrites its embedded movement fields.


def annotations_for(sku: str, scene_id: int, effect_id: int) -> dict[str, int | str]:
    fields: dict[str, int | str] = {"music_code": 0} if sku == "H6199" else {}
    if (sku, scene_id, effect_id) in SHARED_CANDLELIGHT:
        fields["shared_identity"] = "native:candlelight"
    return fields


def normalise(sku: str, categories: list[dict[str, Any]], effects: list[dict[str, Any]]) -> None:
    for effect in effects:
        if (sku, effect["scene_type"], effect["code"]) in RENAMED:
            effect["name"] = RENAMED[sku, effect["scene_type"], effect["code"]]
    excluded = EXCLUDED.get(sku, set())
    effects[:] = [e for e in effects if (e["scene_id"], e["effect_id"]) not in excluded]
    for effect in effects:
        if effect["scene_type"] == SceneType.NATIVE and effect.get("diy_effect_codes") in RASTER_FAMILIES:
            body = base64.b64decode(effect["param"], validate=True)
            if not body.startswith(b"\x50") or len(body) < 4 or int.from_bytes(body[1:3], "little") != len(body) - 3:
                raise ValueError(f"{effect['name']}: invalid raster catalogue envelope")
            effect["param"] = base64.b64encode(body[1:]).decode()
            if effect.get("command_version") == 1:
                del effect["command_version"]
        if (sku, effect["scene_id"], effect["effect_id"]) in METADATA_DEFAULTS:
            continue
        if sku in EMBEDDED_DEFAULTS and effect["scene_type"] == SceneType.LAYERED and "speed" in effect:
            speed = effect["speed"]
            pages = speed_pages(speed)
            param = base64.b64decode(effect["param"], validate=True)
            if layered_scene(param, pages, None) != layered_scene(param, pages, speed["default_index"]):
                del effect["speed"]
