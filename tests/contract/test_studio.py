"""Effect Studio storage and WebSocket contracts."""

import copy
import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.auth.permissions.const import POLICY_CONTROL
from homeassistant.core import Context, CoreState
from homeassistant.exceptions import ServiceValidationError, Unauthorized
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.defaults import get_defaults
from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.content import (
    MAX_LIBRARY_ITEMS,
    MAX_SAFE_INTEGER,
    PAINTED_KIND,
    PALETTE_KIND,
    canonical_hash,
)
from custom_components.ha_govee_led_ble.models.vocab import EffectKind, resolve
from custom_components.ha_govee_led_ble.protocol.writers import native_bodies
from custom_components.ha_govee_led_ble.runtime.intents import NativeEffect, frames
from custom_components.ha_govee_led_ble.studio import get_studio
from custom_components.ha_govee_led_ble.studio.panel import async_update_panel
from custom_components.ha_govee_led_ble.studio.projection import video_settings
from tests.conftest import govee_entry
from tests.fake_lamp import ADDRESS, Domain
from tests.lamps import ACCUMULATION, HVIDEO
from tests.lamps import HRGBIC as MODEL
from tests.studio_client import SESSION, apply_custom_effect, cancel, live, saved, ws

LAMP_SKU = MODEL.sku
ENTITY = f"light.govee_{MODEL.sku.lower()}"
FIXTURES = Path(__file__).parent / "fixtures"
MANIFEST = json.loads(
    (Path(__file__).parents[2] / "custom_components" / "ha_govee_led_ble" / "manifest.json").read_text(encoding="utf-8")
)
STORES = json.loads((FIXTURES / "studio_stores.json").read_text(encoding="utf-8"))
assert MODEL.scenes is not None
PAINT = {
    "kind": PAINTED_KIND,
    "effect": "clockwise",
    "speed": 50,
    "brightness": 80,
    "segments": [None] * MODEL.segments,
}
UPDATED_AT = "2026-12-01T00:00:00+00:00"


@pytest.fixture(autouse=True)
def _lamp_in_range(lamp) -> None:
    pass


def _seed(hass_storage: dict[str, Any], case: str) -> str:
    name, version = case.split("@")
    major, minor = map(int, version.split("."))
    key = f"{DOMAIN}.{name}"
    hass_storage[key] = {"version": major, "minor_version": minor, "key": key, "data": copy.deepcopy(STORES[case])}
    return key


@pytest.mark.parametrize("case", sorted(STORES))
async def test_current_store_loads_without_rewriting(
    hass, hass_storage, setup_entry, hass_ws_client, case: str
) -> None:
    key = _seed(hass_storage, case)
    stored = copy.deepcopy(hass_storage[key])
    await setup_entry(MODEL.sku)

    studio, defaults = get_studio(hass), get_defaults(hass)
    assert studio is not None and defaults is not None
    assert ir.async_get(hass).async_get_issue(DOMAIN, "studio_storage") is None
    assert {**studio.docs, **defaults.docs}[key].data == STORES[case]
    assert hass_storage[key] == stored
    client = await hass_ws_client(hass)
    listed = await ws(client, "library/list")
    assert listed["success"]
    library = studio.docs[f"{DOMAIN}.effect_library"].data
    assert [item["id"] for item in listed["result"]["items"]] == list(library["items"])


@pytest.mark.parametrize(("major", "minor"), [(1, 1), (2, 3), (2, 5), (3, 1)])
async def test_unreadable_storage_leaves_lights_working(hass, hass_storage, setup_entry, major, minor) -> None:
    key = f"{DOMAIN}.effect_library"
    hass_storage[key] = {"version": major, "minor_version": minor, "key": key, "data": {"items": {}}}
    stored = copy.deepcopy(hass_storage[key])
    entry = await setup_entry(MODEL.sku)

    assert hass_storage[key] == stored
    assert get_studio(hass) is None
    issue = ir.async_get(hass).async_get_issue(DOMAIN, "studio_storage")
    assert issue is not None and not issue.is_fixable
    assert get_defaults(hass) is not None  # the lamp's saved defaults are the integration's, not Studio's
    assert hass.states.get(ENTITY) is not None
    assert not hass.services.has_service(DOMAIN, "apply_custom_effect")
    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, ADDRESS), entry.entry_id)
    assert (
        device is not None and device.configuration_url == f"homeassistant://ha-govee-led-ble/editor/{entry.entry_id}"
    )


@pytest.mark.parametrize("damage", ["invalid", "identity", "oversized"])
async def test_invalid_library_preserved_for_recovery(hass, hass_storage, setup_entry, damage) -> None:
    key = _seed(hass_storage, "effect_library@2.4")
    items = hass_storage[key]["data"]["items"]
    if damage == "invalid":
        items[next(iter(items))] = {}
    elif damage == "identity":
        items["wrong"] = items.pop(next(iter(items)))
    else:
        items.update({str(i): {} for i in range(MAX_LIBRARY_ITEMS + 1)})
    original = copy.deepcopy(hass_storage[key])
    await setup_entry(MODEL.sku)
    assert get_studio(hass) is None
    assert hass_storage[key] == original
    assert hass.states.get(ENTITY) is not None


async def test_remove_entry_purges_only_its_device_cache(hass, hass_storage, setup_entry, hass_ws_client) -> None:
    key = _seed(hass_storage, "effect_device_cache@2.1")
    devices = hass_storage[key]["data"]["devices"]
    devices["other"] = {"active_effect": None, "config_entry_id": "other"}
    entry = await setup_entry(MODEL.sku, entry_id="entry-lamp")
    client = await hass_ws_client(hass)
    detail = await ws(client, "device", config_entry_id=entry.entry_id)
    assert detail["result"]["device"]["active_state"] == {"active_effect": None}
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert hass_storage[key]["data"]["devices"] == {"other": devices["other"]}


async def test_generation_limit_preserves_library(hass, hass_storage, setup_entry, hass_ws_client) -> None:
    key = _seed(hass_storage, "effect_library@2.4")
    hass_storage[key]["data"]["generation"] = MAX_SAFE_INTEGER
    await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    before = await ws(client, "library/list")
    result = await ws(client, "library/create", name="Mine", content=PAINT)
    assert result["error"]["code"] == "limit_reached"
    assert (await ws(client, "library/list"))["result"] == before["result"]


async def test_panel_recovers_after_missing_bundle(hass, setup_entry) -> None:
    await setup_entry(MODEL.sku)
    panels = hass.data["frontend_panels"]
    with patch.object(Path, "read_bytes", side_effect=FileNotFoundError):
        await async_update_panel(hass, studio=True)
    assert panels["ha-govee-led-ble"].config["_panel_custom"]["module_url"].endswith("/editor.js")
    await async_update_panel(hass, studio=True)
    assert "effect-studio-bootstrap.js?v=" in panels["ha-govee-led-ble"].config["_panel_custom"]["module_url"]
    state = hass.state
    hass.set_state(CoreState.stopping)
    try:
        await async_update_panel(hass, studio=False)
        assert "effect-studio-bootstrap.js?v=" in panels["ha-govee-led-ble"].config["_panel_custom"]["module_url"]
    finally:
        hass.set_state(state)


@pytest.mark.parametrize("damage", [None, "hash", "mode", "backup"])
async def test_master_library_upgrade(hass, hass_storage, setup_entry, damage) -> None:
    key = _seed(hass_storage, "effect_library@2.4")
    backup = f"{key}.pre_rebuild_backup"
    items = hass_storage[key]["data"]["items"].values()
    music = next(item for item in items if item["content"]["kind"] == "music")
    music["content"].update(
        mode="hopping", calm=None, parameters={"background": [1, 35, 69], "relative_brightness": 18}
    )
    music["content_hash"] = canonical_hash(music["content"])
    expected = copy.deepcopy(hass_storage[key])
    music["content"]["parameters"]["background"] = 0x012345
    legacy = json.loads((FIXTURES / "master_diy_kinds.json").read_text(encoding="utf-8"))
    for item in items:
        content = item["content"]
        if content["kind"] in legacy:
            content["kind"] = legacy[content["kind"]]
            item["content_hash"] = canonical_hash(content)
            continue
        if content["kind"] not in {"music", "video"}:
            continue
        content["model"] = MODEL.sku if content["kind"] == "music" else HVIDEO.sku
        content["kind"] += "_profile"
        if damage == "mode":
            content["mode"] = "unknown"
        if damage != "hash":
            item["content_hash"] = canonical_hash(content)
    if damage == "backup":
        hass_storage[backup] = {"key": backup, "version": 1, "minor_version": 1, "data": {"existing": True}}
    original = copy.deepcopy(hass_storage[key])
    await setup_entry(MODEL.sku)
    issue = ir.async_get(hass).async_get_issue(DOMAIN, "studio_storage")
    if damage:
        assert issue is not None
        assert hass_storage[key] == original
        if damage == "backup":
            assert hass_storage[backup]["data"] == {"existing": True}
    else:
        assert issue is None
        assert hass_storage[key] == expected
        assert hass_storage[backup]["data"] == original["data"]


@pytest.mark.parametrize("field", ["config_entry_id", "template_id", "mode", "kind"])
async def test_mismatched_default_is_not_retargeted(hass, hass_storage, setup_entry, field) -> None:
    key = _seed(hass_storage, "catalogue_template_defaults@1.1")
    hass_storage[key]["minor_version"] = 0
    record = hass_storage[key]["data"]["devices"]["entry-lamp"]["template:music:rhythm"]
    record["model"] = MODEL.sku
    record["content"].update(kind="music_profile", model=MODEL.sku)
    if field == "mode":
        record["template_id"] = "template:music:other"
        records = hass_storage[key]["data"]["devices"]["entry-lamp"]
        records[record["template_id"]] = records.pop("template:music:rhythm")
    elif field == "kind":
        record["content"]["kind"] = "unknown"
    else:
        record[field] = "other"
    record["content_hash"] = canonical_hash(record["content"])
    original = copy.deepcopy(hass_storage[key])
    await setup_entry(MODEL.sku)
    assert hass_storage[key] == original
    assert ir.async_get(hass).async_get_issue(DOMAIN, "studio_storage") is not None


@pytest.mark.parametrize("legacy", [False, True])
async def test_saved_music_default_runs_when_selected(hass, hass_storage, setup_entry, lamp, legacy) -> None:
    lamp.power = True
    _seed(hass_storage, "catalogue_template_defaults@1.1")
    stored = hass_storage[f"{DOMAIN}.catalogue_template_defaults"]["data"]
    stored["devices"]["entry-lamp"]["template:music:rhythm"]["model"] = MODEL.sku
    if legacy:
        key = f"{DOMAIN}.catalogue_template_defaults"
        hass_storage[key]["minor_version"] = 0
        old = stored["devices"]["entry-lamp"]["template:music:rhythm"]
        old["content"].update(kind="music_profile", model=MODEL.sku)
        old["content_hash"] = canonical_hash(old["content"])
        original = copy.deepcopy(stored)
    await setup_entry(govee_entry(MODEL.sku, entry_id="entry-lamp"))

    defaults = get_defaults(hass)
    assert defaults is not None
    record = defaults.template("entry-lamp", "template:music:rhythm")
    assert record is not None and record["content"]["kind"] == "music"
    if legacy:
        assert hass_storage[f"{key}.pre_rebuild_backup"]["data"] == original
        assert hass_storage[key]["minor_version"] == 1
    await hass.services.async_call(
        "light", "turn_on", {"entity_id": ENTITY, "effect": "Rhythm [Reactive]"}, blocking=True
    )

    assert lamp.mode is not None


async def test_panel_device_fields_match_the_catalogue(hass, setup_entry, hass_ws_client) -> None:
    entry = await setup_entry(MODEL.sku)
    assert hass.data["frontend_panels"]["ha-govee-led-ble"].config["_panel_custom"]["name"] == "ha-govee-led-ble-editor"
    client = await hass_ws_client(hass)

    devices = await ws(client, "devices")
    assert set(devices["result"]) == {"integration_version", "devices"}
    assert devices["result"]["integration_version"] == MANIFEST["version"]
    assert len(json.dumps(devices)) < 262_144  # the whole device list fits a WebSocket message (#441)
    (device,) = devices["result"]["devices"]
    assert device["config_entry_id"] == entry.entry_id
    assert device["light_entity_id"] == ENTITY
    assert device["model"] == MODEL.sku
    assert not (
        {"diy_selectors", "can_read", "compatibility_revision", "physical_ic_count", "static_composition"}
        & device.keys()
    )
    assert "preview_health" not in device
    assert "sku" not in device["catalogue"]
    assert "music_settings" not in device
    assert "custom_effects" not in device
    assert "physical_ic_capacity" not in device
    assert "profiles" not in device
    assert "readback" not in device
    assert {"workflows", "supports", "apply"} & device["catalogue"].keys() == set()
    assert set(device["catalogue"]) == {
        "custom_kinds",
        "destinations",
        "painted",
        "palette",
        "layered",
        "music",
        "video",
    }
    expected_kinds = [kind.value for kind in EffectKind if kind in entry.runtime_data.resolved.effects]
    assert device["catalogue"]["custom_kinds"] == [*expected_kinds, "static_rgb"]
    assert device["catalogue"]["destinations"] == {}
    assert device["catalogue"]["painted"]["defaults"] == {
        "effect": "clockwise",
        "speed": 50,
        "brightness": 100,
    }
    assert device["catalogue"]["painted"]["count"] == MODEL.lights
    assert device["catalogue"]["palette"]["default_palette"] == [
        [255, 0, 0],
        [255, 127, 0],
        [255, 255, 0],
        [0, 255, 0],
        [0, 0, 255],
        [0, 255, 255],
        [139, 0, 255],
    ]
    assert device["catalogue"]["layered"]["default_layer"] == {
        "area": {"start_tenths": 0, "width_tenths": 10},
        "selection": {"type": 0, "param_1": 0, "param_2": 1},
        "brightness_algorithm": 0,
        "brightness_gradient": False,
        "unknown_type_high": 0,
        "unknown_type_low": 0,
        "brightness_patterns": [
            {
                "brightest_retention": 20,
                "change_speed": 128,
                "darkest_retention": 20,
                "order": 0,
                "scope_high": 255,
                "scope_low": 0,
            }
        ],
        "distribution": {"backwards": False, "method": 1, "unknown_extensions": 0},
        "colour_speed": 128,
        "colour_retention": 20,
        "palette": [[255, 0, 0], [0, 0, 255]],
        "selected_movement": {
            "direction": 0,
            "distance": 1,
            "enabled": False,
            "enter_exit": False,
            "speed": 128,
            "unknown_high": 0,
            "unknown_middle": 0,
        },
        "overall_movement": {
            "direction": 0,
            "distance": 1,
            "enabled": False,
            "enter_exit": False,
            "speed": 128,
            "unknown_high": 0,
            "unknown_middle": 0,
        },
        "priority": 0,
        "excess": "",
    }
    assert device["catalogue"]["music"] is not None
    assert device["catalogue"]["video"] is None and not video_settings(entry.runtime_data.resolved)
    assert "video_control_states" not in device
    assert (device["fw_version"], device["hw_version"]) == ("1.06.10", "1.00.05")
    assert (device["wifi_fw_version"], device["wifi_hw_version"]) == (None, None)
    single = await ws(client, "device", config_entry_id=entry.entry_id)
    assert single["result"] == {"device": device}
    validation = await ws(client, "validate", config_entry_id=entry.entry_id, content=PAINT)
    assert validation["result"]["compatibility"]["state"] == "compatible"
    preset = device["catalogue"]["layered"]["templates"][0]
    assert set(preset) == {"id", "label", "category"}
    assert preset["category"] == "advanced"
    defaults = get_defaults(hass)
    assert defaults is not None
    defaults.docs[f"{DOMAIN}.catalogue_template_defaults"].data["devices"][entry.entry_id] = {
        preset["id"]: {"content": {"kind": "advanced", "layers": []}}
    }
    preset_detail = await ws(client, "template/default/get", config_entry_id=entry.entry_id, template_id=preset["id"])
    assert (preset_detail["result"]["content"]["kind"], preset_detail["result"]["has_default"]) == ("layered", False)
    refused_live = await live(
        client,
        entry,
        1,
        preset_detail["result"]["content"],
        persist_default=True,
        origin_kind="catalogue_template",
        origin_id=preset["id"],
    )
    assert refused_live["error"]["code"] == "invalid_format"
    refused_preset = await ws(
        client,
        "template/default/set",
        config_entry_id=entry.entry_id,
        template_id=preset["id"],
        content=preset_detail["result"]["content"],
        updated_at=UPDATED_AT,
    )
    assert refused_preset["error"]["code"] == "invalid_format"

    assert (await ws(client, "custom/catalogue"))["error"]["code"] in ("unknown_command", "not_found")


async def test_the_scene_list_follows_the_lamps_firmware(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.versions[Domain.firmware] = b"1.06.10"
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)

    result = await ws(client, "scene/catalogue/list", config_entry_id=entry.entry_id)
    listed = {(scene["scene_id"], scene["effect_id"]) for scene in result["result"]["catalogue"]["scenes"]}
    newer = entry.runtime_data.resolved.scenes
    older = resolve(MODEL, "1.05.00", "1.00.05", (10, 1)).scenes
    assert newer is not None and older is not None
    format_one = {
        scene.template
        for scene in newer.by_name.values()
        if scene.template is not None and scene.scene_format == 1 and newer.accepts(scene)
    }

    assert format_one
    assert format_one <= listed
    assert all(scene.scene_format != 1 for scene in older.by_name.values() if older.accepts(scene))
    assert len(listed) > sum(older.accepts(scene) for scene in older.by_name.values())


async def test_library_round_trip_and_permissions(hass, setup_entry, hass_ws_client, hass_admin_user) -> None:
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    paint = {
        "kind": PAINTED_KIND,
        "effect": "clockwise",
        "speed": 50,
        "brightness": 80,
        "segments": [None] * MODEL.segments,
    }

    created = await ws(client, "library/create", name="Sunrise", content=paint)
    assert created["error"]["code"] == "reserved_name"  # a built-in scene name
    created = await ws(client, "library/create", name="Mine", content=paint)
    item = created["result"]["item"]
    assert "model" not in created["result"]["library"]["items"][0]
    assert "native_workflow" not in created["result"]["library"]["items"][0]
    status = await ws(client, "library/name_status", name=" mine ")
    assert status["result"]["status"]["kind"] == "saved"
    duplicate = await ws(client, "library/create", name=" mine ", content=paint)
    assert duplicate["error"]["code"] == "name_conflict"
    stale = {"expected_version": 1, "expected_updated_at": "2020-01-01T00:00:00+00:00"}
    update = {"item_id": item["id"], "name": "Mine", "content": {**paint, "speed": 10}}
    assert (await ws(client, "library/update", **update, **stale))["error"]["code"] == "conflict"
    current = {"expected_version": 1, "expected_updated_at": item["updated_at"]}
    updated = (await ws(client, "library/update", **update, **current))["result"]["item"]
    assert (updated["version"], updated["content"]["speed"]) == (2, 10)
    got = await ws(client, "library/get", item_id=item["id"])
    assert got["result"]["item"] == updated

    navigation = {"section": "custom", "item_id": item["id"]}
    state = await ws(client, "user_state/update", navigation=navigation)
    assert state["result"]["user_state"]["navigation"] == navigation
    assert (await ws(client, "user_state/get"))["result"]["user_state"] == state["result"]["user_state"]

    hass_admin_user.groups = []  # an ordinary user: Studio follows the light entity's policy
    denied = await ws(
        client, "library/delete", item_id=item["id"], expected_version=2, expected_updated_at=updated["updated_at"]
    )
    assert denied["error"]["code"] == "unauthorized"
    assert (await ws(client, "devices"))["result"]["devices"] == []
    assert (await ws(client, "device", config_entry_id=entry.entry_id))["error"]["code"] == "unauthorized"


async def test_library_subscription_tracks_other_editors(hass, setup_entry, hass_ws_client) -> None:
    await setup_entry(MODEL.sku)
    reader, writer = await hass_ws_client(hass), await hass_ws_client(hass)
    subscription = await ws(reader, "library/subscribe")
    assert (await reader.receive_json())["event"] == (await ws(writer, "library/list"))["result"]
    created = await ws(writer, "library/create", name="Mine", content=PAINT)
    event = await reader.receive_json()
    assert event["id"] == subscription["id"]
    assert event["event"] == created["result"]["library"]


async def test_missing_studio_resources(hass, setup_entry, hass_ws_client) -> None:
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    for command, fields in (
        ("library/get", {"item_id": SESSION}),
        ("device", {"config_entry_id": "removed"}),
        ("music/edit_retained", {"config_entry_id": entry.entry_id, "mode": "missing", "parameters": {}}),
        ("template/default/get", {"config_entry_id": entry.entry_id, "template_id": "missing"}),
        ("scene/catalogue/get", {"config_entry_id": entry.entry_id, "scene_id": 999999, "effect_id": 1}),
    ):
        result = await ws(client, command, **fields)
        assert result["error"]["code"] == "not_found", result


async def test_invalid_apply_requests_leave_lamp_untouched(hass, setup_entry, hass_ws_client, lamp) -> None:
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    item = await saved(client, "Mine", PAINT)
    target = {"config_entry_id": entry.entry_id, "updated_at": UPDATED_AT}
    mark = len(lamp.written)
    for fields in (
        {"item_id": item["id"], "content": PAINT},
        {"item_id": item["id"]},
        {"content": PAINT, "expected_version": 1},
        {"content": PAINT, "origin_id": "orphan"},
        {"content": PAINT, "diy_code": True},
        {"content": {"kind": "x" * 100000}},
    ):
        result = await ws(client, "apply", **target, **fields)
        assert result["error"]["code"] == "invalid_format", result
    stale = await ws(client, "apply", **target, item_id=item["id"], expected_version=2)
    assert stale["error"]["code"] == "conflict"
    for fields in ({"scene_id": 1, "content": PAINT}, {"content": PAINT, "speed_index": 1}, {"scene_id": 1}):
        result = await ws(client, "preview/apply", **target, session_id=SESSION, sequence=1, **fields)
        assert result["error"]["code"] == "invalid_format", result
    assert len(lamp.written) == mark


async def test_library_layer_labels_survive_reopen(hass, setup_entry, hass_ws_client) -> None:
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    device = (await ws(client, "device", config_entry_id=entry.entry_id))["result"]["device"]
    preset = device["catalogue"]["layered"]["templates"][0]
    detail = await ws(client, "template/default/get", config_entry_id=entry.entry_id, template_id=preset["id"])
    content = detail["result"]["content"]
    labels = list(range(1, len(content["layers"]) + 1))
    invalid = await ws(client, "library/create", name="Layers", content=content, layer_labels=labels[:-1])
    assert invalid["error"]["code"] == "invalid_format"
    created = await ws(client, "library/create", name="Layers", content=content, layer_labels=labels)
    reopened = await ws(client, "library/get", item_id=created["result"]["item"]["id"])
    assert reopened["result"]["item"]["extensions"][f"{DOMAIN}.editor"]["layer_labels"] == labels


@pytest.mark.parametrize(("kind", "target"), [("source_fade", "whole"), ("section_fade", "top")])
async def test_fade_library_keeps_target_without_destination(hass, setup_entry, hass_ws_client, kind, target) -> None:
    await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    draft: dict[str, Any] = {"kind": kind, "target": target, "speed": 1, "palette": [[1, 2, 3], [4, 5, 6]]}
    item = await saved(client, "My fade", draft)
    edited = {**draft, "speed": 100, "palette": [[7, 8, 9], *draft["palette"]]}
    updated = await ws(
        client,
        "library/update",
        item_id=item["id"],
        name=item["name"],
        content=edited,
        expected_version=item["version"],
        expected_updated_at=item["updated_at"],
    )
    assert updated["success"], updated
    assert (await ws(client, "library/get", item_id=item["id"]))["result"]["item"]["content"] == edited


@pytest.mark.parametrize("variant", [0, 1])
async def test_accumulation_template_library_reload_and_compile(
    hass, hass_storage, setup_entry, hass_ws_client, variant, monkeypatch
) -> None:
    entry = await setup_entry(MODEL.sku)
    monkeypatch.setattr(type(entry.runtime_data), "resolved", property(lambda _: ACCUMULATION))
    monkeypatch.setattr(type(entry.runtime_data.device.identity), "current", property(lambda _: ACCUMULATION))
    client = await hass_ws_client(hass)
    template_id = f"template:native:accumulation:{variant}"
    detail = await ws(client, "template/default/get", config_entry_id=entry.entry_id, template_id=template_id)
    assert detail["success"], detail
    draft = {**detail["result"]["content"], "speed": 54, "direction": 2, "palette": [[1, 2, 3], [4, 5, 6]]}
    assert draft["return_flag"] is bool(variant)
    compatible = await ws(client, "validate", config_entry_id=entry.entry_id, content=draft)
    assert compatible["result"]["compatibility"]["state"] == "compatible", compatible
    created = await ws(client, "library/create", name=f"My accumulation {variant}", content=draft)
    assert created["success"], created
    item = created["result"]["item"]
    edited = {**draft, "speed": 55}
    updated = await ws(
        client,
        "library/update",
        item_id=item["id"],
        name=item["name"],
        content=edited,
        expected_version=item["version"],
        expected_updated_at=item["updated_at"],
    )
    assert updated["success"], updated
    studio = get_studio(hass)
    assert studio is not None
    key = f"{DOMAIN}.effect_library"
    assert hass_storage[key]["data"]["items"][item["id"]]["content"] == edited
    studio.library.document.data = {}
    await studio.library.document.load()
    reloaded = await ws(client, "library/get", item_id=item["id"])
    assert reloaded["success"], reloaded
    assert reloaded["result"]["item"]["content"] == edited
    intent = compile_content(ACCUMULATION, reloaded["result"]["item"]["content"]).intent
    assert isinstance(intent, NativeEffect)
    assert native_bodies.encode(intent.body) == bytes([0x22, 55, 2, variant, 2, 1, 2, 3, 4, 5, 6])
    assert frames(ACCUMULATION, intent)[-1].hex() == "33050afe000000000000000000000000000000c2"


async def test_apply_custom_effect_requires_primary_light_control(
    hass, setup_entry, hass_ws_client, hass_admin_user
) -> None:
    await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    item = await saved(
        client,
        "Mine",
        {
            "kind": PAINTED_KIND,
            "effect": "clockwise",
            "speed": 50,
            "brightness": 80,
            "segments": [None] * MODEL.segments,
        },
    )
    hass_admin_user.groups = []
    context = Context(user_id=hass_admin_user.id)

    with pytest.raises(Unauthorized) as denied:
        await hass.services.async_call(
            DOMAIN,
            "apply_custom_effect",
            {"entity_id": ENTITY, "effect_id": item["id"]},
            context=context,
            blocking=True,
            return_response=True,
        )

    assert denied.value.entity_id == ENTITY
    assert denied.value.permission == POLICY_CONTROL


@pytest.mark.parametrize("lamp", [HVIDEO.sku], indirect=True)
async def test_resolved_diy_destination_consent_uses_the_device_route(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    entry = await setup_entry(HVIDEO.sku)
    assert entry.runtime_data.resolved.effects[EffectKind.PALETTE].destination_range == (1, 240)
    client = await hass_ws_client(hass)
    item = await saved(
        client,
        "Blue fade",
        {"kind": PALETTE_KIND, "family": 0, "variant": 0, "speed": 50, "palette": [[0, 0, 255]]},
    )
    consent = {
        "config_entry_id": entry.entry_id,
        "destination": 24,
        "minimum": 1,
        "maximum": 240,
        "overwrite_confirmed": True,
    }
    apply = {
        "config_entry_id": entry.entry_id,
        "item_id": item["id"],
        "expected_version": 1,
        "updated_at": item["updated_at"],
    }
    content = item["content"]
    studio = get_studio(hass)
    assert studio is not None
    assert studio.saved.compatibility(entry, studio.library.get(item["id"]))["state"] == "compatible"
    assert "Blue fade" not in hass.states.get(f"light.govee_{HVIDEO.sku.lower()}").attributes["effect_list"]

    with pytest.raises(ServiceValidationError):
        await apply_custom_effect(hass, f"light.govee_{HVIDEO.sku.lower()}", effect_id=item["id"], diy_code=24)
    assert (
        await apply_custom_effect(
            hass,
            f"light.govee_{HVIDEO.sku.lower()}",
            effect_id=item["id"],
            diy_destination=24,
            overwrite_confirmed=True,
        )
    )["phase"] == "confirmed"
    mark = len(lamp.written)
    bare_preview = await live(client, entry, 1, content, diy_code=consent["destination"])
    assert bare_preview["error"]["code"] == "unsupported_model"
    rejected_preview = await live(
        client,
        entry,
        1,
        content,
        diy_destination_consent={**consent, "maximum": 239},
    )
    assert rejected_preview["error"]["code"] == "unsupported_model"
    assert not [frame for frame in lamp.written[mark:] if frame[0] != 0xEE]

    preview_consent = {**consent, "destination": 25}
    accepted_preview = await live(client, entry, 1, content, diy_destination_consent=preview_consent)
    assert accepted_preview["success"], accepted_preview
    await hass.async_block_till_done()
    assert lamp.mode is not None
    assert int.from_bytes(lamp.mode[-2:], "little") == preview_consent["destination"]
    assert_custom_playback(hass, lamp)
    session = studio.live.sessions[SESSION]
    assert session.status is not None and not session.status["can_cancel"]
    mark = len(lamp.written)
    assert [device["outcome"] for device in await cancel(client, SESSION)] == ["not_restorable"]
    await hass.async_block_till_done()
    assert not [frame for frame in lamp.written[mark:] if frame[0] != 0xEE]
    assert int.from_bytes(lamp.mode[-2:], "little") == preview_consent["destination"]

    bare = await ws(client, "apply", **apply, diy_code=consent["destination"])
    assert bare["error"]["code"] == "unsupported_model"
    conflict = await ws(client, "apply", **apply, diy_code=25, diy_destination_consent=consent)
    assert conflict["error"]["code"] == "unsupported_model"
    rejected = await ws(
        client,
        "apply",
        **apply,
        diy_destination_consent={**consent, "maximum": 239},
    )
    assert rejected["error"]["code"] == "unsupported_model"

    accepted = await ws(client, "apply", **apply, diy_destination_consent=consent)
    assert accepted["success"], accepted
    assert accepted["result"]["deployment"]["phase"] == "confirmed"
    assert_custom_playback(hass, lamp)
    await _check_scene_and_video_defaults(client, entry, item)


def assert_custom_playback(hass, lamp) -> None:
    preview = hass.states.get(f"light.govee_{HVIDEO.sku.lower()}")
    assert preview.attributes["effect"] == "Custom"
    assert preview.attributes["brightness"] == round(lamp.brightness * 255 / 100)


async def _check_scene_and_video_defaults(client, entry, item) -> None:
    catalogue = await ws(client, "scene/catalogue/list", config_entry_id=entry.entry_id)
    scene = catalogue["result"]["catalogue"]["scenes"][0]
    detail = await ws(
        client,
        "scene/catalogue/get",
        config_entry_id=entry.entry_id,
        scene_id=scene["scene_id"],
        effect_id=scene["effect_id"],
    )
    scene_apply = await ws(
        client,
        "apply",
        config_entry_id=entry.entry_id,
        name="Scene",
        content=detail["result"]["content"],
        updated_at=item["updated_at"],
    )
    assert scene_apply["success"], scene_apply

    template = "template:video:movie"
    profile = await ws(client, "template/default/get", config_entry_id=entry.entry_id, template_id=template)
    unsupported = {**profile["result"]["content"], "hdmi_input": 1}
    refused = await ws(
        client,
        "template/default/set",
        config_entry_id=entry.entry_id,
        template_id=template,
        content=unsupported,
        updated_at=item["updated_at"],
    )
    assert refused["error"]["code"] == "invalid_format"
    own = {**profile["result"]["content"], "saturation": 40}
    stored = await ws(
        client,
        "template/default/set",
        config_entry_id=entry.entry_id,
        template_id=template,
        content=own,
        updated_at=item["updated_at"],
    )
    assert (stored["result"]["has_default"], stored["result"]["content"]) == (True, own)
    got = await ws(client, "template/default/get", config_entry_id=entry.entry_id, template_id=template)
    assert got["result"] == stored["result"]


async def test_disabled_studio_option_drops_the_deep_link(hass, setup_entry) -> None:
    entry = await setup_entry(MODEL.sku, options={"register_effect_studio": False})
    assert "ha-govee-led-ble" not in hass.data.get("frontend_panels", {})
    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, ADDRESS), entry.entry_id)
    assert device is not None and device.configuration_url is None
    assert er.async_get(hass).async_get_entity_id("light", DOMAIN, "aabbccddeeff") is not None


async def test_panel_follows_the_studio_option(hass, setup_entry) -> None:
    entry = await setup_entry(MODEL.sku, options={"register_effect_studio": False})
    for registered in (True, False):
        form = await hass.config_entries.options.async_init(entry.entry_id)
        values = {str(key): key.default() for key in form["data_schema"].schema}
        await hass.config_entries.options.async_configure(
            form["flow_id"], values | {"register_effect_studio": registered}
        )
        await hass.async_block_till_done()
        assert ("ha-govee-led-ble" in hass.data.get("frontend_panels", {})) is registered
        device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, ADDRESS), entry.entry_id)
        assert device is not None and (device.configuration_url is not None) is registered
