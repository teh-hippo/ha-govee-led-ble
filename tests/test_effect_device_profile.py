"""Device-scoped AA40 geometry through public Effect Studio paths."""

from contextlib import contextmanager
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError

from custom_components.ha_govee_led_ble.const import DOMAIN, EFFECT_FAMILY_MUSIC, ReadDomain, get_profile
from custom_components.ha_govee_led_ble.coordinator import GoveeBLECoordinator
from custom_components.ha_govee_led_ble.coordinator_refresh import DEFAULT_REFRESH_REQUEST
from custom_components.ha_govee_led_ble.effect_backend import EffectBackend
from custom_components.ha_govee_led_ble.effect_catalogue import MODEL_EFFECT_CATALOGUES, resolve_catalogue_template
from custom_components.ha_govee_led_ble.effect_compiler import compile_application
from custom_components.ha_govee_led_ble.effect_deployments import DeploymentPhase, ObservationConfidence
from custom_components.ha_govee_led_ble.effect_domain import LibraryItem, MusicProfile, effect_content_to_dict
from custom_components.ha_govee_led_ble.effect_preview import PreviewPhase, PreviewWriteDisposition
from custom_components.ha_govee_led_ble.effect_runtime import async_apply_compiled_profile, compiled_observation
from custom_components.ha_govee_led_ble.effect_selector import compatible_saved_effects
from custom_components.ha_govee_led_ble.effect_template_defaults import CatalogueTemplateDefault
from custom_components.ha_govee_led_ble.effect_websocket import (
    WS_APPLY,
    WS_APPLY_SNAPSHOT,
    WS_DEVICE,
    WS_DEVICE_SUBSCRIBE,
    WS_TEMPLATE_DEFAULT_GET,
)
from custom_components.ha_govee_led_ble.effect_websocket_payloads import item_summary
from custom_components.ha_govee_led_ble.generated_protocol_adapter import build_brightness, table_kelvin_rgb
from custom_components.ha_govee_led_ble.light import GoveeBLELight
from custom_components.ha_govee_led_ble.music_commands import music_body_parameters, prepare_music_profile_writes
from custom_components.ha_govee_led_ble.music_semantics import music_variant
from custom_components.ha_govee_led_ble.protocol_music_params import music_default_palette
from tests.coordinator_test_support import _packet
from tests.test_effect_preview import _manager, _open
from tests.test_effect_websocket import _setup_backend
from tests.test_h6099_music import frame
from tests.test_music_commands import _music_transport as _transport


@contextmanager
def _music_transport(coordinator):
    async def refresh(request=DEFAULT_REFRESH_REQUEST):
        # Fresh preflight replies, without turning optimistic writes into observations.
        if not (request.refresh_all or ReadDomain.BRIGHTNESS in (request.required_domains or frozenset())):
            return True
        for prefix in (f"aa01{int(coordinator.is_on):02x}", "aa0464", "aa0515000000"):
            coordinator._notify_callback(None, bytearray(frame(prefix)))
        return True

    async def segments(**kwargs):
        for group in range(1, 5):
            coordinator._notify_callback(None, bytearray(frame(f"aaa5{group:02x}" + "64ffffff" * 4)))
        return True

    with (
        _transport(coordinator) as physical,
        patch.object(coordinator, "refresh_state", AsyncMock(side_effect=refresh)),
        patch.object(coordinator, "async_refresh_segments", AsyncMock(side_effect=segments)),
    ):
        yield physical


def _item(kind):
    profile = replace(get_profile("H6099"), physical_ic_count=60)
    content = (
        resolve_catalogue_template("H6099", "template:paint", profile=profile).content
        if kind == "paint"
        else MusicProfile("H6099", "piano_keys", 42, parameters={"key_count": 18})
    )
    return LibraryItem.new("Device geometry", content)


def _device(hass):
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H6099", configuration_url="test")
    coordinator.profile = replace(coordinator.profile, physical_ic_count=60)
    return coordinator


@pytest.mark.parametrize("kind", ["paint", "music"])
def test_compilation_and_saved_eligibility_are_device_scoped(kind):
    registry = get_profile("H6099")
    profile = replace(registry, physical_ic_count=60)
    item = _item(kind)
    compiled = compile_application(item, "H6099", profile=profile)
    assert compiled.physical_ic_count == 60
    assert compiled.progress_total > 1
    assert compatible_saved_effects((item,), "H6099", profile=profile) == (item,)
    assert compatible_saved_effects((item,), "H6099") == ()
    assert get_profile("H6099") is registry and registry.physical_ic_count is None
    assert item_summary(item).get("model") == ("H6099" if kind == "music" else None)
    if kind == "music":
        with pytest.raises(TypeError):
            compiled.parameters["key_count"] = 20
        assert compiled_observation(compiled, profile=profile) == (
            {"is_on": True, "music_mode": "piano_keys", "music_sensitivity": 42},
            ObservationConfidence.MODE_MATCH,
        )


@pytest.mark.parametrize("kind", ["paint", "music"])
@pytest.mark.parametrize("saved", [False, True])
async def test_public_saved_and_snapshot_apply_use_effective_profile(hass, kind, saved):
    backend = await EffectBackend.async_create(hass)
    coordinator = _device(hass)
    item = _item(kind)
    compiled = compile_application(item, coordinator.model, profile=coordinator.profile)
    if saved:
        await backend.library.async_create(item)
    with (
        _music_transport(coordinator) as physical,
        patch.object(coordinator, "_encryption", None),
        patch.object(coordinator, "async_observe_effect", AsyncMock(return_value=True)),
    ):
        if saved:
            result = await backend.application.async_apply_saved_effect(
                backend.engine,
                coordinator,
                item_id=str(item.id),
                config_entry_id="entry-a",
                updated_at="2026-09-15T00:00:00Z",
                expected_version=1,
            )
        else:
            result = await backend.engine.async_apply_snapshot(
                coordinator,
                item,
                config_entry_id="entry-a",
                updated_at="2026-09-15T00:00:00Z",
            )
        assert result.phase is DeploymentPhase.CONFIRMED
        assert [call.args[1] for call in physical.await_args_list][-len(compiled.packets) :] == list(compiled.packets)
    assert coordinator._field_revisions == {
        "is_on": 1,
        "brightness_pct": 1,
        "color_mode": 1,
        "rgb_color": 1,
        "effect": 1,
        "segment_colors": 1,
        "segment_brightness": 1,
    }
    assert coordinator._domain_revisions == {
        ReadDomain.POWER: 1,
        ReadDomain.BRIGHTNESS: 1,
        ReadDomain.COLOUR_MODE: 1,
        ReadDomain.SEGMENTS: 4,
    }
    if kind == "music":
        assert coordinator.capture_effect_control_state().music_parameters == {"key_count": 18, "gradient": False}


@pytest.mark.parametrize("kind", ["paint", "music"])
@pytest.mark.parametrize("count", [None, 14])
@pytest.mark.parametrize("stage", ["refresh", "connect"])
async def test_committed_apply_fails_closed_when_geometry_changes(hass, kind, count, stage):
    backend = await EffectBackend.async_create(hass)
    coordinator = _device(hass)
    with _music_transport(coordinator) as physical, patch.object(coordinator, "_encryption", None):
        refresh = coordinator.refresh_state.side_effect

        async def change(request=DEFAULT_REFRESH_REQUEST):
            coordinator.profile = replace(coordinator.profile, physical_ic_count=count)
            return coordinator._client if stage == "connect" else await refresh(request)

        (coordinator.refresh_state if stage == "refresh" else coordinator._ensure_connected).side_effect = change
        with pytest.raises(ValueError, match="Physical IC count changed"):
            await backend.engine.async_apply_snapshot(
                coordinator,
                _item(kind),
                config_entry_id="entry-a",
                updated_at="2026-09-15T00:00:00Z",
            )
        physical.assert_not_awaited()
    assert backend.deployments.snapshot().records[-1].phase is DeploymentPhase.FAILED


@pytest.mark.parametrize("kind", ["paint", "music"])
@pytest.mark.parametrize("stage", ["unchanged", "preflight", "write"])
async def test_preview_rechecks_geometry_after_preflight_and_at_write(hass, monkeypatch, kind, stage):
    coordinator = _device(hass)
    events = []
    manager, _ = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    session = _open(manager, owner, events)
    with _music_transport(coordinator) as physical, patch.object(coordinator, "_encryption", None):

        async def preflight(**kwargs):
            if stage == "preflight":
                coordinator.profile = replace(coordinator.profile, physical_ic_count=None)

        async def connect():
            if stage == "write":
                coordinator.profile = replace(coordinator.profile, physical_ic_count=14)
            return coordinator._client

        monkeypatch.setattr(coordinator, "async_preview_preflight", AsyncMock(side_effect=preflight))
        monkeypatch.setattr(coordinator, "async_observe_effect", AsyncMock(return_value=True))
        coordinator._ensure_connected.side_effect = connect
        if stage == "write" and kind == "music":
            original_write = coordinator.async_preview_write

            async def changed_write(*args, **kwargs):
                coordinator.profile = replace(coordinator.profile, physical_ic_count=14)
                await original_write(*args, **kwargs)

            monkeypatch.setattr(coordinator, "async_preview_write", changed_write)
        await manager.async_queue_snapshot(
            session_id=session,
            owner=owner,
            config_entry_id="entry-a",
            sequence=1,
            updated_at="2026-09-15T00:00:00Z",
            item=_item(kind),
        )
        await manager.async_wait_idle("entry-a")
        if stage == "unchanged":
            assert events[-1].phase is PreviewPhase.CONFIRMED
            assert physical.await_count > 2
        else:
            assert events[-1].phase is PreviewPhase.FAILED
            physical.assert_not_awaited()
            if stage == "preflight":
                assert events[-1].write_disposition is PreviewWriteDisposition.NOT_STARTED
    await manager.async_shutdown()


async def test_music_geometry_change_between_packets_stops_upload_without_observations(hass):
    coordinator = _device(hass)
    compiled = compile_application(_item("music"), coordinator.model, profile=coordinator.profile)
    with _music_transport(coordinator) as physical, patch.object(coordinator, "_encryption", None):

        async def transmit(*args, **kwargs):
            coordinator.profile = replace(coordinator.profile, physical_ic_count=None)

        physical.side_effect = transmit
        with pytest.raises(ValueError, match="Physical IC count changed"):
            await async_apply_compiled_profile(coordinator, compiled)
        assert physical.await_count == 1
    assert coordinator.music_mode == "off"
    assert coordinator._field_revisions == {} and coordinator._domain_revisions == {}


async def test_selector_only_request_is_not_silently_expanded_after_aa40(hass):
    coordinator = _device(hass)
    compiled = compile_application(LibraryItem.new("Piano", MusicProfile("H6099", "piano_keys", 42)), "H6099")
    assert len(compiled.packets) == 2
    with _music_transport(coordinator) as physical:
        with pytest.raises(ValueError, match="Physical IC count changed"):
            await async_apply_compiled_profile(coordinator, compiled)
        physical.assert_not_awaited()


async def test_music_rejects_unknown_static_state_before_power_or_companion_writes(hass):
    coordinator = _device(hass)
    coordinator._pre_mode_snapshot = None
    compiled = compile_application(
        LibraryItem.new("Bloom", MusicProfile("H6099", "bloom", 42, calm=True)),
        "H6099",
        profile=coordinator.profile,
    )
    with (
        _music_transport(coordinator) as physical,
        patch.object(coordinator, "_encryption", None),
        patch.object(
            coordinator,
            "async_prepare_static_baseline",
            GoveeBLECoordinator.async_prepare_static_baseline.__get__(coordinator),
        ),
    ):
        with pytest.raises(HomeAssistantError) as error:
            await async_apply_compiled_profile(coordinator, compiled)
        assert error.value.translation_key == "recovery_not_ready"
        physical.assert_not_awaited()
    assert coordinator._pre_mode_snapshot is None
    assert coordinator._field_revisions == {} and coordinator._domain_revisions == {}


@pytest.mark.parametrize("saved", [False, True])
async def test_websocket_apply_and_device_payload_use_aa40(hass, hass_ws_client, monkeypatch, saved):
    backend = await _setup_backend(hass)
    coordinator = _device(hass)
    entry = SimpleNamespace(
        entry_id="entry-a",
        unique_id=coordinator.address,
        domain=DOMAIN,
        title="Device",
        options={},
        state=ConfigEntryState.LOADED,
        runtime_data=coordinator,
    )
    monkeypatch.setattr(hass.config_entries, "async_get_entry", lambda _: entry)
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": WS_DEVICE, "config_entry_id": entry.entry_id})
    response = await client.receive_json()
    device = response["result"]["device"]
    assert device["physical_ic_count"] == 60 and device["segment_count"] == 14
    settings = device["music_settings"]
    assert settings["piano_keys"]["parameters"]["key_count"] == {
        "kind": "number",
        "default": 18,
        "min": 9,
        "max": 36,
        "options": [],
    }
    assert settings["rhythm"]["colour"] is True and settings["bloom"]["colour"] is False
    assert MODEL_EFFECT_CATALOGUES["H6099"].to_dict()["music_settings"]["piano_keys"]["parameters"] == {}
    await client.send_json_auto_id(
        {"type": WS_TEMPLATE_DEFAULT_GET, "config_entry_id": entry.entry_id, "template_id": "template:paint"}
    )
    response = await client.receive_json()
    assert len(response["result"]["content"]["segments"]) == 60
    item = _item("music")
    await backend.library.async_create(item)
    message = {"config_entry_id": entry.entry_id, "updated_at": "2026-09-15T00:00:00Z"}
    message.update(
        {"type": WS_APPLY, "item_id": str(item.id), "expected_version": 1}
        if saved
        else {"type": WS_APPLY_SNAPSHOT, "name": item.name, "content": effect_content_to_dict(item.content)}
    )
    with (
        _music_transport(coordinator) as physical,
        patch.object(coordinator, "_encryption", None),
        patch.object(coordinator, "async_observe_effect", AsyncMock(return_value=True)),
    ):
        await client.send_json_auto_id(message)
        response = await client.receive_json()
        assert response["success"] is True, response
        assert response["result"]["deployment"]["phase"] == "confirmed"
        assert physical.await_count == 4


@pytest.fixture
async def h612a_studio(hass, monkeypatch):
    backend = await _setup_backend(hass)
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H612A", configuration_url=None)
    physical = MagicMock(is_connected=True, start_notify=AsyncMock(), disconnect=AsyncMock())
    coordinator._client = physical
    await coordinator._start_notify()
    coordinator.pact_type, coordinator.pact_code = 1, 2
    coordinator._confirmed_identity_fields.add("pact")
    coordinator._observe_identity_field("fw_version", "1.03.01")
    coordinator._observe_identity_field("hw_version", "3.05.00")
    coordinator._resolve_device_profile()
    receive = physical.start_notify.await_args.args[1]
    entry = SimpleNamespace(
        entry_id="entry-a",
        unique_id=coordinator.address,
        domain=DOMAIN,
        title="Device",
        options={},
        state=ConfigEntryState.LOADED,
        runtime_data=coordinator,
    )
    monkeypatch.setattr(hass.config_entries, "async_get_entry", lambda _: entry)
    yield backend, coordinator, physical, receive, entry
    await coordinator.disconnect()


async def test_studio_subscription_revises_compatibility_on_same_count_confirmation(hass, hass_ws_client, h612a_studio):
    backend, coordinator, physical, receive, entry = h612a_studio
    content = MusicProfile("H612A", "piano_keys", 42, parameters={"key_count": 12})
    item = LibraryItem.new("Piano Keys", content)
    await backend.library.async_create(item)
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": WS_DEVICE_SUBSCRIBE, "config_entry_id": entry.entry_id})
    assert (await client.receive_json())["success"]
    before = (await client.receive_json())["event"]["device"]
    before_generations = (coordinator._profile_generation, coordinator._authorization_generation)
    assert before["physical_ic_count"] == 20
    assert before["effect_compatibilities"][str(item.id)]["state"] == "geometry_pending"

    receive(None, bytearray(_packet(0xAA, 0x40, [0, 20])))
    confirmed = (await client.receive_json())["event"]["device"]
    assert confirmed["effect_compatibilities"][str(item.id)]["state"] == "compatible"
    assert confirmed["compatibility_revision"] != before["compatibility_revision"]
    assert (coordinator._profile_generation, coordinator._authorization_generation) == before_generations

    async def disconnect():
        physical.is_connected = False

    physical.disconnect.side_effect = disconnect
    await coordinator._disconnect_locked(planned_release=True)
    retired = (await client.receive_json())["event"]["device"]
    assert retired["effect_compatibilities"][str(item.id)]["state"] == "geometry_pending"
    assert retired["compatibility_revision"] != confirmed["compatibility_revision"]


@pytest.mark.parametrize("saved", [False, True])
async def test_committed_studio_apply_qualifies_pending_music_geometry(
    hass, hass_ws_client, h612a_studio, saved, monkeypatch
):
    backend, coordinator, physical, receive, entry = h612a_studio
    content = MusicProfile("H612A", "piano_keys", 42, parameters={"key_count": 9})
    item = LibraryItem.new("Piano Keys", content)
    if saved:
        await backend.library.async_create(item)
    client = await hass_ws_client(hass)
    message = {"config_entry_id": entry.entry_id, "updated_at": "2026-09-15T00:00:00Z"}
    message.update(
        {"type": WS_APPLY, "item_id": str(item.id), "expected_version": 1}
        if saved
        else {"type": WS_APPLY_SNAPSHOT, "name": item.name, "content": effect_content_to_dict(item.content)}
    )
    handoff = AsyncMock(return_value=SimpleNamespace(to_public_dict=lambda: {}))
    monkeypatch.setattr(backend.engine, "async_apply_saved" if saved else "async_apply_snapshot", handoff)
    physical.write_gatt_char = AsyncMock()
    await client.send_json_auto_id(
        {"type": WS_DEVICE, "config_entry_id": entry.entry_id, "content": effect_content_to_dict(item.content)}
    )
    assert (await client.receive_json())["result"]["compatibility"]["state"] == "geometry_pending"
    physical.write_gatt_char.assert_not_awaited()

    installed = None

    async def write(_uuid, packet, **_kwargs):
        assert packet[:2] == b"\xaa\x40"
        if installed is not None:
            receive(None, bytearray(_packet(0xAA, 0x40, [0, installed])))

    physical.write_gatt_char.side_effect = write
    if saved:
        await client.send_json_auto_id({**message, "live": True})
        assert not (await client.receive_json())["success"]
        handoff.assert_not_awaited()
        physical.write_gatt_char.assert_not_awaited()

    await client.send_json_auto_id(message)
    response = await client.receive_json()
    assert not response["success"]
    assert response["error"]["code"] == "geometry_not_ready"
    handoff.assert_not_awaited()
    physical.write_gatt_char.assert_awaited_once()

    installed = 12
    physical.write_gatt_char.reset_mock()
    await client.send_json_auto_id(message)
    assert (await client.receive_json())["success"]
    assert handoff.await_args.kwargs["compiled"].parameters["key_count"] == 9
    assert handoff.await_args.kwargs["compiled"].physical_ic_count == 12
    physical.write_gatt_char.assert_awaited_once()

    receive(None, bytearray(_packet(0xAA, 0x40, [0, 20])))
    handoff.reset_mock()
    physical.write_gatt_char.reset_mock()
    await client.send_json_auto_id(message)
    response = await client.receive_json()
    assert not response["success"]
    assert response["error"]["code"] == "unsupported_model"
    handoff.assert_not_awaited()
    physical.write_gatt_char.assert_not_awaited()


async def test_studio_piano_keys_default_uses_confirmed_count(hass, hass_ws_client, h612a_studio, monkeypatch):
    _, coordinator, physical, receive, entry = h612a_studio

    client = await hass_ws_client(hass)
    item = LibraryItem.new("Piano Keys", MusicProfile("H612A", "piano_keys", 42))
    rgb = table_kelvin_rgb(4000)

    async def write(_uuid, packet, **_kwargs):
        if packet[0] == 0xAA and packet[1] in (0x01, 0x04, 0x05, 0x40, 0xA5):
            body = {0x01: [1], 0x04: [42], 0x05: [0x15, 0, 0x0F, 0xA0], 0x40: [0, 12]}
            reply = body.get(packet[1], [packet[2], *([100, *rgb] * (4 if packet[2] == 1 else 2))])
            receive(None, bytearray(_packet(0xAA, packet[1], reply)))
        elif packet[:2] == b"\xa3\xff":
            receive(None, bytearray(frame("a3413400")))

    physical.write_gatt_char = AsyncMock(side_effect=write)
    monkeypatch.setattr(coordinator, "async_observe_effect", AsyncMock(return_value=True))
    await client.send_json_auto_id(
        {
            "type": WS_APPLY_SNAPSHOT,
            "config_entry_id": entry.entry_id,
            "updated_at": "2026-09-15T00:00:00Z",
            "name": item.name,
            "content": effect_content_to_dict(item.content),
        }
    )
    response = await client.receive_json()
    assert response["success"], response
    assert coordinator.effect_authorization_profile.physical_ic_count == 12
    assert coordinator.music_piano_key_count == 12
    packets = [call.args[1] for call in physical.write_gatt_char.await_args_list]
    assert packets[0][:2] == b"\xaa\x40"
    assert any(packet[:4] == b"\x33\x05\x13\x34" for packet in packets)


@pytest.mark.parametrize("saved", [False, True])
@pytest.mark.parametrize("reconnect", [False, True])
async def test_light_selector_and_template_default_guard_geometry(hass, saved, reconnect):
    backend = await EffectBackend.async_create(hass)
    coordinator = _device(hass)
    coordinator.effect_families = frozenset({EFFECT_FAMILY_MUSIC})
    item = _item("music")
    if saved:
        await backend.library.async_create(item)
    else:
        await backend.template_defaults.async_set(
            CatalogueTemplateDefault(
                config_entry_id="entry-a",
                model="H6099",
                template_id="template:music:piano_keys",
                updated_at="2026-09-15T00:00:00Z",
                content=item.content,
            )
        )
    light = GoveeBLELight(coordinator, config_entry_id="entry-a", effect_backend=backend)
    light.hass = hass
    light.async_write_ha_state = lambda: None
    name = item.name if saved else "Music: Piano Keys"
    if saved:
        assert item.name in light.effect_list
    with (
        _music_transport(coordinator) as physical,
        patch.object(coordinator, "_encryption", None),
        patch.object(coordinator, "async_observe_effect", AsyncMock(return_value=True)),
    ):
        coordinator.refresh_state.return_value = True
        if reconnect:

            async def connect():
                coordinator.profile = replace(coordinator.profile, physical_ic_count=None)
                return coordinator._client

            coordinator._ensure_connected.side_effect = connect
            with pytest.raises(HomeAssistantError):
                await light.async_turn_on(effect=name)
            physical.assert_not_awaited()
        else:
            await light.async_turn_on(effect=name)
            assert coordinator.music_piano_key_count == 18
            assert physical.await_count >= 4


@pytest.mark.parametrize("parameters_only", [False, True])
async def test_native_music_rechecks_count_at_connection(hass, parameters_only):
    coordinator = _device(hass)
    coordinator.music_mode = "piano_keys"
    coordinator._music_palette = ("piano_keys", music_default_palette(music_variant(coordinator.profile, 0x34)))
    compiled = compile_application(_item("music"), coordinator.model, profile=coordinator.profile)
    coordinator._music_body = prepare_music_profile_writes(
        "H6099", "piano_keys", 42, None, False, compiled.parameters, profile=coordinator.profile
    ).body
    with _music_transport(coordinator) as physical, patch.object(coordinator, "_encryption", None):

        async def connect():
            coordinator.profile = replace(coordinator.profile, physical_ic_count=None)
            return coordinator._client

        coordinator._ensure_connected.side_effect = connect
        with pytest.raises(ValueError, match="Physical IC count changed"):
            if parameters_only:
                await coordinator.async_apply_music_params(0x34, parameters={"key_count": 20})
            else:
                await coordinator.async_select_music_slug("piano_keys")
        physical.assert_not_awaited()


async def test_recovery_uses_device_scoped_music_parameters(hass):
    coordinator = _device(hass)
    compiled = compile_application(_item("music"), coordinator.model, profile=coordinator.profile)
    writes = prepare_music_profile_writes(
        "H6099", "piano_keys", 42, None, False, compiled.parameters, profile=coordinator.profile
    )
    assert writes.body is not None
    body = writes.body[1]
    state = replace(
        coordinator.capture_effect_control_state(),
        mode="music",
        is_on=True,
        music_mode="piano_keys",
        music_sensitivity=42,
        music_parameters={"key_count": 18, "gradient": False},
        music_palette=music_default_palette(music_variant(coordinator.profile, 0x34)),
        music_body=body,
    )
    with _music_transport(coordinator) as physical, patch.object(coordinator, "_encryption", None):
        coordinator.refresh_state.return_value = True
        assert not await coordinator.async_restore_effect_control_state(state, overwritten_diy_code=None)
        assert [call.args[1] for call in physical.await_args_list] == [
            build_brightness(state.brightness_pct, "H6099"),
            *compiled.packets,
        ]
    assert coordinator.music_body == body
    assert music_body_parameters(body, "piano_keys", profile=coordinator.profile) == {
        "key_count": 18,
        "gradient": False,
    }
    assert coordinator._field_revisions == {} and coordinator._domain_revisions == {}
