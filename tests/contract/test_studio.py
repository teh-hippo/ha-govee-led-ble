"""Effect Studio contracts the unchanged panel relies on.

fixtures/studio_stores.json holds store documents of every readable version and what the previous release
loaded them as. fixtures/h617a_studio.json holds the previous release's H617A device fields and scene lists.
"""

import copy
import json
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.models.h617a import MODEL
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import apply_rules
from custom_components.ha_govee_led_ble.studio import get_studio
from custom_components.ha_govee_led_ble.studio.contracts import LEGACY_CATALOGUE_SKU
from tests.fake_lamp import ADDRESS, SEGMENTS

FIXTURES = Path(__file__).parent / "fixtures"
STORES = json.loads((FIXTURES / "studio_stores.json").read_text(encoding="utf-8"))
GOLDEN = json.loads((FIXTURES / "h617a_studio.json").read_text(encoding="utf-8"))
PAINT = {"kind": "h617a_painted", "effect": "clockwise", "speed": 50, "brightness": 80, "segments": [None] * SEGMENTS}
CURRENT = {
    "effect_library": "2.4",
    "effect_deployments": "2.0",
    "effect_device_cache": "2.1",
    "effect_user_state": "2.1",
    "native_scene_defaults": "1.0",
    "catalogue_template_defaults": "1.0",
    "active_effect_workspaces": "1.0",
}
MIGRATED_AT = "2026-12-01T00:00:00+00:00"


class _Clock(datetime):
    @classmethod
    def now(cls, tz: Any = None) -> datetime:  # type: ignore[override]
        return datetime.fromisoformat(MIGRATED_AT)


def _seed(hass_storage: dict[str, Any], case: str) -> str:
    name, version = case.split("@")
    major, minor = map(int, version.split("."))
    key = f"{DOMAIN}.{name}"
    hass_storage[key] = {"version": major, "minor_version": minor, "key": key, "data": STORES[case]["stored"]}
    return key


async def _ws(hass: Any, client: Any, command: str, **fields: Any) -> Any:
    await client.send_json_auto_id({"type": f"{DOMAIN}/editor/{command}", **fields})
    return await client.receive_json()


@pytest.mark.parametrize("case", sorted(STORES))
async def test_every_stored_version_loads(hass, hass_storage, setup_entry, hass_ws_client, case: str) -> None:
    key = _seed(hass_storage, case)
    stored = copy.deepcopy(hass_storage[key])
    with patch("custom_components.ha_govee_led_ble.studio.store.datetime", _Clock):
        await setup_entry()

    studio = get_studio(hass)
    assert studio is not None
    assert studio.docs[key].data == STORES[case]["loaded"]
    if case.endswith(CURRENT[case.split("@", maxsplit=1)[0]]):
        assert hass_storage[key] == stored  # a current document is never rewritten on load
    client = await hass_ws_client(hass)
    listed = await _ws(hass, client, "library/list")
    assert listed["success"]
    library = studio.docs[f"{DOMAIN}.effect_library"].data
    assert [item["id"] for item in listed["result"]["items"]] == list(library["items"])


async def test_unreadable_storage_leaves_lights_working(hass, hass_storage, setup_entry, hass_ws_client) -> None:
    key = f"{DOMAIN}.effect_library"
    hass_storage[key] = {"version": 3, "minor_version": 1, "key": key, "data": {"items": {}}}
    entry = await setup_entry()

    assert get_studio(hass) is None
    assert hass.states.get("light.govee_h617a") is not None
    assert not hass.services.has_service(DOMAIN, "apply_custom_effect")
    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, ADDRESS), entry.entry_id)
    assert (
        device is not None and device.configuration_url == f"homeassistant://ha-govee-led-ble/editor/{entry.entry_id}"
    )


async def test_panel_device_fields_and_scene_list_match_the_previous_release(hass, setup_entry, hass_ws_client) -> None:
    entry = await setup_entry()
    assert hass.data["frontend_panels"]["ha-govee-led-ble"].config["_panel_custom"]["name"] == "ha-govee-led-ble-editor"
    client = await hass_ws_client(hass)

    info = await _ws(hass, client, "info")
    assert (info["result"]["api_version"], info["result"]["compiler_version"]) == (26, 13)
    devices = await _ws(hass, client, "devices")
    assert len(json.dumps(devices)) < 262_144  # the whole device list fits a WebSocket message (#441)
    (device,) = devices["result"]["devices"]
    expected = {**GOLDEN["device"], "config_entry_id": entry.entry_id, "light_entity_id": "light.govee_h617a"}
    assert {k: device[k] for k in expected} == expected
    assert device["music_settings"] == device["catalogue"]["music_settings"]
    assert (device["fw_version"], device["hw_version"]) == ("1.06.10", "1.00.05")

    catalogue = await _ws(hass, client, "custom/catalogue")
    models = catalogue["result"]["catalogue"]["models"]
    assert (set(models), models["H617A"]) == (set(MODELS), device["catalogue"])
    legacy = models[LEGACY_CATALOGUE_SKU]  # the panel refuses a top level that is not this model's catalogue
    assert {key: catalogue["result"]["catalogue"][key] for key in legacy} == legacy
    scenes = await _ws(hass, client, "scene/catalogue/list", config_entry_id=entry.entry_id)
    # Golden keys keep the previous release's labels: "modern" is the fake lamp's identity, "pending" scene format 0.
    assert scenes["result"]["catalogue"] == GOLDEN["scenes"]["modern"]
    with patch.object(type(entry.runtime_data), "resolved", apply_rules(MODEL, "1.05.00", "1.00.05")):
        scenes = await _ws(hass, client, "scene/catalogue/list", config_entry_id=entry.entry_id)
    assert scenes["result"]["catalogue"] == GOLDEN["scenes"]["pending"]


async def test_library_round_trip_and_permissions(hass, setup_entry, hass_ws_client, hass_admin_user) -> None:
    await setup_entry()
    client = await hass_ws_client(hass)
    paint = {
        "kind": "h617a_painted",
        "effect": "clockwise",
        "speed": 50,
        "brightness": 80,
        "segments": [None] * SEGMENTS,
    }

    created = await _ws(hass, client, "library/create", name="Sunrise", content=paint)
    assert created["error"]["code"] == "reserved_name"  # a built-in scene name
    created = await _ws(hass, client, "library/create", name="Mine", content=paint)
    item = created["result"]["item"]
    assert created["result"]["library"]["items"][0]["model"] == "H617A"
    status = await _ws(hass, client, "library/name_status", name=" mine ")
    assert status["result"]["status"]["kind"] == "saved"
    stale = {"expected_version": 1, "expected_updated_at": "2020-01-01T00:00:00+00:00"}
    update = {"item_id": item["id"], "name": "Mine", "content": {**paint, "speed": 10}}
    assert (await _ws(hass, client, "library/update", **update, **stale))["error"]["code"] == "conflict"
    current = {"expected_version": 1, "expected_updated_at": item["updated_at"]}
    updated = (await _ws(hass, client, "library/update", **update, **current))["result"]["item"]
    assert (updated["version"], updated["content"]["speed"]) == (2, 10)
    got = await _ws(hass, client, "library/get", item_id=item["id"])
    assert got["result"]["item"] == updated

    navigation = {"section": "custom", "item_id": item["id"]}
    state = await _ws(hass, client, "user_state/update", navigation=navigation)
    assert state["result"]["user_state"]["navigation"] == navigation
    assert (await _ws(hass, client, "user_state/get"))["result"]["user_state"] == state["result"]["user_state"]

    hass_admin_user.groups = []  # an ordinary user: Studio follows the light entity's policy
    denied = await _ws(hass, client, "library/delete", item_id=item["id"], expected_version=2, expected_updated_at="x")
    assert denied["error"]["code"] in ("unauthorized", "invalid_format")
    assert (await _ws(hass, client, "devices"))["result"]["devices"] == []


async def test_disabled_studio_option_drops_the_deep_link(hass, setup_entry) -> None:
    entry = await setup_entry(options={"register_effect_studio": False})
    assert "ha-govee-led-ble" not in hass.data.get("frontend_panels", {})
    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, ADDRESS), entry.entry_id)
    assert device is not None and device.configuration_url is None
    assert er.async_get(hass).async_get_entity_id("light", DOMAIN, "aabbccddeeff") is not None


async def test_compatibility_is_compiled_once_per_library_change(hass, setup_entry, hass_ws_client) -> None:
    entry = await setup_entry()
    client = await hass_ws_client(hass)
    paint = {
        "kind": "h617a_painted",
        "effect": "clockwise",
        "speed": 50,
        "brightness": 80,
        "segments": [None] * SEGMENTS,
    }
    first = (await _ws(hass, client, "library/create", name="One", content=paint))["result"]["item"]

    with patch("custom_components.ha_govee_led_ble.studio.compile_content") as compile_content:
        for _ in range(3):
            device = (await _ws(hass, client, "device", config_entry_id=entry.entry_id))["result"]["device"]
        assert set(device["effect_compatibilities"]) == {first["id"]}
        assert compile_content.call_count <= 1  # three payloads, at most one compile

        second = (await _ws(hass, client, "library/create", name="Two", content=paint))["result"]["item"]
        device = (await _ws(hass, client, "device", config_entry_id=entry.entry_id))["result"]["device"]
    assert set(device["effect_compatibilities"]) == {first["id"], second["id"]}
