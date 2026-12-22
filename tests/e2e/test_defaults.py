"""A lamp's saved defaults: a named effect runs as the user saved it, from the light and from Cancel alike."""

import asyncio
from dataclasses import replace
from typing import Any

import pytest

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.defaults import Defaults, catalogue_template, get_defaults
from custom_components.ha_govee_led_ble.effects.content import PAINTED_KIND, EffectError
from custom_components.ha_govee_led_ble.effects.scenes import catalogue_content
from custom_components.ha_govee_led_ble.models.vocab import outcomes
from custom_components.ha_govee_led_ble.protocol.writers import effect_bodies
from custom_components.ha_govee_led_ble.runtime.intents import Brightness, Scene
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
    "segments": [None] * MODEL.segments,
}


def _store(key: str, minor: int, entry_id: str, records: dict[str, Any]) -> dict[str, Any]:
    return {"version": 1, "minor_version": minor, "key": f"{DOMAIN}.{key}", "data": {"devices": {entry_id: records}}}


async def _with_defaults(hass, hass_storage, setup_entry):
    """Forest saved with Aurora's body at another speed, and Energetic saved at another sensitivity."""
    entry = govee_entry(MODEL.sku)
    entry.add_to_hass(hass)
    assert FOREST.template is not None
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
        "native_scene_defaults", 0, entry.entry_id, {f"{scene_id}:{effect_id}": scene}
    )
    hass_storage[f"{DOMAIN}.catalogue_template_defaults"] = _store(
        "catalogue_template_defaults", 1, entry.entry_id, {"template:music:energetic": music}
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


async def test_newer_saved_defaults_are_preserved_while_catalogue_playback_stays_available(
    hass, hass_storage, setup_entry, lamp
) -> None:
    key = "catalogue_template_defaults"
    record = _store(key, 99, "future", {"unrecognised": {}})
    hass_storage[f"{DOMAIN}.{key}"] = record.copy()
    await setup_entry(MODEL.sku)
    assert get_defaults(hass) is None
    mark = len(lamp.written)
    await call(hass, ENTITY, effect="Music: Energetic")
    assert writes(lamp, mark)[-1] == "3305130563"
    assert hass_storage[f"{DOMAIN}.{key}"] == record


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


async def test_invalid_defaults_leave_the_previous_lamp_selection_intact(hass) -> None:
    defaults = Defaults(hass)
    await defaults.load()
    model = next(m for m in outcomes(MODEL) if m.scenes and m.scenes.accepts(FOREST))
    ids = FOREST.template
    assert ids is not None
    content = {**catalogue_content(model, FOREST), "speed_index": SAVED_SPEED}
    assert await defaults.set_scene("desk", model, *ids, content, UPDATED_AT)
    for target, pair, edit in (
        (model, ids, {"speed_index": FOREST.speed_options}),
        (model, (0, 0), {}),
        (replace(model, scenes=None), ids, {}),
    ):
        with pytest.raises(EffectError):
            await defaults.set_scene("desk", target, *pair, {**content, **edit}, UPDATED_AT)
    assert defaults.saved_scene("desk", "forest", FOREST, 0) == Scene("forest", 0, FOREST.param)
    assert defaults.saved("desk", model, Brightness(50)) is None
    await defaults.forget_entry("desk")
    assert defaults.saved_scene("desk", "forest", FOREST) is None


async def test_default_limits_apply_per_lamp_without_losing_previous_edits(hass, monkeypatch) -> None:
    monkeypatch.setattr("custom_components.ha_govee_led_ble.defaults.MAX_TEMPLATES_PER_LAMP", 1)
    defaults = Defaults(hass)
    await defaults.load()
    model = next(m for m in outcomes(MODEL) if m.scenes and m.scenes.accepts(FOREST) and m.scenes.accepts(AURORA))
    assert FOREST.template is not None and AURORA.template is not None
    music = {**catalogue_template(model, ENERGETIC), "sensitivity": 40}
    for lamp in ("desk", "hall"):
        assert await defaults.set_template(lamp, model, ENERGETIC, music, UPDATED_AT)
        assert await defaults.set_scene(
            lamp, model, *FOREST.template, catalogue_content(model, FOREST, speed=2), UPDATED_AT
        )
    other = "template:music:rhythm"
    with pytest.raises(EffectError, match="template defaults"):
        await defaults.set_template(
            "desk", model, other, {**catalogue_template(model, other), "sensitivity": 30}, UPDATED_AT
        )
    with pytest.raises(EffectError, match="scene defaults"):
        await defaults.set_scene("desk", model, *AURORA.template, catalogue_content(model, AURORA, speed=1), UPDATED_AT)
    kept = defaults.template("desk", ENERGETIC)
    assert kept is not None and kept["content"] == music
    assert defaults.template("desk", other) is None
    assert defaults.saved_scene("desk", "forest", FOREST) == Scene("forest", 2, FOREST.param)


def test_obsolete_template_ids_do_not_silently_select_another_effect(hass) -> None:
    model = next(iter(outcomes(MODEL)))
    for identifier in ("missing", "99999"):
        with pytest.raises(KeyError, match="no editable template"):
            catalogue_template(model, f"template:native-diy:{identifier}")
    with pytest.raises(EffectError, match="not a version"):
        Defaults(hass).check_template(model, ENERGETIC, {"kind": "music", "mode": "rolling"})


async def test_a_template_default_is_saved_and_reset_but_not_persisted_by_live(
    hass, hass_ws_client, setup_entry, lamp
) -> None:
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

    origin = {"origin_kind": "catalogue_template", "origin_id": ENERGETIC}
    assert (await live(client, entry, 1, own, **origin))["success"]
    await hass.async_block_till_done(wait_background_tasks=True)
    assert (await ws(client, "template/default/get", **target))["result"]["has_default"] is False
    await cancel(client)


async def test_forgetting_a_lamp_removes_a_default_still_being_saved(hass) -> None:
    defaults = Defaults(hass)
    await defaults.load()

    async def slow_save(_data):
        await asyncio.sleep(0)

    for document in defaults.docs.values():
        document.store.async_save = slow_save  # type: ignore[method-assign]
    model = next(m for m in outcomes(MODEL) if m.scenes and m.scenes.accepts(FOREST))
    assert FOREST.template is not None
    content = {**catalogue_content(model, FOREST), "speed_index": SAVED_SPEED}

    await asyncio.gather(
        defaults.set_scene("desk", model, *FOREST.template, content, UPDATED_AT), defaults.forget_entry("desk")
    )

    assert defaults.saved_scene("desk", "forest", FOREST) is None
