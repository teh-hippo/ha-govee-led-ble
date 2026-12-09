"""A lamp's saved defaults: a named effect runs as the user saved it, from the light and from Cancel alike."""

from typing import Any

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.effects.content import PAINTED_KIND
from custom_components.ha_govee_led_ble.models.vocab import outcomes
from custom_components.ha_govee_led_ble.protocol.writers import effect_bodies
from tests.conftest import call, govee_entry
from tests.e2e.test_light import ENTITY, writes
from tests.lamps import HRGBIC as MODEL
from tests.studio_client import cancel, live, ws

LAMP_SKU = MODEL.sku
SCENES = next(outcome.scenes for outcome in reversed(outcomes(MODEL)) if outcome.scenes).by_name
FOREST, AURORA = SCENES["forest"], SCENES["aurora"]
SAVED_SPEED = 2
SAVED_SENSITIVITY = 40
UPDATED_AT = "2026-12-01T00:00:00+00:00"
PAINT = {
    "kind": PAINTED_KIND,
    "effect": "clockwise",
    "speed": 50,
    "brightness": 80,
    "segments": [None] * MODEL.commands.segments,
}


def _store(key: str, entry_id: str, records: dict[str, Any]) -> dict[str, Any]:
    return {"version": 1, "minor_version": 0, "key": f"{DOMAIN}.{key}", "data": {"devices": {entry_id: records}}}


async def _with_defaults(hass, hass_storage, setup_entry):
    """Forest saved with Aurora's body at another speed, and Energetic saved at another sensitivity."""
    entry = govee_entry(MODEL.sku)
    entry.add_to_hass(hass)
    scene_id, effect_id = FOREST.template
    scene = {
        "config_entry_id": entry.entry_id,
        "scene_id": scene_id,
        "effect_id": effect_id,
        "updated_at": "2026-12-01T00:00:00+00:00",
        "canonical_body": AURORA.param.hex(),
        "content_hash": "0" * 64,
        "speed_index": SAVED_SPEED,
    }
    music = {
        "config_entry_id": entry.entry_id,
        "model": MODEL.sku,
        "template_id": "template:music:energetic",
        "updated_at": "2026-12-01T00:00:00+00:00",
        "content": {
            "kind": "music",
            "mode": "energetic",
            "sensitivity": SAVED_SENSITIVITY,
            "colour": None,
            "calm": None,
            "parameters": {},
        },
        "content_hash": "0" * 64,
    }
    hass_storage[f"{DOMAIN}.native_scene_defaults"] = _store(
        "native_scene_defaults", entry.entry_id, {f"{scene_id}:{effect_id}": scene}
    )
    hass_storage[f"{DOMAIN}.catalogue_template_defaults"] = _store(
        "catalogue_template_defaults", entry.entry_id, {"template:music:energetic": music}
    )
    return await setup_entry(entry)


def _saved_forest() -> list[str]:
    return [frame.hex()[:10] for frame in effect_bodies.layered_scene(AURORA.param, FOREST.speed_pages, SAVED_SPEED)]


async def test_a_named_effect_runs_as_saved(hass, hass_storage, setup_entry, lamp) -> None:
    lamp.power = True
    await _with_defaults(hass, hass_storage, setup_entry)

    mark = len(lamp.written)
    await call(hass, ENTITY, effect="Forest")
    assert writes(lamp, mark)[:-1] == _saved_forest()

    mark = len(lamp.written)
    await call(hass, ENTITY, effect="Music: Energetic")
    assert writes(lamp, mark)[-1] == f"33051305{SAVED_SENSITIVITY:02x}"


async def test_cancel_resumes_the_scene_as_saved(hass, hass_storage, hass_ws_client, setup_entry, lamp) -> None:
    lamp.power = True
    entry = await _with_defaults(hass, hass_storage, setup_entry)
    await call(hass, ENTITY, effect="Forest")
    client = await hass_ws_client(hass)
    assert (await live(client, entry, 1, PAINT))["success"]

    mark = len(lamp.written)
    assert [device["outcome"] for device in await cancel(client)] == ["restored"]
    assert writes(lamp, mark)[:-1] == _saved_forest()


ENERGETIC = "template:music:energetic"


async def test_a_template_default_is_saved_reset_and_saved_from_live(hass, hass_ws_client, setup_entry, lamp) -> None:
    lamp.power = True
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    target = {"config_entry_id": entry.entry_id, "template_id": ENERGETIC}
    catalogue = (await ws(client, "template/default/get", **target))["result"]
    assert catalogue["has_default"] is False and catalogue["content"] == catalogue["catalogue_content"]
    own = {**catalogue["content"], "sensitivity": SAVED_SENSITIVITY}

    saved = await ws(client, "template/default/set", **target, content=own, updated_at=UPDATED_AT)
    assert (saved["result"]["has_default"], saved["result"]["content"]) == (True, own)
    mark = len(lamp.written)
    await call(hass, ENTITY, effect="Music: Energetic")
    assert writes(lamp, mark)[-1] == f"33051305{SAVED_SENSITIVITY:02x}"

    same = await ws(client, "template/default/set", **target, content=catalogue["content"], updated_at=UPDATED_AT)
    assert same["result"]["has_default"] is False  # the catalogue's own version keeps nothing
    await ws(client, "template/default/set", **target, content=own, updated_at=UPDATED_AT)
    reset = await ws(client, "template/default/set", **target, content=catalogue["content"], updated_at=UPDATED_AT)
    assert reset["result"]["has_default"] is False

    origin = {"origin_kind": "catalogue_template", "origin_id": ENERGETIC, "persist_default": True}
    assert (await live(client, entry, 1, own, **origin))["success"]
    await hass.async_block_till_done(wait_background_tasks=True)
    assert (await ws(client, "template/default/get", **target))["result"]["has_default"] is True
    await cancel(client)
