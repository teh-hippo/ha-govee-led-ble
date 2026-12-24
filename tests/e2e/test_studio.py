"""Effect Studio through a synthetic segmented lamp: Apply, apply_custom_effect, and Live."""

import asyncio
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util.dt import utcnow
from pytest_homeassistant.common import async_fire_time_changed

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.defaults import DATA_KEY
from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.content import PAINTED_KIND, PALETTE_KIND
from custom_components.ha_govee_led_ble.effects.templates import layered_template, music_template
from custom_components.ha_govee_led_ble.models import catalogue
from custom_components.ha_govee_led_ble.models.product import Product
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.transport import QUERY_PREFIX, REPORT_PREFIX
from custom_components.ha_govee_led_ble.runtime.exchange import UnansweredError
from custom_components.ha_govee_led_ble.studio import get_studio
from tests.fake_lamp import WHITE, Domain, Speaks, frame, lamp_for
from tests.lamps.editors import COMPACT, COUNTED, SIZED_PALETTE, STANDARD
from tests.lamps.editors import STUDIO as MODEL
from tests.studio_client import SESSION, apply_custom_effect, live, saved, ws

LAMP_SKU = MODEL.sku
ENTITY = f"light.govee_{MODEL.sku.lower()}"
BRIGHTNESS_REPORT = 0x20

PAINT = {
    "kind": PAINTED_KIND,
    "effect": "clockwise",
    "speed": 50,
    "brightness": 80,
    "segments": [[255, 0, 0]] * 3 + [None] * 12,
}
FADE = {"kind": PALETTE_KIND, "family": 0, "variant": 0, "speed": 50, "palette": [[0, 0, 255]]}
SIZED_DRAFT = {
    "kind": "sized_palette",
    "family": 0,
    "variant": 4,
    "speed": 75,
    "palette": [[1, 2, 3], [4, 5, 6]],
    "direction": "down",
}


@pytest.fixture(autouse=True)
def studio_product(monkeypatch) -> None:
    monkeypatch.setitem(MODELS, MODEL.sku, MODEL)


def editor_lamp(product: Product) -> Speaks:
    with patch.dict(MODELS, {product.sku: product}):
        return lamp_for(product.sku)


async def compact_live_status(hass, session_id: str = SESSION) -> dict[str, Any]:
    studio = get_studio(hass)
    assert studio is not None
    session = studio.live.sessions[session_id]
    assert session.task is not None
    await session.task
    assert session.status is not None
    return session.status


@pytest.mark.parametrize("lamp", ["H600A", "H600B", "H601C"], indirect=True)
async def test_bulb_breathe_saved_in_both_editors(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    sku = lamp.speaks.model.sku
    await setup_entry(sku)
    client = await hass_ws_client(hass)
    catalogue = (await ws(client, "devices"))["result"]["devices"][0]["catalogue"]
    assert {effect["family"] for effect in catalogue["palette"]["effects"]} == {0, 1, 2, 5}
    breathe = {"family": 5, "variant": 0}
    for choice in ({"kind": PALETTE_KIND, **breathe}, {"kind": "palette_combined", "effects": [breathe]}):
        item = await saved(client, choice["kind"], {**choice, "speed": 50, "palette": [[0, 0, 255]]})
        record = await apply_custom_effect(hass, f"light.govee_{sku.lower()}", effect=item["name"])
        assert (record["item_id"], record["phase"]) == (item["id"], "confirmed")


async def test_apply_custom_effect_uploads_activates_and_confirms(hass, setup_entry, lamp, hass_ws_client) -> None:
    await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    item = await saved(client, "Red chase", PAINT)

    mark = len(lamp.written)
    record = await apply_custom_effect(hass, ENTITY, effect="red chase")

    sent = [frame.hex() for frame in lamp.written[mark:] if frame[0] != QUERY_PREFIX]
    assert sent[0].startswith("a3000102030932500000000103ff0000000102")  # one group: segments 0-2 in red
    assert sent[-1].startswith("33050a2003")  # the painted DIY code, 800
    assert lamp.mode == bytes.fromhex("0a2003")
    assert (record["phase"], record["verification_confidence"]) == ("confirmed", "activation_match")
    assert (record["item_id"], record["diy_code"], record["source_kind"]) == (item["id"], 800, "saved_effect")
    assert set(record) == {
        *("operation_id", "config_entry_id", "diy_code", "content_kind", "target_mode", "target_effect", "phase"),
        *("updated_at", "item_id", "item_version", "source_kind", "selector_label", "source_origin_kind"),
        *("source_origin_id", "source_content_hash", "error_code", "progress_current", "progress_total"),
        *("verification_confidence", "evidence_codes"),
    }
    devices = await ws(client, "devices")
    active = devices["result"]["devices"][0]["active_state"]
    assert active["active_effect"]["content_hash"] == record["source_content_hash"]
    assert set(active) == {"mode", "diy_code", "active_effect"}


@pytest.mark.parametrize("lamp", [editor_lamp(SIZED_PALETTE)], indirect=True)
async def test_sized_palette_studio_saves_previews_and_applies(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    catalogue = (await ws(client, "devices"))["result"]["devices"][0]["catalogue"]
    assert catalogue["sized_palette"]["variants"][4] == {
        "family": 0,
        "variant": 4,
        "label": "Marquee",
        "palette_min": 2,
        "directions": ["up", "down"],
    }
    item = await saved(client, "Sweep draft", SIZED_DRAFT)
    assert item["content"] == SIZED_DRAFT
    mark = len(lamp.written)
    assert (await live(client, entry, 1, SIZED_DRAFT))["success"]
    assert (await compact_live_status(hass))["phase"] == "confirmed"
    expected = [
        frame(bytes.fromhex("a3000102580a00040e4b02010203040506")),
        frame(0xA3, 0xFF),
        frame(0x33, 5, 0x0A, 0xFE, 0),
    ]
    assert [packet for packet in lamp.written[mark:] if packet[0] != QUERY_PREFIX] == expected
    mark = len(lamp.written)
    record = await apply_custom_effect(hass, ENTITY, effect="sweep draft")
    assert (record["item_id"], record["diy_code"], record["phase"]) == (item["id"], 254, "confirmed")
    assert [packet for packet in lamp.written[mark:] if packet[0] != QUERY_PREFIX] == expected


async def test_sized_palette_not_offered_or_sent_by_an_unsupported_lamp(
    hass, setup_entry, lamp, hass_ws_client
) -> None:
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    catalogue = (await ws(client, "devices"))["result"]["devices"][0]["catalogue"]
    assert "sized_palette" not in catalogue["custom_kinds"] and "sized_palette" not in catalogue
    item = await saved(client, "Sweep draft", SIZED_DRAFT)
    mark = len(lamp.written)
    result = await ws(
        client,
        "apply",
        config_entry_id=entry.entry_id,
        item_id=item["id"],
        expected_version=item["version"],
        updated_at=item["updated_at"],
    )
    assert result["error"]["code"] == "unsupported_model"
    assert not [packet for packet in lamp.written[mark:] if packet[0] != QUERY_PREFIX]


async def test_layered_snapshot_reports_custom_across_reload(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    lamp.mode = bytes.fromhex("04f501")
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    model = entry.runtime_data.resolved
    preset = model.layered_presets[0]
    attrs = hass.states.get(ENTITY).attributes
    assert (attrs["effect"], attrs["color_mode"], attrs["unknown_scene_code"]) == ("off", "unknown", preset.preset_id)
    reply = await ws(
        client,
        "apply",
        config_entry_id=entry.entry_id,
        name=preset.name,
        content=layered_template(model, preset.preset_id),
        origin_kind="catalogue_template",
        origin_id=f"template:native-diy:{preset.preset_id}",
        updated_at="2026-12-01T00:00:00Z",
    )
    assert reply["result"]["deployment"]["phase"] == "confirmed"
    assert entry.runtime_data.device.state.reported("mode") == ("scene", preset.preset_id)
    for reload_entry in (False, True):
        if reload_entry:
            assert await hass.config_entries.async_reload(entry.entry_id)
            await hass.async_block_till_done()
        attrs = hass.states.get(ENTITY).attributes
        assert (attrs["effect"], attrs["color_mode"]) == ("Custom", "brightness")
        assert "Custom" in attrs["effect_list"] and preset.name not in attrs["effect_list"]
        assert "unknown_scene_code" not in attrs
    await hass.services.async_call("light", "turn_on", {"entity_id": ENTITY, "effect": "Custom"}, blocking=True)
    assert hass.states.get(ENTITY).attributes["effect"] == "Custom"


async def test_saved_layered_reconnect_keeps_brightness_not_name(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power, lamp.brightness = True, 20
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    model = entry.runtime_data.resolved
    item = await saved(client, "My Meteor", layered_template(model, model.layered_presets[0].preset_id))
    await apply_custom_effect(hass, ENTITY, effect_id=item["id"])
    assert hass.states.get(ENTITY).attributes["effect"] == "My Meteor"

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    attrs = hass.states.get(ENTITY).attributes
    assert (attrs["effect"], attrs["color_mode"], attrs["brightness"]) == ("Custom", "brightness", 51)
    assert "unknown_scene_code" not in attrs


@pytest.mark.parametrize("lamp", [MODEL.sku, "H617A"], indirect=True)
async def test_a_saved_effect_is_listed_and_selected_from_the_light(
    hass, setup_entry, lamp, hass_ws_client, quick_reads
) -> None:
    sku = lamp.speaks.model.sku
    entity = f"light.govee_{sku.lower()}"
    lamp.power = True
    entry = await setup_entry(sku)
    client = await hass_ws_client(hass)
    before = len(lamp.written)
    await saved(client, "Red chase", PAINT)
    assert not [packet for packet in lamp.written[before:] if packet[0] != QUERY_PREFIX]
    assert "Red chase" in hass.states.get(entity).attributes["effect_list"]

    async def select() -> None:
        await hass.services.async_call("light", "turn_on", {"entity_id": entity, "effect": "red chase"}, blocking=True)

    await select()
    active = (await ws(client, "devices"))["result"]["devices"][0]["active_state"]
    assert active["active_effect"]["confidence"] == "activation_match"
    mode = b"\x0a" + active["diy_code"].to_bytes(2, "little")
    start = frame(b"\x33\x05" + mode)
    assert [packet for packet in lamp.written[before:] if packet[0] != QUERY_PREFIX] == [
        frame(bytes.fromhex("a3000102030932500000000103ff0000000102")),
        frame(0xA3, 0xFF),
        start,
    ]
    assert lamp.mode == mode
    assert hass.states.get(entity).attributes["effect"] == "Red chase"

    lamp.clients[-1].lost(lamp.clients[-1])
    await entry.runtime_data.async_refresh()
    assert lamp.mode == mode
    assert hass.states.get(entity).attributes["effect"] != "Red chase"
    active = (await ws(client, "devices"))["result"]["devices"][0]["active_state"]
    assert active["active_effect"]["confidence"] == "unknown"

    lamp.drop[Domain.colour_mode] = 99
    before = len(lamp.written)
    await select()
    assert lamp.written[before:].count(start) == 1
    assert hass.states.get(entity).attributes["effect"] != "Red chase"

    lamp.drop.clear()
    lamp.uploads = "refused"
    before = len(lamp.written)
    with pytest.raises(HomeAssistantError):
        await select()
    assert frame(0xA3, 0xFF) in lamp.written[before:]
    assert start not in lamp.written[before:]


@pytest.mark.parametrize("delete", [False, True])
async def test_saved_selection_survives_library_changes_during_power_on(
    hass, setup_entry, lamp, hass_ws_client, delete
) -> None:
    lamp.power = False
    await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    item = await saved(client, "Red chase", PAINT)
    lamp.write_started, lamp.write_gate = asyncio.Event(), asyncio.Event()
    request = hass.async_create_task(
        hass.services.async_call("light", "turn_on", {"entity_id": ENTITY, "effect": "Red chase"}, blocking=True)
    )
    try:
        await asyncio.wait_for(lamp.write_started.wait(), 1)
        fields = {} if delete else {"name": "Blue chase", "content": {**PAINT, "segments": [[0, 0, 255]] * 15}}
        result = await ws(
            client,
            "library/delete" if delete else "library/update",
            item_id=item["id"],
            expected_version=item["version"],
            expected_updated_at=item["updated_at"],
            **fields,
        )
        assert result["success"]
    finally:
        lamp.write_gate.set()
        await request

    assert any(packet.hex().startswith("a3000102030932500000000103ff0000000102") for packet in lamp.written)
    assert lamp.mode == bytes.fromhex("0a2003")
    active = (await ws(client, "devices"))["result"]["devices"][0]["active_state"]["active_effect"]
    assert (active["item_id"], active["item_version"], active["content_hash"]) == (
        item["id"],
        item["version"],
        item["content_hash"],
    )
    assert hass.states.get(ENTITY).attributes["effect"] != "Blue chase"


@pytest.mark.parametrize("lamp", ["H617A"], indirect=True)
async def test_fallback_colour_cannot_confirm_a_static_snapshot(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    entry = await setup_entry("H617A")
    client = await hass_ws_client(hass)
    reply = await ws(
        client,
        "apply",
        config_entry_id=entry.entry_id,
        name="Static corner",
        content={"kind": "static_rgb", "segments": [[255, 0, 0]] + [None] * 14, "rgb_scale": 100},
        updated_at="2026-12-01T00:00:00Z",
    )
    assert reply["result"]["deployment"]["phase"] == "confirmed"
    assert hass.states.get("light.govee_h617a").attributes["effect"] == "Custom"
    device = entry.runtime_data.device
    before = device.static_snapshot()
    assert before is not None
    for kelvin in (0, 4000):
        lamp.clients[-1].notify(frame(0xAA, 5, 0x0B, 1, kelvin.to_bytes(2)))
        assert hass.states.get("light.govee_h617a").attributes["effect"] == "off"
        assert device.static_snapshot() == before


async def test_static_rgb_remains_named_then_clears_on_an_explicit_colour(
    hass, setup_entry, lamp, hass_ws_client
) -> None:
    lamp.power = True
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    content = {"kind": "static_rgb", "segments": [[255, 0, 0]] + [None] * 14, "rgb_scale": 100}
    item = await saved(client, "Static corner", content)

    await apply_custom_effect(hass, ENTITY, effect_id=item["id"])
    assert hass.states.get(ENTITY).attributes["effect"] == "Static corner"

    lamp.segments[0] = (lamp.segments[0][0], (0, 255, 0))
    lamp.clients[-1].lost(lamp.clients[-1])
    await entry.runtime_data.async_refresh()
    assert hass.states.get(ENTITY).attributes["effect"] == "off"

    await apply_custom_effect(hass, ENTITY, effect_id=item["id"])
    await hass.services.async_call("light", "turn_on", {"entity_id": ENTITY, "rgb_color": (0, 0, 255)}, blocking=True)
    assert hass.states.get(ENTITY).attributes["effect"] == "off"

    await apply_custom_effect(hass, ENTITY, effect_id=item["id"])
    await hass.services.async_call(
        DOMAIN,
        "paint_segments",
        {"entity_id": ENTITY, "groups": [{"segments": [1], "rgb_color": [0, 255, 0]}]},
        blocking=True,
    )
    assert hass.states.get(ENTITY).attributes["effect"] == "off"


async def test_scene_commands_get_set_reset_apply_and_preview(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    listed = await ws(client, "scene/catalogue/list", config_entry_id=entry.entry_id)
    scene = next(
        item for item in listed["result"]["catalogue"]["scenes"] if item["parameter_kind"] == "layers" and item["speed"]
    )
    target = {
        "config_entry_id": entry.entry_id,
        "scene_id": scene["scene_id"],
        "effect_id": scene["effect_id"],
    }
    detail = (await ws(client, "scene/catalogue/get", **target))["result"]
    assert detail["has_default"] is False

    own = {**detail["content"], "speed_index": (scene["speed"]["default_index"] + 1) % scene["speed"]["option_count"]}
    wrong_template = {**own, "template": {"scene_id": scene["scene_id"] + 1, "effect_id": scene["effect_id"]}}
    refused = await ws(
        client,
        "scene/default/set",
        **target,
        content=wrong_template,
        updated_at="2026-12-01T00:00:00Z",
    )
    assert refused["error"]["code"] == "invalid_format"
    saved_default = await ws(client, "scene/default/set", **target, content=own, updated_at="2026-12-01T00:00:00Z")
    assert saved_default["result"]["has_default"] is True
    assert (
        await ws(
            client,
            "apply",
            config_entry_id=entry.entry_id,
            name="Scene",
            content=detail["content"],
            updated_at="2026-12-01T00:00:00Z",
        )
    )["success"]
    assert (
        await ws(
            client,
            "preview/apply",
            **target,
            session_id=SESSION,
            sequence=1,
            speed_index=1,
            updated_at="2026-12-01T00:00:00Z",
        )
    )["success"]
    await hass.async_block_till_done()
    reset = await ws(
        client,
        "scene/default/set",
        **target,
        content=detail["catalogue_content"],
        updated_at="2026-12-01T00:00:00Z",
    )
    assert reset["result"]["has_default"] is False


async def test_music_retained_edit_rejects_inline_mode_before_takeover(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    assert (await live(client, entry, 1, PAINT))["success"]
    assert (await compact_live_status(hass))["phase"] == "confirmed"
    owner = entry.runtime_data.device.commands.owner
    mark = len(lamp.written)
    result = await ws(client, "music/edit_retained", config_entry_id=entry.entry_id, mode="rhythm", parameters={})
    assert result["error"]["code"] == "invalid_format"
    assert lamp.written[mark:] == []
    assert entry.runtime_data.device.commands.owner is owner


async def test_retained_edit_cannot_replace_a_newer_live_effect(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    music = music_template(entry.runtime_data.resolved, "day_and_night")
    assert (await live(client, entry, 1, music))["success"]
    assert (await compact_live_status(hass))["phase"] == "confirmed"
    retained = (await ws(client, "devices"))["result"]["devices"][0]["retained_music_edit"]
    assert (await live(client, entry, 2, PAINT))["success"]
    assert (await compact_live_status(hass))["phase"] == "confirmed"
    owner = entry.runtime_data.device.commands.owner
    mark = len(lamp.written)
    result = await ws(
        client,
        "music/edit_retained",
        config_entry_id=entry.entry_id,
        mode="day_and_night",
        expected_body_revision=retained["revision"],
        parameters={"speed": 40},
    )
    assert result["error"]["code"] == "conflict"
    assert lamp.written[mark:] == []
    assert entry.runtime_data.device.commands.owner is owner


async def test_retained_edit_cannot_replay_after_cache_reset(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    studio = get_studio(hass)
    assert studio is not None
    content = music_template(entry.runtime_data.resolved, "day_and_night")
    assert (await live(client, entry, 1, content))["success"]
    assert (await compact_live_status(hass))["phase"] == "confirmed"
    original = studio.live.active_music_edit(entry)
    assert original is not None
    studio.live.retained_music.clear()
    for restored in (False, True):
        if restored:
            studio.live.retain_music(entry, compile_content(entry.runtime_data.resolved, content).intent)
        mark = len(lamp.written)
        result = await ws(
            client,
            "music/edit_retained",
            config_entry_id=entry.entry_id,
            mode=original["mode"],
            expected_body_revision=original["revision"],
            parameters={"speed": 40},
        )
        assert result["error"]["code"] == "conflict"
        assert lamp.written[mark:] == []


@pytest.mark.parametrize("queued", [False, True])
async def test_retained_edit_rechecks_revision_after_draining_live(
    hass, setup_entry, lamp, hass_ws_client, queued
) -> None:
    lamp.power = True
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    studio = get_studio(hass)
    assert studio is not None
    content = music_template(entry.runtime_data.resolved, "day_and_night")
    assert (await live(client, entry, 1, content))["success"]
    assert (await compact_live_status(hass))["phase"] == "confirmed"
    before = studio.live.active_music_edit(entry)
    assert before is not None
    target, method = (entry.runtime_data, "submit") if queued else (studio.live, "supersede")
    original = getattr(target, method)

    async def finish_preview(*args, **kwargs):
        if not queued:
            await original(*args, **kwargs)
        content["parameters"]["speed"] = 30
        studio.live.retain_music(entry, compile_content(entry.runtime_data.resolved, content).intent)
        if queued:
            return await original(*args, **kwargs)
        return None

    mark = len(lamp.written)
    with patch.object(target, method, finish_preview):
        result = await ws(
            client,
            "music/edit_retained",
            config_entry_id=entry.entry_id,
            mode="day_and_night",
            expected_body_revision=before["revision"],
            parameters={"segment_count": 3},
        )
    assert result["error"]["code"] == "conflict"
    assert lamp.written[mark:] == []
    retained = (await ws(client, "devices"))["result"]["devices"][0]["retained_music_edit"]
    assert retained["revision"] > before["revision"] and retained["parameters"]["speed"] == 30


async def test_device_subscription_follows_reload(hass, setup_entry, lamp, hass_ws_client) -> None:
    entry = await setup_entry(MODEL.sku)
    watcher = await hass_ws_client(hass)
    assert (await ws(watcher, "device/subscribe", config_entry_id=entry.entry_id))["success"]
    async with asyncio.timeout(3):
        await watcher.receive_json()
        assert await hass.config_entries.async_reload(entry.entry_id)
        assert (await watcher.receive_json())["event"]["device_state"]["capabilities_changed"]
        entry.runtime_data.async_update_listeners()
        assert "capabilities_changed" not in (await watcher.receive_json())["event"]["device_state"]


async def test_music_retained_edit_is_revised_and_applied(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    entry = await setup_entry(MODEL.sku)
    client, rival, watcher = await hass_ws_client(hass), await hass_ws_client(hass), await hass_ws_client(hass)
    assert (await ws(watcher, "device/subscribe", config_entry_id=entry.entry_id))["success"]
    base = {
        "config_entry_id": entry.entry_id,
        "mode": "day_and_night",
        "expected_body_revision": 0,
    }
    edits = ({"segment_count": 3}, {"speed": 40})
    mark = len(lamp.written)
    first, second = await asyncio.gather(
        ws(client, "music/edit_retained", **base, parameters=edits[0]),
        ws(rival, "music/edit_retained", **base, parameters=edits[1]),
    )
    results = (first, second)
    accepted = next(result["result"]["retained_music_edit"] for result in results if "result" in result)
    rejected = next(result for result in results if "error" in result)
    assert accepted["revision"] > 0
    assert rejected["error"]["code"] == "conflict"

    stale = await ws(client, "music/edit_retained", **base, parameters={})
    assert stale["error"]["code"] == "conflict"
    remaining = next(
        parameters
        for parameters in edits
        if any(accepted["parameters"].get(key) != value for key, value in parameters.items())
    )
    revised = await ws(
        client,
        "music/edit_retained",
        config_entry_id=entry.entry_id,
        mode="day_and_night",
        expected_body_revision=accepted["revision"],
        parameters=remaining,
    )
    retained = revised["result"]["retained_music_edit"]
    assert retained["revision"] > accepted["revision"]
    assert retained["parameters"]["segment_count"] == 3
    assert retained["parameters"]["speed"] == 40
    pushed: dict[str, Any] = {}
    while pushed.get("retained_music_edit") != retained:
        pushed = (await asyncio.wait_for(watcher.receive_json(), timeout=2))["event"]["device_state"]

    emitted = [frame.hex() for frame in lamp.written[mark:] if frame[0] != QUERY_PREFIX]
    assert len([frame for frame in emitted if frame.startswith("a3")]) >= 2
    assert emitted[-1].startswith("33051337")

    palette = await ws(
        client,
        "music/edit_retained",
        config_entry_id=entry.entry_id,
        mode="day_and_night",
        expected_body_revision=retained["revision"],
        parameters={"palette": [[17, 34, 51], [68, 85, 102]]},
    )
    updated = palette["result"]["retained_music_edit"]
    assert updated["revision"] > retained["revision"]
    assert updated["parameters"] == retained["parameters"]
    assert any(bytes.fromhex("112233445566") in packet for packet in lamp.written[mark:])


async def test_apply_and_live_retain_confirmed_companion_music(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    content = music_template(entry.runtime_data.resolved, "day_and_night")
    content["parameters"]["segment_count"] = 3
    item = await saved(client, "My day and night", content)

    applied = await ws(
        client,
        "apply",
        config_entry_id=entry.entry_id,
        item_id=item["id"],
        expected_version=1,
        updated_at=item["updated_at"],
    )
    assert applied["success"]
    retained = (await ws(client, "devices"))["result"]["devices"][0]["retained_music_edit"]
    assert retained["parameters"]["segment_count"] == 3
    initial_revision = retained["revision"]
    assert initial_revision > 0

    content["parameters"]["speed"] = 40
    assert (await live(client, entry, 1, content))["success"]
    await hass.async_block_till_done()
    retained = (await ws(client, "devices"))["result"]["devices"][0]["retained_music_edit"]
    assert retained["parameters"]["speed"] == 40
    assert retained["revision"] > initial_revision


@pytest.mark.parametrize(
    "lamp",
    [editor_lamp(COMPACT), editor_lamp(COUNTED), editor_lamp(STANDARD)],
    ids=["compact", "counted_palette", "standard"],
    indirect=True,
)
async def test_music_live_reuploads_after_a_failed_body(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    entry = await setup_entry(lamp.speaks.model.sku)
    client = await hass_ws_client(hass)
    await entry.runtime_data.device.refresh()
    await hass.async_block_till_done()
    content = music_template(entry.runtime_data.resolved, "hopping")
    assert (await live(client, entry, 1, content))["success"]
    assert (await compact_live_status(hass))["phase"] == "confirmed"
    mark = len(lamp.written)
    content["sensitivity"] = 60
    assert (await live(client, entry, 2, content))["success"]
    assert (await compact_live_status(hass))["phase"] == "confirmed"
    writes = [frame for frame in lamp.written[mark:] if frame[0] != QUERY_PREFIX]
    assert len(writes) == 1 and writes[0][:5] == bytes.fromhex("330513333c")

    lamp.clients[-1].notify(frame(REPORT_PREFIX, BRIGHTNESS_REPORT, 40))
    await hass.async_block_till_done()
    content["sensitivity"] = 61
    mark = len(lamp.written)
    assert (await live(client, entry, 3, content))["success"]
    assert (await compact_live_status(hass))["phase"] == "confirmed"
    writes = [frame for frame in lamp.written[mark:] if frame[0] != QUERY_PREFIX]
    assert any(frame[0] == 0xA3 for frame in writes)
    assert writes[-1][:5] == bytes.fromhex("330513333d")

    lamp.clients[-1].lost(lamp.clients[-1])
    await hass.async_block_till_done()
    content["sensitivity"] = 62
    mark = len(lamp.written)
    assert (await live(client, entry, 4, content))["success"]
    assert (await compact_live_status(hass))["phase"] == "confirmed"
    writes = [frame for frame in lamp.written[mark:] if frame[0] != QUERY_PREFIX]
    assert any(frame[0] == 0xA3 for frame in writes)
    assert writes[-1][:5] == bytes.fromhex("330513333e")

    lamp.uploads = "refused"
    content["palette"] = [[4, 5, 6]]
    assert (await live(client, entry, 5, content))["success"]
    assert (await compact_live_status(hass))["phase"] == "failed"
    lamp.uploads = "accepted"
    content["sensitivity"] = 63
    mark = len(lamp.written)
    assert (await live(client, entry, 6, content))["success"]
    assert (await compact_live_status(hass))["phase"] == "confirmed"
    writes = [frame for frame in lamp.written[mark:] if frame[0] != QUERY_PREFIX]
    assert any(frame[0] == 0xA3 for frame in writes)
    assert writes[-1][:5] == bytes.fromhex("330513333f")


@pytest.mark.parametrize("lamp", [editor_lamp(COUNTED)], indirect=True)
async def test_live_sensitivity_edit_reuses_the_uploaded_body(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    entry = await setup_entry(COUNTED.sku)
    client = await hass_ws_client(hass)
    content = music_template(entry.runtime_data.resolved, "hopping")
    mark = len(lamp.written)
    assert (await live(client, entry, 1, content))["success"]
    assert (await compact_live_status(hass))["phase"] == "confirmed"
    body = [frame for frame in lamp.written[mark:] if frame[0] == 0xA3]
    assert body
    mark = len(lamp.written)
    content["sensitivity"] = 60
    assert (await live(client, entry, 2, content))["success"]
    assert (await compact_live_status(hass))["phase"] == "confirmed"
    selector = [frame for frame in lamp.written[mark:] if frame[0] != QUERY_PREFIX]
    assert len(selector) == 1 and selector[0][:5] == bytes.fromhex("330513333c")
    assert (await ws(client, "preview/release", session_id=SESSION))["result"]["released"]

    other = "00000000-0000-4000-8000-00000000000b"
    content["palette"] = [[4, 5, 6]]
    assert (await live(client, entry, 1, content, other))["success"]
    assert (await compact_live_status(hass, other))["phase"] == "confirmed"


@pytest.mark.parametrize("lamp", [editor_lamp(COMPACT)], indirect=True)
async def test_compact_live_reuploads_after_an_unconfirmed_write(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    entry = await setup_entry(COMPACT.sku)
    client = await hass_ws_client(hass)
    await entry.runtime_data.device.refresh()
    await hass.async_block_till_done()
    content = music_template(entry.runtime_data.resolved, "hopping")
    lamp.drop[Domain.colour_mode] = 99
    assert (await live(client, entry, 1, content))["success"]
    assert (await compact_live_status(hass))["phase"] == "unconfirmed"
    lamp.drop[Domain.colour_mode] = 0
    content["sensitivity"] = 60
    mark = len(lamp.written)
    assert (await live(client, entry, 2, content))["success"]
    assert (await compact_live_status(hass))["phase"] == "confirmed"
    writes = [frame for frame in lamp.written[mark:] if frame[0] != QUERY_PREFIX]
    assert any(frame[0] == 0xA3 for frame in writes)
    assert writes[-1][:5] == bytes.fromhex("330513333c")


@pytest.mark.parametrize("lamp", [editor_lamp(COMPACT)], indirect=True)
async def test_compact_live_does_not_write_after_ownership_loss(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    entry = await setup_entry(COMPACT.sku)
    client = await hass_ws_client(hass)
    content = music_template(entry.runtime_data.resolved, "hopping")
    assert (await live(client, entry, 1, content))["success"]
    assert (await compact_live_status(hass))["phase"] == "confirmed"
    await hass.services.async_call(
        "light", "turn_on", {"entity_id": "light.govee_hzcompact", "rgb_color": (0, 0, 255)}, blocking=True
    )
    mark = len(lamp.written)
    content["sensitivity"] = 60
    assert (await live(client, entry, 2, content))["success"]
    await compact_live_status(hass)
    await hass.async_block_till_done()
    assert not [frame for frame in lamp.written[mark:] if frame[0] != QUERY_PREFIX]
    status = await compact_live_status(hass)
    assert (status["phase"], status["error_code"], status["sequence"]) == ("cancelled", "changed_outside", 2)


async def test_scene_apply_falls_back_without_defaults(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    listed = await ws(client, "scene/catalogue/list", config_entry_id=entry.entry_id)
    scene = listed["result"]["catalogue"]["scenes"][0]
    del hass.data[DATA_KEY]

    detail = await ws(
        client,
        "scene/catalogue/get",
        config_entry_id=entry.entry_id,
        scene_id=scene["scene_id"],
        effect_id=scene["effect_id"],
    )
    refused = await ws(
        client,
        "scene/default/set",
        config_entry_id=entry.entry_id,
        scene_id=scene["scene_id"],
        effect_id=scene["effect_id"],
        content=detail["result"]["content"],
        updated_at="2026-12-01T00:00:00Z",
    )
    assert refused["error"]["code"] == "storage_failed"
    result = await ws(
        client,
        "apply",
        config_entry_id=entry.entry_id,
        name="Scene",
        content=detail["result"]["content"],
        updated_at="2026-12-01T00:00:00Z",
    )

    assert result["success"]


async def test_a_scene_chosen_from_the_light_is_named_as_itself_after_a_saved_copy(
    hass, setup_entry, lamp, hass_ws_client
) -> None:
    lamp.power = True
    await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    template = {"scene_id": 1013, "effect_id": 11836}  # Forest
    item = await saved(client, "My forest", {"kind": "scene_builtin", "template": template, "speed_index": None})
    await apply_custom_effect(hass, ENTITY, effect_id=item["id"])
    assert hass.states.get(ENTITY).attributes["effect"] == "My forest"

    await hass.services.async_call("light", "turn_on", {"entity_id": ENTITY, "effect": "Forest"}, blocking=True)

    assert hass.states.get(ENTITY).attributes["effect"] == "Forest"


async def test_queued_same_code_write_supersedes_saved_name(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    item = await saved(client, "Red chase", PAINT)
    lamp.write_started, lamp.write_gate = asyncio.Event(), asyncio.Event()
    apply = asyncio.create_task(apply_custom_effect(hass, ENTITY, effect_id=item["id"]))
    try:
        await asyncio.wait_for(lamp.write_started.wait(), 1)
        coordinator = entry.runtime_data
        replacement = compile_content(coordinator.resolved, {**PAINT, "speed": 100})
        queued = asyncio.create_task(coordinator.submit(replacement.intent))
        await asyncio.sleep(0)
    finally:
        lamp.write_gate.set()
    await apply
    assert await queued
    assert lamp.mode == bytes.fromhex("0a2003")
    assert hass.states.get(ENTITY).attributes["effect"] != "Red chase"


async def test_skipped_apply_preserves_the_previous_observation(hass, setup_entry, lamp, hass_ws_client) -> None:
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    await saved(client, "Red chase", PAINT)
    await apply_custom_effect(hass, ENTITY, effect="red chase")
    before = (await ws(client, "devices"))["result"]["devices"][0]["active_state"]
    studio = get_studio(hass)
    assert studio is not None
    coordinator = entry.runtime_data
    source = {"source_kind": "snapshot", "item_id": None, "item_version": None, "source_content_hash": "blue"}
    async with lamp.pause_poll(coordinator.device):
        pending = asyncio.create_task(studio.apply(entry, FADE, source, diy_code=24))
        await asyncio.sleep(0)
        replacement = asyncio.create_task(coordinator.submit(compile_content(coordinator.resolved, FADE, 25).intent))
        await asyncio.sleep(0)
    assert (await pending)["phase"] == "uncertain"
    assert await replacement
    after = (await ws(client, "devices"))["result"]["devices"][0]["active_state"]
    assert after["active_effect"]["confidence"] == "unknown"
    before["active_effect"]["confidence"] = "unknown"
    assert after == before


@pytest.mark.parametrize("during", ["compile", "reconnect"])
async def test_apply_refuses_changed_identity_before_upload(hass, setup_entry, lamp, during, monkeypatch) -> None:
    entry = await setup_entry(MODEL.sku)
    coordinator = entry.runtime_data
    device = coordinator.device
    studio = get_studio(hass)
    assert studio is not None
    await device.release()
    mark = len(lamp.written)
    changed = MODEL.resolve(firmware="1.05.00")

    def compile_changed(*args, **kwargs):
        compiled = compile_content(*args, **kwargs)
        monkeypatch.setattr(type(coordinator), "resolved", property(lambda _: changed))
        return compiled

    if during == "compile":
        monkeypatch.setattr("custom_components.ha_govee_led_ble.studio.saved.compile_content", compile_changed)
    else:
        lamp.versions[Domain.firmware] = b"1.05.00"
    with pytest.raises(ValueError, match="effect identity changed"):
        await studio.apply(entry, FADE, {}, diy_code=24)
    assert all(packet[0] == QUERY_PREFIX for packet in lamp.written[mark:])


async def test_live_refuses_changed_identity_before_upload(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    entry = await setup_entry(MODEL.sku)
    coordinator = entry.runtime_data
    client = await hass_ws_client(hass)
    device = coordinator.device
    await device.release()
    mark = len(lamp.written)
    lamp.versions[Domain.firmware] = b"1.05.00"
    assert (await live(client, entry, 1, FADE))["success"]
    status = await compact_live_status(hass)
    assert (status["phase"], status["error_code"]) == ("failed", "invalid_format")
    assert all(packet[0] == QUERY_PREFIX for packet in lamp.written[mark:])


async def test_retained_music_edit_refuses_changed_identity_before_upload(
    hass, setup_entry, lamp, hass_ws_client, monkeypatch
) -> None:
    lamp.power = True
    entry = await setup_entry(MODEL.sku)
    coordinator = entry.runtime_data
    studio = get_studio(hass)
    assert studio is not None
    client = await hass_ws_client(hass)
    changed = MODEL.resolve(firmware="1.05.00")
    supersede = studio.live.supersede

    async def change(*args):
        await supersede(*args)
        monkeypatch.setattr(type(coordinator), "resolved", property(lambda _: changed))

    mark = len(lamp.written)
    with patch.object(studio.live, "supersede", change):
        result = await ws(
            client,
            "music/edit_retained",
            config_entry_id=entry.entry_id,
            mode="day_and_night",
            expected_body_revision=0,
            parameters={"speed": 40},
        )

    assert not result["success"]
    assert result["error"]["code"] == "invalid_format"
    assert all(packet[0] == QUERY_PREFIX for packet in lamp.written[mark:])


async def test_late_upload_acceptance_cannot_authorise_another_painting(setup_entry, lamp, monkeypatch) -> None:
    connection = replace(MODEL.connection, pacing=replace(MODEL.pacing, reply=0.05))
    monkeypatch.setitem(MODELS, MODEL.sku, replace(MODEL, connection=connection))
    coordinator = (await setup_entry(MODEL.sku)).runtime_data
    coordinator.device.link.hold = True
    first = compile_content(coordinator.resolved, PAINT).intent
    second = compile_content(coordinator.resolved, {**PAINT, "speed": 90}).intent
    lamp.uploads = "unanswered"
    with pytest.raises(UnansweredError):
        await coordinator.submit(first)
    mark = len(lamp.written)
    with pytest.raises(UnansweredError):
        await coordinator.submit(second)
    assert all(packet[0] == QUERY_PREFIX for packet in lamp.written[mark:])

    retired = lamp.clients[-1]
    assert not retired.connected
    retired.notify(frame(0xA3, 0x03, 0))
    lamp.uploads = "accepted"
    assert await coordinator.submit(second)
    assert lamp.clients[-1] is not retired


async def test_apply_is_not_confirmed_without_an_activation_reply(
    hass, setup_entry, lamp, quick_reads, hass_ws_client
) -> None:
    lamp.mode = bytes.fromhex("0a1800")  # a previous upload already occupies the requested slot
    entry = await setup_entry(MODEL.sku)
    assert entry.runtime_data.device.state.reported("mode") == ("diy", 24)
    client = await hass_ws_client(hass)
    item = await saved(client, "Blue fade", FADE)
    lamp.drop[Domain.colour_mode] = 99  # the strip runs the effect but never answers the mode query

    result = await ws(
        client,
        "apply",
        config_entry_id=entry.entry_id,
        item_id=item["id"],
        expected_version=1,
        updated_at=item["updated_at"],
        diy_code=24,
    )

    deployment = result["result"]["deployment"]
    assert (deployment["phase"], deployment["error_code"]) == ("uncertain", "device_state_unconfirmed")
    assert sum(packet.startswith(bytes.fromhex("33050a1800")) for packet in lamp.written) == 1
    assert (await ws(client, "devices"))["result"]["devices"][0]["active_state"]["diy_code"] == 24
    assert hass.states.get(ENTITY).attributes["effect"] != "Blue fade"


@pytest.mark.usefixtures("quick_reads")
async def test_scene_apply_reports_unconfirmed_activation(hass, setup_entry, lamp, hass_ws_client) -> None:
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    listed = await ws(client, "scene/catalogue/list", config_entry_id=entry.entry_id)
    scene = listed["result"]["catalogue"]["scenes"][0]
    lamp.drop[Domain.colour_mode] = 99

    detail = await ws(
        client,
        "scene/catalogue/get",
        config_entry_id=entry.entry_id,
        scene_id=scene["scene_id"],
        effect_id=scene["effect_id"],
    )
    result = await ws(
        client,
        "apply",
        config_entry_id=entry.entry_id,
        name="Scene",
        content=detail["result"]["content"],
        updated_at="2026-12-01T00:00:00Z",
    )

    assert result["result"]["deployment"]["error_code"] == "device_state_unconfirmed"


async def test_live_stop_blocks_delayed_work_and_allows_newer_edits(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power, lamp.brightness = True, 60
    lamp.segments = [(100, (0, 255, 0))] * 7 + [(50, WHITE)] * 8
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)

    assert (await live(client, entry, 1, FADE))["success"]
    assert (await live(client, entry, 2, PAINT))["success"]
    await hass.async_block_till_done()
    assert lamp.mode == bytes.fromhex("0a2003")  # the newer Live content runs
    mark = len(lamp.written)
    assert (await ws(client, "preview/stop", session_id=SESSION, sequence=3))["success"]
    assert (await live(client, entry, 3, FADE))["success"]  # delayed admission from before Live off
    assert len(lamp.written) == mark
    assert (await live(client, entry, 4, PAINT))["success"]
    assert (await compact_live_status(hass))["phase"] == "confirmed"
    assert (await ws(client, "preview/stop", session_id=SESSION, sequence=4))["success"]

    assert lamp.mode == bytes.fromhex("0a2003")


async def test_live_status_stays_scoped_to_its_preview_job(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    events: list[dict[str, Any]] = []

    async def call_subscribed(command: str, **fields: Any) -> dict[str, Any]:
        await client.send_json_auto_id({"type": f"{DOMAIN}/editor/{command}", **fields})
        while True:
            msg: dict[str, Any] = await client.receive_json()
            if msg.get("type") == "event":
                events.append(msg["event"])
            else:
                return msg

    assert (await call_subscribed("preview/subscribe", session_id=SESSION))["success"]
    snapshot_complete = await client.receive_json()
    assert snapshot_complete["event"] == {"snapshot_complete": True}
    started, release = asyncio.Event(), asyncio.Event()
    submit = entry.runtime_data.submit
    calls = 0

    async def blocked(*args: Any, **kwargs: Any) -> bool:
        nonlocal calls
        calls += 1
        if calls == 1:
            started.set()
            await release.wait()
        return await submit(*args, **kwargs)

    preview_base = {
        "session_id": SESSION,
        "config_entry_id": entry.entry_id,
        "updated_at": "2026-12-01T00:00:00+00:00",
        "name": "Draft",
    }
    with patch.object(entry.runtime_data, "submit", side_effect=blocked):
        assert (await call_subscribed("preview/apply", **preview_base, sequence=1, content=PAINT))["success"]
        await started.wait()
        assert (await call_subscribed("preview/apply", **preview_base, sequence=2, content=FADE))["success"]
        studio = get_studio(hass)
        assert studio is not None
        session = studio.live.sessions[SESSION]
        queued = session.status
        snapshots: list[dict[str, Any] | None] = []

        def capture(event: dict[str, Any]) -> None:
            if event["sequence"] == 1:
                snapshots.append(session.status)

        session.listeners.add(capture)
        release.set()
        await hass.async_block_till_done(wait_background_tasks=True)
        assert snapshots == [queued]

    attrs = hass.states.get(ENTITY).attributes
    assert (attrs["effect"], attrs["color_mode"]) == ("Custom", "brightness")
    assert attrs["brightness"] is not None
    assert (await call_subscribed("preview/release", session_id=SESSION))["success"]
    confirmed = [event for event in events if event.get("phase") == "confirmed"]
    assert [(status["sequence"], status["content_kind"]) for status in confirmed] == [
        (1, PAINTED_KIND),
        (2, PALETTE_KIND),
    ]


async def test_failed_apply_before_a_write_preserves_live_ownership(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    lamp.segments = [(100, (0, 255, 0))] * lamp.speaks.model.segments
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    assert (await live(client, entry, 1, PAINT))["success"]
    assert (await compact_live_status(hass))["phase"] == "confirmed"
    assert (await ws(client, "preview/stop", session_id=SESSION, sequence=1))["success"]
    mark = len(lamp.written)
    with patch.object(entry.runtime_data.device, "submit", side_effect=ValueError("refused before write")):
        failed = await ws(
            client, "apply", config_entry_id=entry.entry_id, content=FADE, updated_at="2026-12-01T00:00:00Z"
        )
    assert not failed["success"]
    assert len(lamp.written) == mark
    assert (await live(client, entry, 2, FADE))["success"]
    assert (await compact_live_status(hass))["phase"] == "confirmed"


async def test_live_runs_only_while_the_light_is_on(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = False
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    mark = len(lamp.written)

    assert (await live(client, entry, 1, PAINT))["success"]
    await hass.async_block_till_done()

    assert not [frame for frame in lamp.written[mark:] if frame[0] != QUERY_PREFIX]
    assert (await compact_live_status(hass))["error_code"] == "preview_target_off"


async def test_a_foreground_control_supersedes_live(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    await live(client, entry, 1, PAINT)
    await hass.async_block_till_done()

    await hass.services.async_call("light", "turn_on", {"entity_id": ENTITY, "rgb_color": (0, 0, 255)}, blocking=True)
    assert {rgb for _level, rgb in lamp.segments} == {(0, 0, 255)}  # the newer owner's colour stays


async def test_apply_excludes_rival_apply_and_live(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    entry = await setup_entry(MODEL.sku)
    client, writer = await hass_ws_client(hass), await hass_ws_client(hass)
    assert (await live(client, entry, 1, PAINT))["success"]
    await hass.async_block_till_done()
    lamp.write_started, lamp.write_gate = asyncio.Event(), asyncio.Event()
    target = {"config_entry_id": entry.entry_id, "updated_at": "2026-12-01T00:00:00Z"}
    request = hass.async_create_task(ws(writer, "apply", **target, content=FADE))
    try:
        async with asyncio.timeout(2):
            await lamp.write_started.wait()
            rival = await ws(client, "apply", **target, content=PAINT)
            assert rival["error"]["code"] == "preview_target_unavailable"
            preview = await live(client, entry, 2, PAINT)
            assert preview["error"]["code"] == "preview_session_not_found"
    finally:
        lamp.write_gate.set()
        result = await request
    assert result["result"]["deployment"]["phase"] == "confirmed"


async def test_released_unwritten_session_expires_after_last_subscriber_leaves(
    hass, setup_entry, hass_ws_client
) -> None:
    await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    assert (await ws(client, "preview/subscribe", session_id=SESSION))["success"]
    assert (await client.receive_json())["event"] == {"snapshot_complete": True}
    assert (await ws(client, "preview/stop", session_id=SESSION, sequence=1))["result"]["stopped"]
    assert (await ws(client, "preview/release", session_id=SESSION))["result"]["released"]
    await client.close()
    await hass.async_block_till_done()
    async_fire_time_changed(hass, utcnow() + timedelta(minutes=6))
    await hass.async_block_till_done()
    other = await hass_ws_client(hass)
    assert (await ws(other, "preview/subscribe", session_id=SESSION))["success"]


async def test_live_session_ownership_sequence_and_expiry(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    entry = await setup_entry(MODEL.sku)
    client, other = await hass_ws_client(hass), await hass_ws_client(hass)
    assert (await ws(client, "preview/stop", session_id=SESSION, sequence=1))["result"]["stopped"]
    assert (await ws(client, "preview/release", session_id=SESSION))["result"]["released"]
    assert (await live(client, entry, 1, PAINT))["success"]
    await hass.async_block_till_done()
    mark = len(lamp.written)
    assert (await live(other, entry, 2, PAINT))["error"]["code"] == "preview_session_unauthorized"
    assert (await live(client, entry, 1, PAINT))["error"]["code"] == "invalid_format"
    assert (await ws(client, "preview/release", session_id=SESSION))["result"]["released"]
    assert (await live(client, entry, 2, PAINT))["error"]["code"] == "preview_session_not_found"
    assert len(lamp.written) == mark
    async_fire_time_changed(hass, utcnow() + timedelta(minutes=6))
    await hass.async_block_till_done()
    assert (await ws(other, "preview/subscribe", session_id=SESSION))["success"]


async def test_unwatched_live_expires_without_restoring(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    assert (await live(client, entry, 1, PAINT))["success"]
    await hass.async_block_till_done()
    async_fire_time_changed(hass, utcnow() + timedelta(minutes=6))
    await hass.async_block_till_done()
    assert entry.runtime_data.device.commands.owner is None
    assert lamp.mode == bytes.fromhex("0a2003")


async def test_an_abandoned_live_session_releases_without_restoring(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power, lamp.brightness = True, 60
    lamp.segments = [(100, (0, 255, 0))] * lamp.speaks.model.segments
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    assert (await live(client, entry, 1, PAINT))["success"]
    assert (await ws(client, "preview/subscribe", session_id=SESSION))["success"]
    await hass.async_block_till_done()
    assert lamp.mode == bytes.fromhex("0a2003")

    await client.close()  # the tab closes: its subscription ends with the connection
    await hass.async_block_till_done()
    assert lamp.mode == bytes.fromhex("0a2003")
    assert entry.runtime_data.device.commands.owner is None


def _on_event_loop() -> bool:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


async def test_no_model_file_is_read_on_the_event_loop(hass, setup_entry, lamp, hass_ws_client, monkeypatch) -> None:
    for loader in (catalogue.raw_catalogue, catalogue.scenes):
        loader.cache_clear()
    on_loop: list[str] = []
    read_text = Path.read_text

    def read(path: Path, *args: Any, **kwargs: Any) -> str:
        if path.is_relative_to(catalogue.MODELS_DIR) and _on_event_loop():
            on_loop.append(f"{path.parent.name}/{path.name}")
        return read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read)
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    assert (await ws(client, "scene/catalogue/list", config_entry_id=entry.entry_id))["success"]

    assert on_loop == []
