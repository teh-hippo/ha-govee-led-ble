"""Effect Studio through the fake H617A: Apply, apply_custom_effect, Live and its cancellation."""

import asyncio
from datetime import timedelta
from pathlib import Path
from typing import Any

from homeassistant.util.dt import utcnow
from pytest_homeassistant.common import async_fire_time_changed

from custom_components.ha_govee_led_ble.models import catalogue
from custom_components.ha_govee_led_ble.protocol.transport import QUERY_PREFIX
from custom_components.ha_govee_led_ble.studio import LIVE_IDLE_SECONDS
from tests.fake_lamp import SEGMENTS, WHITE, Domain
from tests.studio_client import ENTITY, apply_custom_effect, saved, ws

PAINT = {
    "kind": "h617a_painted",
    "effect": "clockwise",
    "speed": 50,
    "brightness": 80,
    "segments": [[255, 0, 0]] * 3 + [None] * 12,
}
FADE = {"kind": "h617a_single", "family": 0, "variant": 0, "speed": 50, "palette": [[0, 0, 255]]}
SESSION = "00000000-0000-4000-8000-00000000000a"


async def test_apply_custom_effect_uploads_activates_and_confirms(hass, setup_entry, lamp, hass_ws_client) -> None:
    await setup_entry()
    client = await hass_ws_client(hass)
    item = await saved(client, "Red chase", PAINT)

    mark = len(lamp.written)
    record = await apply_custom_effect(hass, effect="red chase")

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
    assert devices["result"]["devices"][0]["active_state"]["matched_operation_id"] == record["operation_id"]


async def test_a_saved_effect_is_listed_and_selected_from_the_light(hass, setup_entry, lamp, hass_ws_client) -> None:
    await setup_entry()
    client = await hass_ws_client(hass)
    await saved(client, "Red chase", PAINT)
    assert "Red chase" in hass.states.get(ENTITY).attributes["effect_list"]  # the library change reached the light

    await hass.services.async_call("light", "turn_on", {"entity_id": ENTITY, "effect": "red chase"}, blocking=True)

    assert lamp.mode == bytes.fromhex("0a2003")  # the painted DIY code, 800, runs
    assert hass.states.get(ENTITY).attributes["effect"] == "Red chase"


async def test_a_scene_chosen_from_the_light_is_named_as_itself_after_a_saved_copy(
    hass, setup_entry, lamp, hass_ws_client
) -> None:
    lamp.power = True
    await setup_entry()
    client = await hass_ws_client(hass)
    template = {"sku": "H617A", "scene_id": 1013, "effect_id": 11836}  # Forest
    item = await saved(client, "My forest", {"kind": "scene_builtin", "template": template, "speed_index": None})
    await apply_custom_effect(hass, ENTITY, effect_id=item["id"])
    assert hass.states.get(ENTITY).attributes["effect"] == "My forest"

    await hass.services.async_call("light", "turn_on", {"entity_id": ENTITY, "effect": "Forest"}, blocking=True)

    assert hass.states.get(ENTITY).attributes["effect"] == "Forest"


async def test_apply_is_not_confirmed_without_an_activation_reply(
    hass, setup_entry, lamp, quick_reads, hass_ws_client
) -> None:
    entry = await setup_entry()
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


async def test_a_diy_consent_for_another_light_is_refused(hass, setup_entry, lamp, hass_ws_client) -> None:
    entry = await setup_entry()
    client = await hass_ws_client(hass)
    item = await saved(client, "Blue fade", FADE)
    consent = {"config_entry_id": "another light", "model": "H617A", "destination": 24, "minimum": 0}
    consent |= {"maximum": 0xFFFF, "route": "any", "authority": "any", "overwrite_confirmed": True}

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


async def live(client: Any, entry: Any, sequence: int, content: dict[str, Any]) -> Any:
    return await ws(
        client,
        "preview/apply_snapshot",
        session_id=SESSION,
        sequence=sequence,
        config_entry_id=entry.entry_id,
        updated_at="2026-12-01T00:00:00+00:00",
        name="Draft",
        content=content,
    )


async def test_live_then_cancel_restores_the_static_appearance(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power, lamp.brightness = True, 60
    lamp.segments = [(100, (0, 255, 0))] * 7 + [(50, WHITE)] * 8
    entry = await setup_entry()
    client = await hass_ws_client(hass)

    assert (await live(client, entry, 1, FADE))["success"]
    assert (await live(client, entry, 2, PAINT))["success"]
    await hass.async_block_till_done()
    assert lamp.mode == bytes.fromhex("0a2003")  # the newer Live content runs

    cancelled = await ws(client, "preview/cancel", session_id=SESSION)
    await hass.async_block_till_done()

    assert [device["outcome"] for device in cancelled["result"]["devices"]] == ["restored"]
    assert lamp.mode is None
    assert lamp.segments == [(100, (0, 255, 0))] * 7 + [(50, WHITE)] * 8
    assert (lamp.power, lamp.brightness) == (True, 60)


async def test_a_failed_live_write_is_still_put_back(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    lamp.segments = [(100, (0, 255, 0))] * SEGMENTS
    entry = await setup_entry()
    client = await hass_ws_client(hass)
    assert (await live(client, entry, 1, PAINT))["success"]
    await hass.async_block_till_done()
    lamp.uploads = "refused"
    assert (await live(client, entry, 2, FADE))["success"]
    await hass.async_block_till_done()

    cancelled = await ws(client, "preview/cancel", session_id=SESSION)

    assert [device["outcome"] for device in cancelled["result"]["devices"]] == ["restored"]
    assert lamp.mode is None
    assert lamp.segments == [(100, (0, 255, 0))] * SEGMENTS


async def test_cancel_starts_again_the_scene_the_lamp_ran(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    entry = await setup_entry()
    client = await hass_ws_client(hass)
    await hass.services.async_call("light", "turn_on", {"entity_id": ENTITY, "effect": "Forest"}, blocking=True)
    running = lamp.mode
    assert (await live(client, entry, 1, PAINT))["success"]
    await hass.async_block_till_done()
    assert lamp.mode != running

    cancelled = await ws(client, "preview/cancel", session_id=SESSION)

    assert [device["outcome"] for device in cancelled["result"]["devices"]] == ["restored"]
    assert lamp.mode == running
    assert hass.states.get(ENTITY).attributes["effect"] == "Forest"


async def test_live_runs_only_while_the_light_is_on(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = False
    entry = await setup_entry()
    client = await hass_ws_client(hass)
    mark = len(lamp.written)

    assert (await live(client, entry, 1, PAINT))["success"]
    await hass.async_block_till_done()

    assert not [frame for frame in lamp.written[mark:] if frame[0] != QUERY_PREFIX]
    cancelled = await ws(client, "preview/cancel", session_id=SESSION)
    assert [device["outcome"] for device in cancelled["result"]["devices"]] == ["not_written"]


async def test_a_foreground_control_supersedes_live(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    entry = await setup_entry()
    client = await hass_ws_client(hass)
    await live(client, entry, 1, PAINT)
    await hass.async_block_till_done()

    await hass.services.async_call("light", "turn_on", {"entity_id": ENTITY, "rgb_color": (0, 0, 255)}, blocking=True)
    cancelled = await ws(client, "preview/cancel", session_id=SESSION)

    assert [device["outcome"] for device in cancelled["result"]["devices"]] == ["superseded"]
    assert {rgb for _level, rgb in lamp.segments} == {(0, 0, 255)}  # the newer owner's colour stays


async def test_an_abandoned_live_session_restores_the_light(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power, lamp.brightness = True, 60
    lamp.segments = [(100, (0, 255, 0))] * SEGMENTS
    entry = await setup_entry()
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
    assert lamp.segments == [(100, (0, 255, 0))] * SEGMENTS


def _on_event_loop() -> bool:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


async def test_no_model_file_is_read_on_the_event_loop(hass, setup_entry, hass_ws_client, monkeypatch) -> None:
    for loader in (catalogue.raw_catalogue, catalogue.scenes, catalogue.catalogue, catalogue.studio):
        loader.cache_clear()
    on_loop: list[str] = []
    read_text = Path.read_text

    def read(path: Path, *args: Any, **kwargs: Any) -> str:
        if path.is_relative_to(catalogue.MODELS_DIR) and _on_event_loop():
            on_loop.append(f"{path.parent.name}/{path.name}")
        return read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read)
    entry = await setup_entry()
    client = await hass_ws_client(hass)
    for command in ({"type": "custom/catalogue"}, {"type": "scene/catalogue/list", "config_entry_id": entry.entry_id}):
        assert (await ws(client, command.pop("type"), **command))["success"]  # every model's files, and this lamp's

    assert on_loop == []
