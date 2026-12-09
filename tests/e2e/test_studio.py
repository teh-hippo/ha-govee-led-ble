"""Effect Studio through a synthetic segmented lamp: Apply, apply_custom_effect, Live and its cancellation."""

import asyncio
from datetime import timedelta
from pathlib import Path
from typing import Any
from unittest.mock import patch

from homeassistant.util.dt import utcnow
from pytest_homeassistant.common import async_fire_time_changed

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.defaults import DATA_KEY
from custom_components.ha_govee_led_ble.effects.content import PAINTED_KIND, PALETTE_KIND
from custom_components.ha_govee_led_ble.models import catalogue
from custom_components.ha_govee_led_ble.models.authoring import music_template
from custom_components.ha_govee_led_ble.protocol.transport import QUERY_PREFIX
from custom_components.ha_govee_led_ble.studio import LIVE_IDLE_SECONDS
from tests.fake_lamp import WHITE, Domain
from tests.lamps import HRGBIC as MODEL
from tests.studio_client import SESSION, apply_custom_effect, cancel, live, saved, ws

LAMP_SKU = MODEL.sku
ENTITY = f"light.govee_{MODEL.sku.lower()}"

PAINT = {
    "kind": PAINTED_KIND,
    "effect": "clockwise",
    "speed": 50,
    "brightness": 80,
    "segments": [[255, 0, 0]] * 3 + [None] * 12,
}
FADE = {"kind": PALETTE_KIND, "family": 0, "variant": 0, "speed": 50, "palette": [[0, 0, 255]]}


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


async def test_a_saved_effect_is_listed_and_selected_from_the_light(hass, setup_entry, lamp, hass_ws_client) -> None:
    await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    await saved(client, "Red chase", PAINT)
    assert "Red chase" in hass.states.get(ENTITY).attributes["effect_list"]  # the library change reached the light

    await hass.services.async_call("light", "turn_on", {"entity_id": ENTITY, "effect": "red chase"}, blocking=True)

    assert lamp.mode == bytes.fromhex("0a2003")  # the painted DIY code, 800, runs
    assert hass.states.get(ENTITY).attributes["effect"] == "Red chase"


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
    await cancel(client)
    reset = await ws(
        client,
        "scene/default/set",
        **target,
        content=detail["catalogue_content"],
        updated_at="2026-12-01T00:00:00Z",
    )
    assert reset["result"]["has_default"] is False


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
    assert accepted["revision"] == 1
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
        expected_body_revision=1,
        parameters=remaining,
    )
    retained = revised["result"]["retained_music_edit"]
    assert retained["revision"] == 2
    assert retained["parameters"]["segment_count"] == 3
    assert retained["parameters"]["speed"] == 40
    pushed: dict[str, Any] = {}
    while pushed.get("retained_music_edit") != retained:
        pushed = (await asyncio.wait_for(watcher.receive_json(), timeout=2))["event"]["device_state"]

    emitted = [frame.hex() for frame in lamp.written[mark:] if frame[0] != QUERY_PREFIX]
    assert len([frame for frame in emitted if frame.startswith("a3")]) >= 2
    assert emitted[-1].startswith("33051337")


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
    prior = retained = (await ws(client, "devices"))["result"]["devices"][0]["retained_music_edit"]
    assert retained["parameters"]["segment_count"] == 3
    assert retained["revision"] == 0

    content["parameters"]["speed"] = 40
    assert (await live(client, entry, 1, content))["success"]
    await hass.async_block_till_done()
    retained = (await ws(client, "devices"))["result"]["devices"][0]["retained_music_edit"]
    assert retained["parameters"]["speed"] == 40
    assert retained["revision"] == 1
    await cancel(client)
    retained = (await ws(client, "devices"))["result"]["devices"][0]["retained_music_edit"]
    assert retained["parameters"] == prior["parameters"]
    assert retained["revision"] == 2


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


async def test_apply_is_not_confirmed_without_an_activation_reply(
    hass, setup_entry, lamp, quick_reads, hass_ws_client
) -> None:
    entry = await setup_entry(MODEL.sku)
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
    assert lamp.mode == bytes.fromhex("0a1800")
    assert hass.states.get(ENTITY).attributes["effect"] != "Blue fade"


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


async def test_a_diy_consent_for_another_light_is_refused(hass, setup_entry, lamp, hass_ws_client) -> None:
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    item = await saved(client, "Blue fade", FADE)
    consent = {
        "config_entry_id": "another light",
        "destination": 24,
        "minimum": 0,
        "maximum": 0xFFFF,
        "overwrite_confirmed": True,
    }

    mark = len(lamp.written)
    result = await ws(
        client,
        "apply",
        config_entry_id=entry.entry_id,
        item_id=item["id"],
        expected_version=1,
        updated_at=item["updated_at"],
        diy_destination_consent=consent,
    )

    assert result["error"]["code"] == "unsupported_model"
    assert not [frame for frame in lamp.written[mark:] if frame[0] != QUERY_PREFIX]


async def test_live_then_cancel_restores_the_static_appearance(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power, lamp.brightness = True, 60
    lamp.segments = [(100, (0, 255, 0))] * 7 + [(50, WHITE)] * 8
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)

    assert (await live(client, entry, 1, FADE))["success"]
    assert (await live(client, entry, 2, PAINT))["success"]
    await hass.async_block_till_done()
    assert lamp.mode == bytes.fromhex("0a2003")  # the newer Live content runs

    cancelled = await cancel(client)
    await hass.async_block_till_done()

    assert [device["outcome"] for device in cancelled] == ["restored"]
    assert lamp.mode is None
    assert lamp.segments == [(100, (0, 255, 0))] * 7 + [(50, WHITE)] * 8
    assert (lamp.power, lamp.brightness) == (True, 60)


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
        release.set()
        await hass.async_block_till_done(wait_background_tasks=True)

    assert (await call_subscribed("preview/cancel", session_id=SESSION))["success"]
    confirmed = [event for event in events if event.get("phase") == "confirmed"]
    assert [(status["sequence"], status["content_kind"]) for status in confirmed] == [
        (1, PAINTED_KIND),
        (2, PALETTE_KIND),
    ]


async def test_a_failed_live_write_is_still_put_back(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    lamp.segments = [(100, (0, 255, 0))] * MODEL.commands.segments
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    assert (await live(client, entry, 1, PAINT))["success"]
    await hass.async_block_till_done()
    lamp.uploads = "refused"
    assert (await live(client, entry, 2, FADE))["success"]
    await hass.async_block_till_done()

    cancelled = await cancel(client)

    assert [device["outcome"] for device in cancelled] == ["restored"]
    assert lamp.mode is None
    assert lamp.segments == [(100, (0, 255, 0))] * MODEL.commands.segments


async def test_cancel_reports_a_put_back_the_lamp_did_not_take(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    lamp.segments = [(100, (0, 255, 0))] * MODEL.commands.segments
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    assert (await live(client, entry, 1, PAINT))["success"]
    await hass.async_block_till_done()
    lamp.segments = [(100, (255, 0, 0))] * MODEL.commands.segments
    lamp.ignore_writes = True

    cancelled = await cancel(client)

    assert [(device["outcome"], device["error_code"]) for device in cancelled] == [
        ("failed", "device_state_unconfirmed")
    ]


async def test_cancel_starts_again_the_scene_the_lamp_ran(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    await hass.services.async_call("light", "turn_on", {"entity_id": ENTITY, "effect": "Forest"}, blocking=True)
    running = lamp.mode
    assert (await live(client, entry, 1, PAINT))["success"]
    await hass.async_block_till_done()
    assert lamp.mode != running

    cancelled = await cancel(client)

    assert [device["outcome"] for device in cancelled] == ["restored"]
    assert lamp.mode == running
    assert hass.states.get(ENTITY).attributes["effect"] == "Forest"


async def test_live_runs_only_while_the_light_is_on(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = False
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    mark = len(lamp.written)

    assert (await live(client, entry, 1, PAINT))["success"]
    await hass.async_block_till_done()

    assert not [frame for frame in lamp.written[mark:] if frame[0] != QUERY_PREFIX]
    cancelled = await cancel(client)
    assert [device["outcome"] for device in cancelled] == ["not_written"]


async def test_a_foreground_control_supersedes_live(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    await live(client, entry, 1, PAINT)
    await hass.async_block_till_done()

    await hass.services.async_call("light", "turn_on", {"entity_id": ENTITY, "rgb_color": (0, 0, 255)}, blocking=True)
    cancelled = await cancel(client)

    assert [device["outcome"] for device in cancelled] == ["superseded"]
    assert {rgb for _level, rgb in lamp.segments} == {(0, 0, 255)}  # the newer owner's colour stays


async def test_an_abandoned_live_session_restores_the_light(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power, lamp.brightness = True, 60
    lamp.segments = [(100, (0, 255, 0))] * MODEL.commands.segments
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    assert (await live(client, entry, 1, PAINT))["success"]
    assert (await ws(client, "preview/subscribe", session_id=SESSION))["success"]
    await hass.async_block_till_done()
    assert lamp.mode == bytes.fromhex("0a2003")

    await client.close()  # the tab closes: its subscription ends with the connection
    await hass.async_block_till_done()
    async_fire_time_changed(hass, utcnow() + timedelta(seconds=LIVE_IDLE_SECONDS - 1))
    await hass.async_block_till_done()
    assert lamp.mode == bytes.fromhex("0a2003")  # not yet

    async_fire_time_changed(hass, utcnow() + timedelta(seconds=LIVE_IDLE_SECONDS + 1))
    await hass.async_block_till_done()
    assert lamp.mode is None
    assert lamp.segments == [(100, (0, 255, 0))] * MODEL.commands.segments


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
