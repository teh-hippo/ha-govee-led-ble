"""Effect Studio storage and WebSocket contracts."""

import copy
import json
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.auth.permissions.const import POLICY_CONTROL
from homeassistant.core import Context
from homeassistant.exceptions import ServiceValidationError, Unauthorized
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.defaults import get_defaults
from custom_components.ha_govee_led_ble.effects.content import PAINTED_KIND, PALETTE_KIND
from custom_components.ha_govee_led_ble.models.vocab import EffectKind, resolve
from custom_components.ha_govee_led_ble.studio import get_studio
from tests.conftest import govee_entry
from tests.fake_lamp import ADDRESS, Domain
from tests.lamps import HRGBIC as MODEL
from tests.lamps import HVIDEO
from tests.studio_client import SESSION, apply_custom_effect, cancel, live, saved, ws

LAMP_SKU = MODEL.sku
ENTITY = f"light.govee_{MODEL.sku.lower()}"
FIXTURES = Path(__file__).parent / "fixtures"
MANIFEST = json.loads(
    (Path(__file__).parents[2] / "custom_components" / "ha_govee_led_ble" / "manifest.json").read_text(encoding="utf-8")
)
STORES = json.loads((FIXTURES / "studio_stores.json").read_text(encoding="utf-8"))
STORES["effect_library@2.4"] = copy.deepcopy(STORES["effect_library@2.1"])
STORES["effect_library@2.3"] = copy.deepcopy(STORES["effect_library@2.1"])
STORES["effect_device_cache@2.1"] = copy.deepcopy(STORES["effect_device_cache@1.2"])
STORES["catalogue_template_defaults@1.1"] = copy.deepcopy(STORES["catalogue_template_defaults@1.0"])
STORES["catalogue_template_defaults@1.1"]["stored"] = copy.deepcopy(STORES["catalogue_template_defaults@1.1"]["loaded"])
assert MODEL.scenes is not None
PAINT = {
    "kind": PAINTED_KIND,
    "effect": "clockwise",
    "speed": 50,
    "brightness": 80,
    "segments": [None] * MODEL.commands.segments,
}
CURRENT = {
    "effect_library": "2.4",
    "effect_device_cache": "2.1",
    "effect_user_state": "2.1",
    "native_scene_defaults": "1.0",
    "catalogue_template_defaults": "1.1",
}
MIGRATED_AT = "2026-12-01T00:00:00+00:00"


class _Clock(datetime):
    @classmethod
    def now(cls, tz: Any = None) -> datetime:  # type: ignore[override]
        return datetime.fromisoformat(MIGRATED_AT)


@pytest.fixture(autouse=True)
def _lamp_in_range(lamp) -> None:
    pass


def _seed(hass_storage: dict[str, Any], case: str) -> str:
    name, version = case.split("@")
    major, minor = map(int, version.split("."))
    key = f"{DOMAIN}.{name}"
    hass_storage[key] = {"version": major, "minor_version": minor, "key": key, "data": STORES[case]["stored"]}
    return key


@pytest.mark.parametrize("case", sorted(STORES))
async def test_every_stored_version_loads(hass, hass_storage, setup_entry, hass_ws_client, case: str) -> None:
    key = _seed(hass_storage, case)
    stored = copy.deepcopy(hass_storage[key])
    with patch("custom_components.ha_govee_led_ble.studio.store.datetime", _Clock):
        await setup_entry(MODEL.sku)

    studio, defaults = get_studio(hass), get_defaults(hass)
    assert studio is not None and defaults is not None
    assert {**studio.docs, **defaults.docs}[key].data == STORES[case]["loaded"]
    if case.endswith(CURRENT[case.split("@", maxsplit=1)[0]]):
        assert hass_storage[key] == stored  # a current document is never rewritten on load
    client = await hass_ws_client(hass)
    listed = await ws(client, "library/list")
    assert listed["success"]
    library = studio.docs[f"{DOMAIN}.effect_library"].data
    assert [item["id"] for item in listed["result"]["items"]] == list(library["items"])


async def test_unreadable_storage_leaves_lights_working(hass, hass_storage, setup_entry, hass_ws_client) -> None:
    key = f"{DOMAIN}.effect_library"
    hass_storage[key] = {"version": 3, "minor_version": 1, "key": key, "data": {"items": {}}}
    entry = await setup_entry(MODEL.sku)

    assert get_studio(hass) is None
    assert get_defaults(hass) is not None  # the lamp's saved defaults are the integration's, not Studio's
    assert hass.states.get(ENTITY) is not None
    assert not hass.services.has_service(DOMAIN, "apply_custom_effect")
    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, ADDRESS), entry.entry_id)
    assert (
        device is not None and device.configuration_url == f"homeassistant://ha-govee-led-ble/editor/{entry.entry_id}"
    )


async def test_migrated_music_default_runs_when_selected(hass, hass_storage, setup_entry, lamp) -> None:
    lamp.power = True
    _seed(hass_storage, "catalogue_template_defaults@1.0")
    stored = hass_storage[f"{DOMAIN}.catalogue_template_defaults"]["data"]
    stored["devices"]["entry-lamp"]["template:music:rhythm"]["model"] = MODEL.sku
    await setup_entry(govee_entry(MODEL.sku, entry_id="entry-lamp"))

    defaults = get_defaults(hass)
    assert defaults is not None
    migrated = defaults.template("entry-lamp", "template:music:rhythm")
    assert migrated is not None and migrated["content"]["kind"] == "music"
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
    assert device["catalogue"]["video"] is None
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
        updated_at=MIGRATED_AT,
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
    await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    paint = {
        "kind": PAINTED_KIND,
        "effect": "clockwise",
        "speed": 50,
        "brightness": 80,
        "segments": [None] * MODEL.commands.segments,
    }

    created = await ws(client, "library/create", name="Sunrise", content=paint)
    assert created["error"]["code"] == "reserved_name"  # a built-in scene name
    created = await ws(client, "library/create", name="Mine", content=paint)
    item = created["result"]["item"]
    assert "model" not in created["result"]["library"]["items"][0]
    assert "native_workflow" not in created["result"]["library"]["items"][0]
    status = await ws(client, "library/name_status", name=" mine ")
    assert status["result"]["status"]["kind"] == "saved"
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
    denied = await ws(client, "library/delete", item_id=item["id"], expected_version=2, expected_updated_at="x")
    assert denied["error"]["code"] in ("unauthorized", "invalid_format")
    assert (await ws(client, "devices"))["result"]["devices"] == []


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
            "segments": [None] * MODEL.commands.segments,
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
    assert studio.compatibility(entry, studio.library.get(item["id"]))["state"] == "compatible"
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

    accepted_preview = await live(client, entry, 1, content, diy_destination_consent=consent)
    assert accepted_preview["success"], accepted_preview
    await hass.async_block_till_done()
    assert lamp.mode is not None
    assert int.from_bytes(lamp.mode[-2:], "little") == consent["destination"]
    await cancel(client, SESSION)
    await hass.async_block_till_done()

    bare = await ws(client, "apply", **apply, diy_code=consent["destination"])
    assert bare["error"]["code"] == "unsupported_model"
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
