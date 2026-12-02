"""Ephemeral Effect Studio preview workers."""

from __future__ import annotations

import asyncio
import logging
from contextlib import nullcontext
from dataclasses import replace
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from aiotools import VirtualClock
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from custom_components.ha_govee_led_ble.const import DOMAIN, EFFECT_FAMILY_SCENES, get_profile
from custom_components.ha_govee_led_ble.control_arbiter import BLEControlArbiter, ControlIntent, async_control_intent
from custom_components.ha_govee_led_ble.coordinator import GoveeBLECoordinator
from custom_components.ha_govee_led_ble.coordinator_base import EffectRecoveryOutcome, RetainedSceneBody
from custom_components.ha_govee_led_ble.coordinator_refresh import DEFAULT_REFRESH_REQUEST, RefreshRequest
from custom_components.ha_govee_led_ble.effect_active_workspace import (
    ActiveEffectWorkspaceRepository,
)
from custom_components.ha_govee_led_ble.effect_catalogue import (
    MODEL_EFFECT_CATALOGUES,
    WORKSHOP_PROTOCOL_FIXTURES,
    resolve_catalogue_template,
)
from custom_components.ha_govee_led_ble.effect_compiler import (
    DIY_ACK_EVIDENCE,
    CompiledEffect,
    CompiledMusicProfile,
    CompiledVideoProfile,
    compile_application,
)
from custom_components.ha_govee_led_ble.effect_deployments import (
    ObservationConfidence,
    PriorControlState,
)
from custom_components.ha_govee_led_ble.effect_diagnostics import EffectDiagnosticHistory
from custom_components.ha_govee_led_ble.effect_domain import (
    BuiltinScene,
    CatalogueRef,
    EffectContent,
    LibraryItem,
    MusicProfile,
    NativeEffect,
    Origin,
    PaletteDiyEffect,
    RelativeBrightness,
    SingleEffect,
    SourceKind,
    StaticRgbComposition,
    TypedSingleDiyEffect,
    VideoProfile,
)
from custom_components.ha_govee_led_ble.effect_identity import EffectDeviceCache, ObservedDeviceState
from custom_components.ha_govee_led_ble.effect_limits import MAX_EFFECT_NAME_LENGTH
from custom_components.ha_govee_led_ble.effect_preview import (
    EffectPreviewManager,
    PreviewCancellation,
    PreviewCancellationOutcome,
    PreviewError,
    PreviewHealthPhase,
    PreviewHealthStatus,
    PreviewOwnershipError,
    PreviewPhase,
    PreviewSequenceError,
    PreviewSessionNotFoundError,
    PreviewShutdownError,
    PreviewStatus,
    PreviewWriteDisposition,
    _live_video_recovery_updates,
)
from custom_components.ha_govee_led_ble.effect_runtime import (
    EffectRestorationError,
    async_prepare_effect_control_state,
    resolve_diy_code,
)
from custom_components.ha_govee_led_ble.effect_scene_defaults import (
    NativeSceneDefault,
    NativeSceneDefaultRepository,
)
from custom_components.ha_govee_led_ble.effect_template_defaults import CatalogueTemplateDefaultRepository
from custom_components.ha_govee_led_ble.generated_protocol_adapter import (
    build_blank_screen,
    build_blank_screen_query,
    build_hdmi_input,
    build_power,
    build_relative_brightness,
    build_video_mode,
    build_white_balance,
)
from custom_components.ha_govee_led_ble.layered_scene_decoder import decode_catalogue_layered_scene
from custom_components.ha_govee_led_ble.native_scenes import encode_authored_scene_body, resolve_native_scene_body
from custom_components.ha_govee_led_ble.palette_scene_decoder import decode_catalogue_palette_scene
from custom_components.ha_govee_led_ble.protocol_core import MusicBody
from custom_components.ha_govee_led_ble.scenes import SCENE_ENTRIES, SceneEntry, scene_selector_code
from custom_components.ha_govee_led_ble.transport import reassemble_a3, xor_checksum
from tests.coordinator_test_support import approve_diy_destination_operation, frame
from tests.storage_test_double import InMemoryVersionedDocumentStore


def _item(name: str, speed: int = 50) -> LibraryItem:
    return LibraryItem.new(name, SingleEffect(0, 0, speed, ((255, 0, 0),)))


def _h6179_item(name: str = "H6179 DIY") -> LibraryItem:
    return LibraryItem.new(
        name,
        TypedSingleDiyEffect("H6179", 0, 0, 50, ((255, 0, 0),)),
    )


def _known_static_baseline(coordinator) -> PriorControlState:
    count = coordinator.profile.segment_count if coordinator.profile.supports_segments else 0
    return PriorControlState(
        "colour",
        True,
        50,
        (10, 20, 30),
        static_rgb_known=True,
        static_colour_observed=True,
        segment_colors=((10, 20, 30),) * count if count else None,
        segment_brightness=(100,) * count if count else None,
        segment_kelvin=(0,) * count if count else None,
        video_sound_effects_softness=(
            min(100, coordinator.profile.video_softness_max)
            if coordinator.profile.supports_video_sound_effects
            else None
        ),
    )


class _EffectCoordinator(SimpleNamespace):
    def async_mode_transition(self, *, purpose=None):
        return nullcontext(SimpleNamespace(current=lambda: True, require_current=lambda: None))

    async def async_admit_effect_selection(self):
        pass

    def identity_fields_confirmed(self, fields=None):
        return True

    def preview_recovery_target_available(self, state):
        return True

    def _reconcile_authorization(self):
        pass

    def _authorization_profile(self):
        return self.profile

    def _acquire_connection_lease(self, owner):
        self._connection_lease_holders.add(owner)

    def _release_connection_lease(self, owner):
        self._connection_lease_holders.discard(owner)

    @property
    def effect_authorization_profile(self):
        return self.profile


def _coordinator(*, model: str = "H617A", readable: bool = False) -> SimpleNamespace:
    profile = (
        get_profile(model)
        if readable
        else replace(get_profile(model), read_domains=frozenset(), setup_required_read_domains=frozenset())
    )
    if model == "H7020":
        profile = replace(profile, segment_count=15, physical_ic_count=15)
    coordinator = _EffectCoordinator(
        model=model,
        profile=profile,
        effect_families={EFFECT_FAMILY_SCENES},
        _control_arbiter=BLEControlArbiter(),
        is_on=False,
        effect=None,
        diy_code=None,
        music_mode="off",
        video_mode="off",
        _mode_transition=None,
        writes=[],
        async_update_listeners=MagicMock(),
        _client=None,
        _profile_generation=0,
        _notification_token=object(),
        _planned_release_generation=0,
        _recovery_invalidation_generation=0,
        _connection_lease_holders=set(),
        _pre_mode_snapshot=None,
        _physical_ic_count_confirmed=True,
    )
    if model == "H7020":
        coordinator.configured_strings = 1
        coordinator._configured_strings_confirmed = True
        coordinator._lock = asyncio.Lock()
        coordinator._ensure_connected = AsyncMock(return_value=object())
        coordinator._read_configured_strings = AsyncMock(return_value=True)
    coordinator.async_preview_preflight = AsyncMock()
    coordinator.disconnect = AsyncMock()
    coordinator.capture_effect_control_state = MagicMock(
        return_value=replace(_known_static_baseline(coordinator), is_on=False)
    )
    coordinator.async_restore_effect_control_state = AsyncMock(return_value=True)

    async def write(packet: bytes) -> None:
        coordinator.writes.append(packet)

    coordinator.async_preview_write = AsyncMock(side_effect=write)

    async def write_effect_sequence(
        packets,
        *,
        intent,
        before_write=None,
        attempt_started=None,
        progress=None,
        write_guard=None,
        final_packet=None,
        before_final=None,
        retry_allowed=None,
        require_upload_ack=False,
        upload_ack_index=None,
        writer=None,
    ) -> None:
        del require_upload_ack, upload_ack_index
        active_writer = coordinator.async_preview_write if writer is None else writer
        if attempt_started is not None:
            await attempt_started(1)
        if before_write is not None:
            await before_write()
        for index, packet in enumerate(packets, start=1):
            if write_guard is not None:
                write_guard()
            await active_writer(packet)
            if progress is not None:
                await progress(index)
        if final_packet is not None:
            if before_final is not None:
                await before_final()
            await active_writer(final_packet)
            if progress is not None:
                await progress(len(packets) + 1)

    coordinator.async_write_effect_sequence = AsyncMock(side_effect=write_effect_sequence)
    coordinator.async_observe_effect = AsyncMock(return_value=True)
    coordinator.send_command = AsyncMock(side_effect=AssertionError("preview verification must not call send_command"))
    return coordinator


def _alternate_speed_index(scene: SceneEntry) -> int:
    speed = scene.speed
    assert speed is not None and speed.option_count > 1
    return (speed.default_index + 1) % speed.option_count


async def _manager(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
    coordinator: Any,
    **timing: float,
) -> tuple[EffectPreviewManager, EffectDeviceCache]:
    strict_recovery = bool(timing.pop("strict_recovery", 0))
    if not strict_recovery and not isinstance(coordinator, _EffectCoordinator):
        monkeypatch.setattr(coordinator, "preview_recovery_target_available", lambda _state: True)
    cache = EffectDeviceCache(InMemoryVersionedDocumentStore())
    await cache.async_load()
    scene_defaults = NativeSceneDefaultRepository(InMemoryVersionedDocumentStore())
    await scene_defaults.async_load()
    template_defaults = CatalogueTemplateDefaultRepository(InMemoryVersionedDocumentStore())
    await template_defaults.async_load()
    active_workspaces = ActiveEffectWorkspaceRepository(InMemoryVersionedDocumentStore())
    await active_workspaces.async_load()
    manager = EffectPreviewManager(
        hass,
        cache,
        scene_defaults,
        template_defaults,
        EffectDiagnosticHistory(),
        active_workspaces=active_workspaces,
        verify_delay=timing.get("verify_delay", 0),
        verify_timeout=timing.get("verify_timeout", 0.1),
        connect_timeout=timing.get("connect_timeout", 0.1),
        channel_idle_timeout=timing.get("channel_idle_timeout", 300),
    )
    if not strict_recovery:
        monkeypatch.setattr(
            manager,
            "_validate_preview_recovery_target",
            lambda _state, _compiled, **_kwargs: None,
        )
    entry = SimpleNamespace(
        entry_id="entry-a",
        domain=DOMAIN,
        state=ConfigEntryState.LOADED,
        runtime_data=coordinator,
    )
    monkeypatch.setattr(
        hass.config_entries,
        "async_get_entry",
        lambda entry_id: entry if entry_id == entry.entry_id else None,
    )
    return manager, cache


async def test_preview_rechecks_control_after_queueing_before_physical_write(hass, monkeypatch):
    coordinator = _coordinator()
    entered = asyncio.Event()
    release = asyncio.Event()

    async def preflight(*, timeout):
        entered.set()
        await release.wait()

    coordinator.async_preview_preflight = AsyncMock(side_effect=preflight)
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    events: list[PreviewStatus] = []
    owner = object()
    session = _open(manager, owner, events)
    permitted = True

    def control_guard() -> None:
        if not permitted:
            raise HomeAssistantError("permission revoked")

    try:
        await manager.async_queue_snapshot(
            session_id=session,
            owner=owner,
            config_entry_id="entry-a",
            sequence=1,
            updated_at="2026-11-10T00:00:00Z",
            item=LibraryItem.new("Guarded", SingleEffect(0, 0, 50, ((255, 0, 0),))),
            control_guard=control_guard,
        )
        await entered.wait()
        permitted = False
        release.set()
        await manager.async_wait_idle("entry-a")
        coordinator.async_write_effect_sequence.assert_not_awaited()
        assert events[-1].phase is PreviewPhase.FAILED
    finally:
        release.set()
        await manager.async_shutdown()


async def test_h6181_music_preview_is_written_without_attempting_selector_verification(hass, monkeypatch):
    from custom_components.ha_govee_led_ble.effect_domain import MusicProfile

    coordinator = _coordinator(model="H6181", readable=True)
    coordinator.async_observe_effect = AsyncMock(return_value=False)
    apply = AsyncMock()
    monkeypatch.setattr("custom_components.ha_govee_led_ble.effect_preview.async_apply_compiled_profile", apply)
    monkeypatch.setattr(
        "custom_components.ha_govee_led_ble.effect_preview.async_prepare_effect_control_state",
        AsyncMock(return_value=True),
    )
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    events: list[PreviewStatus] = []
    owner = object()
    session = _open(manager, owner, events)
    try:
        await manager.async_queue_snapshot(
            session_id=session,
            owner=owner,
            config_entry_id="entry-a",
            sequence=1,
            updated_at="2026-11-10T00:00:00Z",
            item=LibraryItem.new("Music", MusicProfile("H6181", "bloom", 73)),
        )
        await manager.async_wait_idle("entry-a")
        assert events[-1].phase is PreviewPhase.WRITTEN
        assert events[-1].write_disposition is PreviewWriteDisposition.COMPLETED
        apply.assert_awaited_once()
        coordinator.async_observe_effect.assert_not_awaited()
    finally:
        await manager.async_shutdown()


def test_live_red_calibration_preserves_first_three_channel_baseline() -> None:
    original = PriorControlState(
        mode="video",
        is_on=True,
        brightness_pct=50,
        rgb_color=(1, 2, 3),
        video_color_calibration=(20, 30, 40, 50),
    )
    fresh = replace(original, video_color_calibration=(70, 80, 90, 50))

    updates = _live_video_recovery_updates(
        original,
        fresh,
        {"color_calibration"},
        {"color_calibration_red"},
    )

    assert updates["video_color_calibration"] == (20, 30, 40, 50)


def test_live_static_recovery_does_not_require_movie_only_fields(hass) -> None:
    coordinator = GoveeBLECoordinator(hass, "11:22:33:44:55:66", "H8604", configuration_url=None)
    coordinator.pact_type, coordinator.pact_code = 2, 1
    coordinator._resolve_device_profile()
    coordinator.subordinate_20_version = "2.02.11"
    coordinator.subordinate_21_version = "2.01.11"
    coordinator._confirmed_identity_fields.update(frozenset({"subordinate_20_version", "subordinate_21_version"}))
    state = PriorControlState("colour", True, 50, (1, 2, 3))

    controls = EffectPreviewManager._live_video_recovery_controls(
        coordinator,
        state,
        frozenset({"capture_region", "saturation", "sound_effects", "blank_screen_policy"}),
    )

    assert controls == {"saturation", "blank_screen_policy"}


@pytest.mark.parametrize("fresh_mode", [False, True])
async def test_inline_profile_preview_uses_fresh_mode_before_independent_recovery(hass, monkeypatch, fresh_mode):
    coordinator = _coordinator(model="H605C", readable=True)
    coordinator._field_revisions = {}
    coordinator.async_read_video_setting = AsyncMock(return_value=False)
    coordinator.video_mode = "movie" if fresh_mode else "off"

    async def refresh(request=None):
        if fresh_mode:
            coordinator._field_revisions.update(
                {
                    "video_full_screen": 1,
                    "video_saturation": 1,
                    "video_sound_effects": 1,
                    "video_sound_effects_softness": 1,
                    "video_parameters": 1,
                }
            )
        return True

    coordinator.refresh_state = AsyncMock(side_effect=refresh)
    apply = AsyncMock()
    monkeypatch.setattr("custom_components.ha_govee_led_ble.effect_preview.async_apply_compiled_profile", apply)
    monkeypatch.setattr(
        "custom_components.ha_govee_led_ble.effect_preview.async_prepare_effect_control_state",
        AsyncMock(return_value=True),
    )
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    events: list[PreviewStatus] = []
    owner = object()
    session = _open(manager, owner, events)
    content = VideoProfile("H605C", "movie", True, 50, False, 50, None, RelativeBrightness(27, 48, 69, 80), None)
    try:
        await manager.async_queue_snapshot(
            session_id=session,
            owner=owner,
            config_entry_id="entry-a",
            sequence=1,
            updated_at="2026-11-09T00:00:00Z",
            item=LibraryItem.new("Complete video", content),
        )
        await manager.async_wait_idle("entry-a")
        coordinator.refresh_state.assert_awaited()
        coordinator.async_preview_write.assert_not_awaited()
        if fresh_mode:
            coordinator.async_read_video_setting.assert_not_awaited()
            apply.assert_awaited_once()
        else:
            coordinator.async_read_video_setting.assert_awaited_once_with("video_parameters")
            apply.assert_not_awaited()
            assert events[-1].phase is PreviewPhase.FAILED
            assert events[-1].write_disposition is PreviewWriteDisposition.NOT_STARTED
    finally:
        await manager.async_shutdown()


@pytest.mark.parametrize(
    ("model", "name", "code"),
    [("H7020", "Twilight", 2070), ("H6179", "Sunrise", 0)],
)
async def test_scene_preview_does_not_refresh_disposable_diy_slot(
    hass,
    monkeypatch,
    model: str,
    name: str,
    code: int,
) -> None:
    coordinator = _coordinator(model=model, readable=True)
    coordinator.is_on = True
    coordinator.effect = "existing"
    entry = next(scene for scene in SCENE_ENTRIES[model] if scene.name == name and scene.code == code)
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    events: list[PreviewStatus] = []
    owner = object()
    session = _open(manager, owner, events)
    try:
        await manager.async_queue_snapshot(
            session_id=session,
            owner=owner,
            config_entry_id="entry-a",
            sequence=1,
            updated_at="2026-10-21T00:00:00Z",
            item=LibraryItem.new(
                name,
                BuiltinScene(CatalogueRef(model, entry.scene_id, entry.effect_id)),
            ),
        )
        await manager.async_wait_idle("entry-a")

        assert events[-1].phase is PreviewPhase.CONFIRMED
        assert coordinator.writes
    finally:
        await manager.async_shutdown()


def _open(manager: EffectPreviewManager, owner: object, events: list[PreviewStatus]) -> str:
    session_id = manager.open_session(owner=owner)
    manager.subscribe(
        session_id=session_id,
        owner=owner,
        subscription_id=object(),
        listener=events.append,
    )
    return session_id


async def test_worker_preflights_all_but_writes_only_newest_pending_request(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator(readable=True)
    first_started = asyncio.Event()
    release_first = asyncio.Event()
    writes = 0

    async def write(packet: bytes) -> None:
        nonlocal writes
        writes += 1
        if writes == 1:
            first_started.set()
            await release_first.wait()
        coordinator.writes.append(packet)

    coordinator.async_preview_write.side_effect = write
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    events: list[PreviewStatus] = []
    session_id = _open(manager, owner, events)
    compiled_names: list[str] = []
    from custom_components.ha_govee_led_ble import effect_preview

    original_compile = effect_preview.compile_application

    def compile_recording(item, model, *, diy_code=None, profile=None):
        compiled_names.append(item.name)
        return original_compile(item, model, diy_code=diy_code, profile=profile)

    monkeypatch.setattr(effect_preview, "compile_application", compile_recording)

    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=_item("first", 10),
    )
    await first_started.wait()
    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=2,
        updated_at="2026-08-17T00:00:01Z",
        item=_item("second", 20),
    )
    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=3,
        updated_at="2026-08-17T00:00:02Z",
        item=_item("third", 30),
    )
    release_first.set()
    await manager.async_wait_idle("entry-a")

    assert compiled_names == ["first", "second", "third"]
    assert not any(event.sequence == 2 and event.phase is PreviewPhase.CANCELLED for event in events)
    assert any(event.sequence == 3 and event.phase is PreviewPhase.CONFIRMED for event in events)
    await manager.async_shutdown()


async def test_newest_request_can_return_to_the_active_state(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator()
    first_started = asyncio.Event()
    release_first = asyncio.Event()
    writes = 0

    async def write(packet: bytes) -> None:
        nonlocal writes
        writes += 1
        if writes == 1:
            first_started.set()
            await release_first.wait()
        coordinator.writes.append(packet)

    coordinator.async_preview_write.side_effect = write
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    events: list[PreviewStatus] = []
    session_id = _open(manager, owner, events)
    compiled_names: list[str] = []
    from custom_components.ha_govee_led_ble import effect_preview

    original_compile = effect_preview.compile_application

    def compile_recording(item, model, *, diy_code=None, profile=None):
        compiled_names.append(item.name)
        return original_compile(item, model, diy_code=diy_code, profile=profile)

    monkeypatch.setattr(effect_preview, "compile_application", compile_recording)

    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=_item("state-a", 10),
    )
    await first_started.wait()
    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=2,
        updated_at="2026-08-17T00:00:01Z",
        item=_item("state-b", 20),
    )
    acceptance = await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=3,
        updated_at="2026-08-17T00:00:02Z",
        item=_item("state-a", 10),
    )
    release_first.set()
    await manager.async_wait_idle("entry-a")

    assert acceptance.accepted
    assert compiled_names == ["state-a", "state-b", "state-a"]
    await manager.async_shutdown()


async def test_session_ownership_is_enforced_without_rejecting_rapid_updates(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator()
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    session_id = _open(manager, owner, [])

    with pytest.raises(PreviewOwnershipError):
        manager.require_owner(session_id, object())

    for sequence in range(1, 101):
        acceptance = await manager.async_queue_snapshot(
            session_id=session_id,
            owner=owner,
            config_entry_id="entry-a",
            sequence=sequence,
            updated_at="2026-08-17T00:00:00Z",
            item=_item(f"request-{sequence}", sequence),
        )
        assert acceptance.accepted
    await manager.async_wait_idle("entry-a")
    await manager.async_shutdown()


async def test_new_session_takes_over_live_without_releasing_recovery(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manager, _cache = await _manager(hass, monkeypatch, _coordinator())
    first_owner = SimpleNamespace(user=SimpleNamespace(id="user-a"))
    second_owner = SimpleNamespace(user=SimpleNamespace(id="user-a"))
    first_events: list[PreviewStatus] = []
    second_events: list[PreviewStatus] = []
    first_session = _open(manager, first_owner, first_events)
    second_session = _open(manager, second_owner, second_events)

    await manager.async_queue_snapshot(
        session_id=first_session,
        owner=first_owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=_item("first"),
    )
    await manager.async_wait_idle("entry-a")

    await manager.async_queue_snapshot(
        session_id=second_session,
        owner=second_owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:01Z",
        item=_item("second"),
    )
    await manager.async_wait_idle("entry-a")

    recovery = manager._devices["entry-a"].recovery
    assert recovery is not None and recovery.session_id == second_session

    assert await manager.async_close_session(first_session, first_owner) == ()
    recovery = manager._devices["entry-a"].recovery
    assert recovery is not None and recovery.session_id == second_session
    await manager.async_close_session(second_session, second_owner)
    assert second_events[-1].session_id == second_session
    assert second_events[-1].phase is PreviewPhase.CANCELLED
    await manager.async_shutdown()


async def test_different_user_takes_over_active_live_preview(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manager, _cache = await _manager(hass, monkeypatch, _coordinator())
    first_owner = SimpleNamespace(user=SimpleNamespace(id="user-a"))
    second_owner = SimpleNamespace(user=SimpleNamespace(id="user-b"))
    first_session = _open(manager, first_owner, [])
    second_session = _open(manager, second_owner, [])

    await manager.async_queue_snapshot(
        session_id=first_session,
        owner=first_owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=_item("first"),
    )
    await manager.async_wait_idle("entry-a")

    acceptance = await manager.async_queue_snapshot(
        session_id=second_session,
        owner=second_owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:01Z",
        item=_item("second"),
    )
    await manager.async_wait_idle("entry-a")

    assert acceptance.accepted
    recovery = manager._devices["entry-a"].recovery
    assert recovery is not None and recovery.session_id == second_session
    replay = await manager.async_queue_snapshot(
        session_id=first_session,
        owner=first_owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=_item("first"),
    )
    assert not replay.accepted
    assert replay.reason == "superseded_by_newer_session"
    assert await manager.async_close_session(first_session, first_owner) == ()
    assert manager._devices["entry-a"].recovery is recovery
    await manager.async_close_session(second_session, second_owner)
    await manager.async_shutdown()


async def test_different_user_takes_over_before_recovery_is_ready(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator()
    preflight_started = asyncio.Event()
    release_preflight = asyncio.Event()

    async def blocking_preflight(*, timeout):
        preflight_started.set()
        await release_preflight.wait()

    coordinator.async_preview_preflight.side_effect = blocking_preflight
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    first_owner = SimpleNamespace(user=SimpleNamespace(id="user-a"))
    second_owner = SimpleNamespace(user=SimpleNamespace(id="user-b"))
    first_session = _open(manager, first_owner, [])
    second_session = _open(manager, second_owner, [])

    await manager.async_queue_snapshot(
        session_id=first_session,
        owner=first_owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=_item("first"),
    )
    await preflight_started.wait()

    acceptance = await manager.async_queue_snapshot(
        session_id=second_session,
        owner=second_owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:01Z",
        item=_item("second"),
    )
    assert await manager.async_close_session(first_session, first_owner) == ()
    release_preflight.set()
    await manager.async_wait_idle("entry-a")
    assert acceptance.accepted
    recovery = manager._devices["entry-a"].recovery
    assert recovery is not None and recovery.session_id == second_session
    await manager.async_shutdown()


async def test_channel_reattaches_for_same_user_and_expires_when_idle(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manager, _cache = await _manager(
        hass,
        monkeypatch,
        _coordinator(),
        channel_idle_timeout=0.01,
    )
    session_id = str(uuid4())
    first_connection = SimpleNamespace(user=SimpleNamespace(id="user-a"))
    replacement_connection = SimpleNamespace(user=SimpleNamespace(id="user-a"))
    other_user = SimpleNamespace(user=SimpleNamespace(id="user-b"))

    first_listener = MagicMock()
    replacement_listener = MagicMock()
    unsubscribe = manager.subscribe(
        session_id=session_id,
        owner=first_connection,
        subscription_id=1,
        listener=first_listener,
    )
    unsubscribe_replacement = manager.subscribe(
        session_id=session_id,
        owner=replacement_connection,
        subscription_id=1,
        listener=replacement_listener,
    )
    with pytest.raises(PreviewOwnershipError):
        manager.ensure_session(session_id, other_user)

    unsubscribe()
    assert manager._sessions[session_id].listeners[1] is replacement_listener
    unsubscribe_replacement()
    await asyncio.sleep(0.02)

    with pytest.raises(PreviewSessionNotFoundError):
        manager.require_owner(session_id, replacement_connection)
    await manager.async_shutdown()


async def test_expired_channel_cannot_replay_foreground_cancelled_sequence(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator()
    manager, _cache = await _manager(
        hass,
        monkeypatch,
        coordinator,
        channel_idle_timeout=0.01,
    )
    owner = object()
    session_id = manager.open_session(owner=owner)
    unsubscribe = manager.subscribe(
        session_id=session_id,
        owner=owner,
        subscription_id=object(),
        listener=lambda _status: None,
    )
    item = _item("expired replay")
    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=item,
    )
    await manager.async_wait_idle("entry-a")
    writes = coordinator.async_preview_write.await_count
    await manager.async_supersede_device("entry-a")
    unsubscribe()
    await asyncio.sleep(0.02)
    assert session_id not in manager._sessions

    replay = await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=item,
    )

    assert not replay.accepted
    assert replay.reason == "superseded_by_foreground"
    assert coordinator.async_preview_write.await_count == writes
    await manager.async_shutdown()


async def test_expiry_keeps_a_listener_that_reconnects_during_restore(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator()
    manager, _cache = await _manager(
        hass,
        monkeypatch,
        coordinator,
        channel_idle_timeout=0.01,
    )
    owner = object()
    session_id = manager.open_session(owner=owner)
    unsubscribe = manager.subscribe(
        session_id=session_id,
        owner=owner,
        subscription_id=object(),
        listener=lambda _status: None,
    )
    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=_item("expire"),
    )
    await manager.async_wait_idle("entry-a")
    restore_started = asyncio.Event()
    finish_restore = asyncio.Event()

    async def restore(*_args, **_kwargs):
        restore_started.set()
        await finish_restore.wait()
        return True

    coordinator.async_restore_effect_control_state.side_effect = restore
    unsubscribe()
    await restore_started.wait()
    events: list[PreviewStatus] = []
    manager.subscribe(
        session_id=session_id,
        owner=owner,
        subscription_id=object(),
        listener=events.append,
    )
    finish_restore.set()
    await asyncio.sleep(0)
    assert session_id in manager._sessions

    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=2,
        updated_at="2026-08-17T00:00:01Z",
        item=_item("after reconnect"),
    )
    await manager.async_wait_idle("entry-a")

    assert any(event.sequence == 2 and event.phase is PreviewPhase.QUEUED for event in events)
    await manager.async_shutdown()


async def test_failed_sequence_can_retry_same_desired_revision(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator()
    coordinator.async_preview_write.side_effect = OSError("transport failed")
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    events: list[PreviewStatus] = []
    session_id = _open(manager, owner, events)
    item = _item("retry")

    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=item,
    )
    await manager.async_wait_idle("entry-a")
    failed_status = events[-1]
    assert failed_status.phase is PreviewPhase.FAILED

    coordinator.async_preview_write.side_effect = lambda packet: coordinator.writes.append(packet)
    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:01Z",
        item=item,
    )
    await manager.async_wait_idle("entry-a")

    written_status = events[-1]
    assert written_status.phase is PreviewPhase.WRITTEN
    assert coordinator.writes
    await manager.async_shutdown()


async def test_status_subscription_is_shared_per_device(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator()
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    first_owner = object()
    second_owner = object()
    first_events: list[PreviewStatus] = []
    second_events: list[PreviewStatus] = []
    first_session = _open(manager, first_owner, first_events)
    second_session = _open(manager, second_owner, second_events)

    await manager.async_queue_snapshot(
        session_id=first_session,
        owner=first_owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=_item("first"),
    )
    await manager.async_wait_idle("entry-a")

    assert first_events
    assert second_events == first_events
    assert second_events[-1].session_id == first_session
    assert second_events[-1].revision > 0
    assert manager.latest_statuses(second_session, second_owner) == (second_events[-1],)

    await manager.async_supersede_device("entry-a")

    assert first_events[-1] == second_events[-1]
    assert second_events[-1].phase is PreviewPhase.CANCELLED
    assert second_events[-1].error_code == "superseded_by_foreground"
    assert manager.latest_statuses(second_session, second_owner) == (second_events[-1],)
    await manager.async_unload_device("entry-a")
    assert manager.latest_statuses(second_session, second_owner) == ()
    await manager.async_shutdown()


async def test_native_scene_preview_uses_scene_speed_primitive_for_repeated_selection(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator(readable=True)
    coordinator.effect_families = set()
    applied = []

    async def apply_scene(
        scene_name,
        *,
        scene_entry,
        speed_index,
        canonical_body,
        before_write,
        verify,
        intent,
    ):
        async with coordinator._control_arbiter:
            assert scene_entry is scene
            applied.append((scene_name, speed_index, verify))
            await before_write()
            await coordinator.async_preview_write(b"scene")

    coordinator.async_apply_native_scene = AsyncMock(side_effect=apply_scene)
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    session_id = _open(manager, owner, [])
    scene = next(entry for entry in SCENE_ENTRIES["H617A"] if entry.speed is not None)
    assert scene.speed is not None

    for sequence in (1, 2):
        acceptance = await manager.async_queue_scene(
            session_id=session_id,
            owner=owner,
            config_entry_id="entry-a",
            sequence=sequence,
            updated_at=f"2026-08-17T00:00:0{sequence}Z",
            scene_id=scene.scene_id,
            effect_id=scene.effect_id,
            speed_index=scene.speed.default_index,
        )
        assert acceptance.accepted is True
        await manager.async_wait_idle("entry-a")

    assert len(applied) == 2
    assert all(item[1:] == (scene.speed.default_index, False) for item in applied)
    assert coordinator.async_observe_effect.await_args_list[-1].args[0] == {
        "is_on": True,
        "scene_code": scene.code,
    }
    await manager.async_shutdown()


async def test_h6159_palette_preview_preserves_authored_selector(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator(model="H6159", readable=True)
    applied = []

    async def apply_scene(
        scene_name,
        *,
        scene_entry,
        speed_index,
        canonical_body,
        before_write,
        verify,
        intent,
        authored_palette=False,
        on_write,
    ):
        async with coordinator._control_arbiter:
            applied.append((scene_name, authored_palette))
            await before_write()
            on_write()
            await coordinator.async_preview_write(b"scene")

    coordinator.async_apply_native_scene = AsyncMock(side_effect=apply_scene)
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    scene = next(entry for entry in SCENE_ENTRIES["H6159"] if entry.scene_type == 1)
    body, speed_index = resolve_native_scene_body(scene, target="H6159")
    await manager._scene_defaults.async_set(
        NativeSceneDefault(
            config_entry_id="entry-a",
            scene_id=scene.scene_id,
            effect_id=scene.effect_id,
            updated_at="2026-08-17T00:00:00Z",
            canonical_body=body,
            speed_index=speed_index,
        )
    )
    owner = object()
    session_id = _open(manager, owner, [])

    acceptance = await manager.async_queue_scene(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:01Z",
        scene_id=scene.scene_id,
        effect_id=scene.effect_id,
        speed_index=speed_index,
    )
    await manager.async_wait_idle("entry-a")

    assert acceptance.accepted is True
    assert applied[-1][1] is True
    assert coordinator.async_observe_effect.await_args.args[0] == {
        "is_on": True,
        "scene_code": coordinator.profile.authored_palette_scene_selector,
    }
    await manager.async_shutdown()


async def test_ambiguous_h617e_legacy_scene_preview_requires_code_and_canonical_label(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator(model="H617E", readable=True)

    async def apply_scene(
        _scene_name,
        *,
        scene_entry,
        speed_index,
        canonical_body,
        before_write,
        verify,
        intent,
    ):
        assert scene_entry.name == "Aurora"
        await before_write()
        await coordinator.async_preview_write(b"scene")

    coordinator.async_apply_native_scene = AsyncMock(side_effect=apply_scene)
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    session_id = _open(manager, owner, [])
    legacy = next(entry for entry in SCENE_ENTRIES["H617A"] if entry.name == "Aurora")

    await manager.async_queue_scene(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:01Z",
        scene_id=legacy.scene_id,
        effect_id=legacy.effect_id,
        speed_index=legacy.speed.default_index if legacy.speed is not None else None,
    )
    await manager.async_wait_idle("entry-a")

    assert coordinator.async_observe_effect.await_args.args[0] == {
        "is_on": True,
        "scene_code": legacy.code,
        "effect": "aurora-a",
    }
    await manager.async_shutdown()


async def test_committed_scene_snapshot_persists_the_written_canonical_body(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator()
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    session_id = _open(manager, owner, [])
    scene = next(
        entry
        for entry in SCENE_ENTRIES["H617A"]
        if entry.scene_type == 2 and entry.speed is not None and entry.speed.option_count > 1
    )
    content = decode_catalogue_layered_scene("H617A", scene)
    assert content is not None
    content = replace(
        content,
        speed_index=_alternate_speed_index(scene),
    )

    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=LibraryItem.new("Edited scene", content),
        persist_default=True,
    )
    await manager.async_wait_idle("entry-a")

    persisted = manager._scene_defaults.get("entry-a", scene.scene_id, scene.effect_id)
    expected_body, expected_speed = encode_authored_scene_body(content, scene)
    assert persisted is not None
    assert persisted.canonical_body == expected_body
    assert persisted.speed_index == expected_speed
    await manager.async_shutdown()


async def test_committed_catalogue_default_removes_the_stored_override(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator()
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    events: list[PreviewStatus] = []
    session_id = _open(manager, owner, events)
    scene = next(
        entry
        for entry in SCENE_ENTRIES["H617A"]
        if entry.scene_type == 2 and entry.speed is not None and entry.speed.option_count > 1
    )
    content = decode_catalogue_layered_scene("H617A", scene)
    assert content is not None
    changed = replace(
        content,
        speed_index=_alternate_speed_index(scene),
    )

    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=LibraryItem.new("Edited scene", changed),
        persist_default=True,
    )
    await manager.async_wait_idle("entry-a")
    assert manager._scene_defaults.get("entry-a", scene.scene_id, scene.effect_id) is not None
    assert (
        next(event for event in events if event.sequence == 1 and event.phase is PreviewPhase.QUEUED).default_action
        == "set"
    )

    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=2,
        updated_at="2026-08-17T00:00:01Z",
        item=LibraryItem.new("Catalogue scene", content),
        persist_default=True,
    )
    await manager.async_wait_idle("entry-a")

    assert manager._scene_defaults.get("entry-a", scene.scene_id, scene.effect_id) is None
    assert (
        next(event for event in events if event.sequence == 2 and event.phase is PreviewPhase.QUEUED).default_action
        == "reset"
    )
    await manager.async_shutdown()


async def test_confirmed_default_save_remains_replayable_as_a_storage_outcome(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator(readable=True)
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    session_id = _open(manager, owner, [])
    template = resolve_catalogue_template("H617A", "template:single:0:0")
    assert isinstance(template.content, SingleEffect)
    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=LibraryItem.new(
            "Fade",
            replace(template.content, speed=75),
            origin=Origin(SourceKind.CATALOGUE_TEMPLATE, template.id),
        ),
        persist_default=True,
    )
    await manager.async_wait_idle("entry-a")

    statuses = manager.latest_statuses(session_id, owner)
    assert any(status.persist_default and status.phase is PreviewPhase.WRITTEN for status in statuses)
    assert manager._device_status["entry-a"].phase is PreviewPhase.CONFIRMED
    await manager.async_shutdown()


async def test_committed_catalogue_template_snapshot_sets_and_resets_default(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator()
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    events: list[PreviewStatus] = []
    session_id = _open(manager, owner, events)
    template = resolve_catalogue_template("H617A", "template:single:0:0")
    assert isinstance(template.content, SingleEffect)
    origin = Origin(SourceKind.CATALOGUE_TEMPLATE, template.id)

    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=LibraryItem.new("Fade", replace(template.content, speed=75), origin=origin),
        persist_default=True,
    )
    await manager.async_wait_idle("entry-a")

    stored = manager._template_defaults.get("entry-a", template.id)
    assert stored is not None
    assert isinstance(stored.content, SingleEffect)
    assert stored.content.speed == 75
    assert (
        next(event for event in events if event.sequence == 1 and event.phase is PreviewPhase.QUEUED).default_action
        == "set"
    )

    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=2,
        updated_at="2026-08-17T00:00:01Z",
        item=LibraryItem.new("Fade", template.content, origin=origin),
        persist_default=True,
    )
    await manager.async_wait_idle("entry-a")

    assert manager._template_defaults.get("entry-a", template.id) is None
    assert (
        next(event for event in events if event.sequence == 2 and event.phase is PreviewPhase.QUEUED).default_action
        == "reset"
    )
    await manager.async_shutdown()


async def test_committed_native_scene_snapshot_persists_default_identity(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from typing import cast

    from custom_components.ha_govee_led_ble.effect_domain import effect_content_from_dict
    from custom_components.ha_govee_led_ble.effect_scenes import (
        resolve_scene,
        scene_default_for,
        scene_detail_payload,
    )
    from custom_components.ha_govee_led_ble.native_effect import NativeDiyLayer, NativePaintLayer

    coordinator = _coordinator(model="H60A6")
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    events: list[PreviewStatus] = []
    session_id = _open(manager, owner, events)
    scene = next(item for item in SCENE_ENTRIES["H60A6"] if item.diy_effect_codes == (798,))
    detail = scene_detail_payload("H60A6", scene.scene_id, scene.effect_id)
    content = effect_content_from_dict(cast(dict[str, Any], detail["content"]))
    assert isinstance(content, NativeEffect)
    layer = content.layers[0]
    assert isinstance(layer, NativeDiyLayer | NativePaintLayer)
    edited = replace(
        content,
        layers=(replace(layer, speed=(layer.speed + 1) % 101), *content.layers[1:]),
        speed_index=None,
    )

    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=LibraryItem.new("Native scene", edited),
        persist_default=True,
    )
    await manager.async_wait_idle("entry-a")

    resolved = resolve_scene("H60A6", scene.scene_id, scene.effect_id)
    stored = scene_default_for(
        manager._scene_defaults,
        "entry-a",
        "H60A6",
        resolved.key,
        scene,
    )
    assert stored is not None
    assert (
        events[-1].default_action == "set"
        and events[-1].scene_id == scene.scene_id
        and events[-1].effect_id == scene.effect_id
    )
    await manager.async_shutdown()


async def test_failed_committed_scene_snapshot_does_not_persist(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator()
    coordinator.async_preview_write.side_effect = OSError("write failed")
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    session_id = _open(manager, owner, [])
    scene = next(
        entry
        for entry in SCENE_ENTRIES["H617A"]
        if entry.scene_type == 2 and entry.speed is not None and entry.speed.option_count > 1
    )
    content = decode_catalogue_layered_scene("H617A", scene)
    assert content is not None
    content = replace(
        content,
        speed_index=_alternate_speed_index(scene),
    )

    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=LibraryItem.new("Edited scene", content),
        persist_default=True,
    )
    await manager.async_wait_idle("entry-a")

    assert manager._scene_defaults.get("entry-a", scene.scene_id, scene.effect_id) is None
    await manager.async_shutdown()


async def test_scene_default_storage_failure_is_reported_after_transport(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator()
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    monkeypatch.setattr(
        manager._scene_defaults,
        "async_replace_identities",
        AsyncMock(side_effect=OSError("storage failed")),
    )
    owner = object()
    events: list[PreviewStatus] = []
    session_id = _open(manager, owner, events)
    scene = next(
        entry
        for entry in SCENE_ENTRIES["H617A"]
        if entry.scene_type == 2 and entry.speed is not None and entry.speed.option_count > 1
    )
    content = decode_catalogue_layered_scene("H617A", scene)
    assert content is not None
    content = replace(
        content,
        speed_index=_alternate_speed_index(scene),
    )

    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=LibraryItem.new("Edited scene", content),
        persist_default=True,
    )
    await manager.async_wait_idle("entry-a")

    assert events[-1].phase is PreviewPhase.FAILED
    assert events[-1].error_code == "storage_failed"
    await manager.async_shutdown()


@pytest.mark.parametrize("failure", ["capacity", "save"])
async def test_workspace_failures_preserve_delivery_status_and_release_worker(hass, monkeypatch, failure):
    from custom_components.ha_govee_led_ble.effect_active_workspace import ActiveEffectWorkspace
    from custom_components.ha_govee_led_ble.effect_domain import Origin
    from custom_components.ha_govee_led_ble.effect_limits import MAX_ACTIVE_WORKSPACE_ENTRIES

    coordinator = _coordinator()
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    workspaces = manager._active_workspaces
    assert workspaces is not None
    item = _item("Workspace")
    if failure == "capacity":
        for index in range(MAX_ACTIVE_WORKSPACE_ENTRIES):
            workspaces.set(
                ActiveEffectWorkspace(
                    config_entry_id=f"occupied-{index}",
                    model="H617A",
                    selector_label=item.name,
                    content=item.content,
                    origin=Origin(),
                    observable_signature="custom:24",
                    updated_at="2026-08-17T00:00:00Z",
                    generation=index + 1,
                )
            )
    else:
        monkeypatch.setattr(workspaces, "set", MagicMock(side_effect=OSError("storage failed")))
    owner = object()
    events: list[PreviewStatus] = []
    session_id = _open(manager, owner, events)
    try:
        await manager.async_queue_snapshot(
            session_id=session_id,
            owner=owner,
            config_entry_id="entry-a",
            sequence=1,
            updated_at="2026-08-17T00:00:00Z",
            item=item,
        )
        await manager.async_wait_idle("entry-a")
        assert events[-1].phase is PreviewPhase.FAILED
        assert events[-1].error_code == "storage_failed"
        assert events[-1].write_disposition is (
            PreviewWriteDisposition.NOT_STARTED if failure == "capacity" else PreviewWriteDisposition.COMPLETED
        )
        assert bool(coordinator.writes) is (failure == "save")
        assert workspaces.get("entry-a") is None
        assert manager._devices["entry-a"].active is None
    finally:
        await manager.async_shutdown()


async def test_selector_only_scene_preview_never_creates_a_default(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator()

    async def apply_scene(
        _scene_name,
        *,
        scene_entry,
        speed_index,
        canonical_body,
        before_write,
        verify,
        intent,
    ):
        assert scene_entry is scene
        assert speed_index is None
        assert canonical_body is None
        assert verify is False
        await before_write()
        await coordinator.async_preview_write(b"scene")

    coordinator.async_apply_native_scene = AsyncMock(side_effect=apply_scene)
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    session_id = _open(manager, owner, [])
    scene = next(entry for entry in SCENE_ENTRIES["H617A"] if entry.scene_type == 0)

    await manager.async_queue_scene(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        scene_id=scene.scene_id,
        effect_id=scene.effect_id,
        speed_index=None,
        persist_default=True,
    )
    await manager.async_wait_idle("entry-a")

    assert manager._scene_defaults.get("entry-a", scene.scene_id, scene.effect_id) is None
    await manager.async_shutdown()


async def test_transport_failure_does_not_delay_newest_request(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    logger = "custom_components.ha_govee_led_ble.effect_preview"
    caplog.set_level(logging.DEBUG, logger=logger)
    coordinator = _coordinator()
    failed_write_started = asyncio.Event()
    release_failure = asyncio.Event()
    write_count = 0

    async def write(packet: bytes) -> None:
        nonlocal write_count
        write_count += 1
        if write_count == 1:
            failed_write_started.set()
            await release_failure.wait()
            raise OSError("AA:BB:CC:DD:EE:FF token=private-token")
        coordinator.writes.append(packet)

    coordinator.async_preview_write.side_effect = write
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    events: list[PreviewStatus] = []
    session_id = _open(manager, owner, events)
    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=_item("fails"),
    )
    await failed_write_started.wait()
    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=2,
        updated_at="2026-08-17T00:00:01Z",
        item=_item("retained", 60),
    )
    release_failure.set()
    async with asyncio.timeout(0.2):
        await manager.async_wait_idle("entry-a")

    assert not any(event.sequence == 1 and event.error_code == "transport_failed" for event in events)
    assert any(event.sequence == 2 and event.phase is PreviewPhase.WRITTEN for event in events)
    assert coordinator.writes[0] == build_power(True, "H617A")
    assert coordinator.is_on is True
    records = [record for record in caplog.records if record.name == logger]
    assert len(records) == 1
    assert "operation=preview model=H617A code=transport_failed" in records[0].message
    assert "write_disposition=may_have_started" in records[0].message
    assert records[0].exc_info is None
    assert all(
        value not in records[0].message for value in ("AA:BB:CC:DD:EE:FF", "private-token", session_id, "entry-a")
    )
    await manager.async_shutdown()


@pytest.mark.parametrize("prior_write", [False, True])
async def test_failed_preflight_cannot_install_a_health_target_for_an_unwritten_request(hass, monkeypatch, prior_write):
    coordinator = _coordinator(readable=True)
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    events = []
    session_id = _open(manager, owner, events)
    if prior_write:
        await manager.async_queue_snapshot(
            session_id=session_id,
            owner=owner,
            config_entry_id="entry-a",
            sequence=1,
            updated_at="2026-08-17T00:00:00Z",
            item=_item("written"),
        )
        await manager.async_wait_idle("entry-a")
    previous = manager._health_targets.get("entry-a")
    coordinator.async_preview_preflight.side_effect = OSError("unreachable")
    coordinator.async_preview_write.reset_mock()
    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=2,
        updated_at="2026-08-17T00:00:01Z",
        item=_item("not written", 60),
    )
    await manager.async_wait_idle("entry-a")
    coordinator.async_preview_write.assert_not_awaited()
    assert manager._health_targets.get("entry-a") is previous
    assert events[-1].write_disposition is PreviewWriteDisposition.NOT_STARTED
    if not prior_write:
        with pytest.raises(PreviewError, match="no Live verification target"):
            await manager.async_check_health("entry-a")
    await manager.async_shutdown()


@pytest.mark.parametrize(
    ("translation_key", "expected_code"),
    [("recovery_not_ready", "state_not_restorable"), ("identity_not_ready", "identity_not_ready")],
)
async def test_live_restoration_rejection_keeps_the_event_and_device_health_readable(
    hass, monkeypatch, translation_key, expected_code
):
    coordinator = _coordinator(readable=True)
    coordinator.async_admit_effect_selection = AsyncMock(
        side_effect=HomeAssistantError(translation_domain=DOMAIN, translation_key=translation_key)
    )
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    events: list[PreviewStatus] = []
    session_id = _open(manager, owner, events)
    try:
        await manager.async_queue_snapshot(
            session_id=session_id,
            owner=owner,
            config_entry_id="entry-a",
            sequence=1,
            updated_at="2026-08-17T00:00:00Z",
            item=_item("Live"),
        )
        await manager.async_wait_idle("entry-a")
        status = events[-1]
        assert status.phase is PreviewPhase.FAILED
        assert status.error_code == expected_code
        assert status.write_disposition is PreviewWriteDisposition.NOT_STARTED
        assert status.error_message and len(status.error_message) <= MAX_EFFECT_NAME_LENGTH
        coordinator.async_preview_write.assert_not_awaited()

        await manager.async_close_session(session_id, owner)
        health = manager.health("entry-a")
        assert health.phase is PreviewHealthPhase.DEGRADED
        assert (health.error_code, health.error_message, health.write_disposition) == (
            status.error_code,
            status.error_message,
            status.write_disposition,
        )
    finally:
        await manager.async_shutdown()


async def test_live_preview_preserves_identity_not_ready():
    coordinator = _coordinator(readable=True)
    coordinator.async_admit_effect_selection = AsyncMock(
        side_effect=HomeAssistantError(translation_domain=DOMAIN, translation_key="identity_not_ready")
    )

    with pytest.raises(HomeAssistantError) as error:
        await async_prepare_effect_control_state(coordinator, require_restorable_static=True)

    assert error.value.translation_key == "identity_not_ready"


@pytest.mark.parametrize("conflict", [False, True])
async def test_live_worker_rejects_authority_lost_during_preflight(hass, monkeypatch, conflict):
    from custom_components.ha_govee_led_ble.const import power_only_pact_revision_profile

    coordinator = _coordinator(model="H6199", readable=True)
    coordinator.identity_gated_controls = True

    async def revoke_identity(*, timeout):
        coordinator.profile = (
            replace(get_profile("H6199"), command_operations=frozenset())
            if conflict
            else power_only_pact_revision_profile(get_profile("H6199"))
        )

    coordinator.async_preview_preflight = AsyncMock(side_effect=revoke_identity)
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    events: list[PreviewStatus] = []
    session_id = _open(manager, owner, events)
    try:
        await manager.async_queue_snapshot(
            session_id=session_id,
            owner=owner,
            config_entry_id="entry-a",
            sequence=1,
            updated_at="2026-08-17T00:00:00Z",
            item=LibraryItem.new("Live", MusicProfile("H6199", "rhythm", 50)),
        )
        await manager.async_wait_idle("entry-a")
        status = events[-1]
        assert status.phase is PreviewPhase.FAILED
        assert status.error_code == "identity_not_ready"
        assert status.write_disposition is PreviewWriteDisposition.NOT_STARTED
        coordinator.async_preview_write.assert_not_awaited()
    finally:
        await manager.async_shutdown()


async def test_latest_verification_is_read_only_without_holding_control_lock(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator(readable=True)

    async def observe(_expectations, *, timeout):
        assert timeout == 0.1
        assert not coordinator._control_arbiter.locked()
        coordinator.send_command.assert_not_awaited()
        return True

    coordinator.async_observe_effect.side_effect = observe
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    events: list[PreviewStatus] = []
    session_id = _open(manager, owner, events)
    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=_item("verified"),
    )
    await manager.async_wait_idle("entry-a")

    coordinator.async_observe_effect.assert_awaited_once()
    coordinator.send_command.assert_not_awaited()
    assert any(
        event.phase is PreviewPhase.CONFIRMED and event.confidence is ObservationConfidence.ACTIVATION_MATCH
        for event in events
    )


async def test_silent_preview_remains_written_until_read_only_check_confirms(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator(readable=True)
    coordinator.async_observe_effect.side_effect = [None, True]
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    events: list[PreviewStatus] = []
    session_id = _open(manager, owner, events)

    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=_item("silent"),
    )
    await manager.async_wait_idle("entry-a")

    health = manager.health("entry-a")
    assert health.phase is PreviewHealthPhase.HEALTHY
    assert health.error_code is None
    coordinator.disconnect.assert_not_awaited()
    assert events[-1].phase is PreviewPhase.WRITTEN

    confirmed = await manager.async_check_health("entry-a")

    assert confirmed.phase is PreviewHealthPhase.HEALTHY
    assert confirmed.error_code is None
    assert coordinator.async_preview_write.await_count > 0
    assert coordinator.async_observe_effect.await_count == 2


async def test_health_mints_a_new_incident_after_recovery(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manager, _cache = await _manager(
        hass,
        monkeypatch,
        _coordinator(),
    )

    first = manager._set_health(
        "entry-a",
        PreviewHealthPhase.DEGRADED,
        error_code="device_readback_unknown",
    )
    manager._set_health(
        "entry-a",
        PreviewHealthPhase.HEALTHY,
    )
    second = manager._set_health(
        "entry-a",
        PreviewHealthPhase.DEGRADED,
        error_code="device_readback_unknown",
    )

    assert first.incident_id is not None
    assert second.incident_id is not None
    assert second.incident_id != first.incident_id


async def test_health_subscriptions_use_independent_tokens(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manager, _cache = await _manager(
        hass,
        monkeypatch,
        _coordinator(),
    )
    left: list[PreviewHealthStatus] = []
    right: list[PreviewHealthStatus] = []
    unsubscribe_left = manager.subscribe_health(
        subscription_id=object(),
        listener=left.append,
    )
    manager.subscribe_health(
        subscription_id=object(),
        listener=right.append,
    )

    manager._set_health("entry-a", PreviewHealthPhase.DEGRADED)
    unsubscribe_left()
    manager._set_health("entry-a", PreviewHealthPhase.HEALTHY)

    assert [status.phase for status in left] == [
        PreviewHealthPhase.DEGRADED,
    ]
    assert [status.phase for status in right] == [
        PreviewHealthPhase.DEGRADED,
        PreviewHealthPhase.HEALTHY,
    ]
    await manager.async_shutdown()


async def test_stale_in_progress_verification_finishes_but_cannot_publish(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator(readable=True)
    first_observation_started = asyncio.Event()
    release_first_observation = asyncio.Event()
    observation_count = 0

    async def observe(_expectations, *, timeout):
        nonlocal observation_count
        observation_count += 1
        if observation_count == 1:
            first_observation_started.set()
            await release_first_observation.wait()
        return True

    coordinator.async_observe_effect.side_effect = observe
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    events: list[PreviewStatus] = []
    session_id = _open(manager, owner, events)
    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=_item("first"),
    )
    await first_observation_started.wait()
    writes_before_newer = coordinator.async_preview_write.await_count
    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=2,
        updated_at="2026-08-17T00:00:01Z",
        item=_item("second", 60),
    )
    await asyncio.sleep(0)
    assert coordinator.async_preview_write.await_count == writes_before_newer

    release_first_observation.set()
    await manager.async_wait_idle("entry-a")

    current_sequences = [event.sequence for event in events if event.phase is PreviewPhase.CONFIRMED]
    assert current_sequences == [2]
    assert observation_count == 2
    await manager.async_shutdown()


@pytest.mark.parametrize(
    "model,kind",
    [
        ("H617A", "basic"),
        ("H617E", "basic"),
        ("H6199", "palette"),
        ("H617A", "workshop"),
        ("H617E", "workshop"),
        ("H6199", "workshop"),
    ],
)
async def test_workshop_preview_verifies_evidenced_selector(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
    virtual_clock: VirtualClock,
    model: str,
    kind: str,
) -> None:
    coordinator = _coordinator(model=model, readable=True)
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    events: list[PreviewStatus] = []
    session_id = _open(manager, owner, events)
    item = (
        _item("Basic")
        if kind == "basic"
        else LibraryItem.new(
            "Custom",
            PaletteDiyEffect(model, 8, 9, 60, ((255, 0, 0),))
            if kind == "palette"
            else WORKSHOP_PROTOCOL_FIXTURES[0].content(model),
        )
    )
    approved_code = 73 if kind == "palette" else None
    if approved_code is not None:
        coordinator.diy_code = approved_code
        coordinator.refresh_state = AsyncMock(return_value=True)
    compiled = compile_application(
        item,
        model,
        diy_code=approved_code or resolve_diy_code(item, model=model),
    )
    assert isinstance(compiled, CompiledEffect)

    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=item,
        diy_code=approved_code,
        destination_consent=(
            approve_diy_destination_operation(coordinator, "entry-a", approved_code)
            if approved_code is not None
            else None
        ),
    )
    await manager.async_wait_idle("entry-a")

    coordinator.async_observe_effect.assert_awaited_once_with(
        {
            "is_on": True,
            "diy_code" if kind in {"basic", "palette"} else "scene_code": compiled.diy_code,
        },
        timeout=0.1,
    )
    assert any(event.phase is PreviewPhase.CONFIRMED for event in events)
    assert coordinator.diy_code == (compiled.diy_code if kind in {"basic", "palette"} else None)
    assert coordinator._scene_code == (None if kind in {"basic", "palette"} else compiled.diy_code)
    assert manager._active_workspaces is not None
    workspace = manager._active_workspaces.get("entry-a")
    assert workspace is not None
    assert (
        workspace.observable_signature
        == f"{'custom' if kind in {'basic', 'palette'} else 'scene-code'}:{compiled.diy_code}"
    )
    await manager.async_shutdown()


@pytest.mark.parametrize("model", ["H1A42", "H66A0", "H6099", "H6053", "H6199", "H6179"])
async def test_no_ack_live_upload_preserves_coordinator_retry_route(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
    model: str,
) -> None:
    coordinator = _coordinator(model=model)
    coordinator.is_on = True
    content: EffectContent
    if model == "H6199":
        content = next(
            palette_scene
            for scene in SCENE_ENTRIES[model]
            if (palette_scene := decode_catalogue_palette_scene(model, scene)) is not None
        )
        diy_code = None
    elif model == "H6179":
        content = _h6179_item().content
        diy_code = 24
    else:
        content = _item("No ACK").content
        diy_code = 24
    item = LibraryItem.new("No ACK", content)
    coordinator.diy_code = diy_code
    compiled = compile_application(item, model, diy_code=diy_code, profile=coordinator.profile)
    assert isinstance(compiled, CompiledEffect)
    assert compiled.upload_packets
    assert DIY_ACK_EVIDENCE not in compiled.evidence_codes
    consent = (
        approve_diy_destination_operation(coordinator, "entry-a", diy_code) if model in {"H6053", "H6179"} else None
    )
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    session_id = _open(manager, owner, [])

    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-12-02T00:00:00Z",
        item=item,
        diy_code=diy_code,
        destination_consent=consent,
    )
    await manager.async_wait_idle("entry-a")

    coordinator.async_write_effect_sequence.assert_awaited_once()
    call = coordinator.async_write_effect_sequence.await_args
    assert "writer" not in call.kwargs
    assert "require_upload_ack" not in call.kwargs
    assert callable(call.kwargs["write_guard"])
    if model in {"H6053", "H6199", "H6179"}:
        assert call.args[0] == list(compiled.upload_packets)
        assert call.kwargs["final_packet"] == compiled.activation_packet
        assert callable(call.kwargs["before_final"])
    else:
        assert call.args[0] == list(compiled.packets)
        assert "final_packet" not in call.kwargs
    assert manager._devices["entry-a"].recovery_write_started
    await manager.async_shutdown()


@pytest.mark.parametrize(
    ("model", "item"),
    [
        (
            "H617A",
            LibraryItem.new(
                "Music",
                MusicProfile("H617A", "separation", 50, parameters={"point": 3}, palette=((1, 2, 3), (32, 96, 160))),
            ),
        ),
        (
            "H6199",
            LibraryItem.new(
                "Video",
                VideoProfile(
                    "H6199",
                    "movie",
                    True,
                    70,
                    True,
                    40,
                    12,
                    RelativeBrightness(80, 60, 55, 45),
                    False,
                ),
            ),
        ),
    ],
)
async def test_snapshot_profile_previews_use_preview_transport(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
    model: str,
    item: LibraryItem,
) -> None:
    coordinator = GoveeBLECoordinator(
        hass,
        "AA:BB:CC:DD:EE:FF",
        model,
        configuration_url="homeassistant://ha-govee-led-ble/editor/entry-a",
    )
    coordinator.blank_screen_detection = 2
    coordinator.blank_screen_low_brightness_duration_seconds = 10
    coordinator.blank_screen_same_tone_duration_seconds = 120
    coordinator._client = MagicMock(is_connected=True, write_gatt_char=AsyncMock())
    if model == "H617A":
        compiled = compile_application(item, model)
        assert isinstance(compiled, CompiledMusicProfile)

        async def acknowledge_upload(_uuid, packet, **kwargs):
            if packet == compiled.packets[-2]:
                assert coordinator.music_mode == "off"
                assert coordinator._upload_ack is not None
                pending = coordinator._upload_ack.future
                assert not pending.done()
                payload = bytes.fromhex("a3413200").ljust(19, b"\0")
                coordinator._notify_callback(None, bytearray(payload + bytes([xor_checksum(payload)])))
                assert pending.result() is True
            elif packet == compiled.packets[-1]:
                assert coordinator._upload_ack is None

        coordinator._client.write_gatt_char.side_effect = acknowledge_upload
    if model == "H6199":
        from tests.test_h6099 import frame
        from tests.test_h6199_capabilities import set_qualified_identity

        set_qualified_identity(coordinator)

        async def fresh_policy(request):
            assert request == RefreshRequest(display_settings=frozenset({"blank_screen"}))
            coordinator._notify_callback(None, bytearray(frame("aaa90a0600020a007800")))
            return True

        monkeypatch.setattr(coordinator, "refresh_state", fresh_policy)
    coordinator.async_preview_preflight = AsyncMock()  # type: ignore[method-assign]
    coordinator.async_preview_write = AsyncMock(wraps=coordinator.async_preview_write)  # type: ignore[method-assign]
    monkeypatch.setattr(
        coordinator, "async_prepare_static_baseline", AsyncMock(return_value=_known_static_baseline(coordinator))
    )
    monkeypatch.setattr(coordinator, "preview_recovery_target_available", lambda _state: True)
    coordinator.async_observe_effect = AsyncMock(return_value=True)  # type: ignore[method-assign]
    coordinator.send_command = AsyncMock(side_effect=AssertionError("preview must use preview transport"))  # type: ignore[method-assign]
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    monkeypatch.setattr(
        manager,
        "_async_capture_live_video_recovery",
        AsyncMock(side_effect=lambda _request, device, _controls, **_kwargs: device.capture_effect_control_state()),
    )
    owner = object()
    events: list[PreviewStatus] = []
    session_id = _open(manager, owner, events)

    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=item,
    )
    await manager.async_wait_idle("entry-a")

    coordinator.async_preview_write.assert_awaited()
    coordinator.send_command.assert_not_awaited()
    assert events[-1].phase is PreviewPhase.CONFIRMED
    if model == "H617A":
        assert isinstance(compiled, CompiledMusicProfile)
        calls = coordinator.async_preview_write.await_args_list
        assert [entry.args[0] for entry in calls] == list(compiled.packets)
        assert [entry.args[1] for entry in coordinator._client.write_gatt_char.await_args_list] == list(
            compiled.packets
        )
        body = MusicBody.from_bytes(reassemble_a3(compiled.packets[1:-1]))
        body._read()
        assert [(rgb.red, rgb.green, rgb.blue) for rgb in body.palette] == [(1, 2, 3), (32, 96, 160)]
        assert body.tail.point == 3
        assert coordinator.music_mode == "separation"
        assert coordinator.music_palette == ((1, 2, 3), (32, 96, 160))
    if model == "H6199":
        compiled = compile_application(item, model)
        assert isinstance(compiled, CompiledVideoProfile)
        assert compiled.white_balance_wire is not None
        calls = coordinator.async_preview_write.await_args_list
        assert [entry.args[0] for entry in calls] == [
            build_power(True, model),
            build_video_mode("movie", True, 70, True, 40, "H6199"),
            build_white_balance(compiled.white_balance_wire[0], compiled.white_balance_wire[1], model),
            build_relative_brightness(80, 60, 55, 45, model),
            build_blank_screen(False, model, 2, 10, 120),
        ]
        assert [entry.kwargs["state_values"] for entry in calls] == [
            {"is_on": True},
            {
                "video_mode": "movie",
                "video_full_screen": True,
                "video_saturation": 70,
                "video_sound_effects": True,
                "video_sound_effects_softness": 40,
                "effect": None,
                "music_mode": "off",
                "diy_code": None,
            },
            {
                **dict(zip(("white_balance_red", "white_balance_blue"), compiled.white_balance_wire, strict=True)),
                "white_balance_flag": 1,
            },
            {
                "relative_brightness": None,
                "relative_brightness_left": 80,
                "relative_brightness_top": 60,
                "relative_brightness_right": 55,
                "relative_brightness_bottom": 45,
            },
            {"blank_screen": False},
        ]
        for entry in calls:
            assert callable(entry.kwargs["before_write"])
            assert entry.kwargs["expected_values"] is None
            for field, value in entry.kwargs["state_values"].items():
                assert getattr(coordinator, field) == value
        assert [entry.args[1] for entry in coordinator._client.write_gatt_char.await_args_list] == [
            entry.args[0] for entry in calls
        ]
    await manager.async_shutdown()


async def test_successful_unsaved_preview_invalidates_persistent_observed_match(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator()
    manager, cache = await _manager(hass, monkeypatch, coordinator)
    operation_id = uuid4()
    cache.set(
        ObservedDeviceState(
            config_entry_id="entry-a",
            mode="custom",
            observed_at="2026-08-16T00:00:00Z",
            confidence=ObservationConfidence.ACTIVATION_MATCH,
            diy_code=207,
            matched_operation_id=operation_id,
        )
    )
    owner = object()
    session_id = _open(manager, owner, [])

    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=_item("invalidate"),
    )
    await manager.async_wait_idle("entry-a")

    observed = cache.get("entry-a")
    assert observed is not None
    assert observed.matched_operation_id is None
    assert observed.confidence is ObservationConfidence.UNKNOWN
    assert manager._active_workspaces is not None  # noqa: SLF001
    workspace = manager._active_workspaces.get("entry-a")  # noqa: SLF001
    assert workspace is not None
    assert workspace.selector_label == "invalidate"
    assert workspace.content == _item("invalidate").content
    assert workspace.observable_signature == f"custom:{coordinator.diy_code}"
    assert workspace.confidence is ObservationConfidence.WRITE_COMPLETED
    coordinator.async_update_listeners.assert_called_once()
    await manager.async_shutdown()


async def test_config_unload_waits_for_atomic_write_and_drops_pending_work(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator()
    write_started = asyncio.Event()
    release_write = asyncio.Event()
    write_count = 0

    async def write(packet: bytes) -> None:
        nonlocal write_count
        write_count += 1
        if write_count == 1:
            write_started.set()
            await release_write.wait()
        coordinator.writes.append(packet)

    coordinator.async_preview_write.side_effect = write
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    session_id = _open(manager, owner, [])
    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=_item("active"),
    )
    await write_started.wait()
    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=2,
        updated_at="2026-08-17T00:00:01Z",
        item=_item("pending", 60),
    )

    unload = asyncio.create_task(manager.async_unload_device("entry-a"))
    await asyncio.sleep(0)
    assert not unload.done()
    with pytest.raises(PreviewError, match="not loaded"):
        await manager.async_queue_snapshot(
            session_id=session_id,
            owner=owner,
            config_entry_id="entry-a",
            sequence=3,
            updated_at="2026-08-17T00:00:02Z",
            item=_item("rejected", 70),
        )
    release_write.set()
    await unload

    assert "entry-a" not in manager._devices
    await manager.async_shutdown()


async def test_higher_intent_waits_for_complete_atomic_preview_sequence(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator()
    arbiter = BLEControlArbiter()
    coordinator._control_arbiter = arbiter
    coordinator._control_arbiter = arbiter
    coordinator.admit_preview = arbiter.admit_preview
    coordinator.invalidate_previews = arbiter.invalidate_previews
    coordinator.is_on = True
    item = _item("atomic")
    compiled = compile_application(item, coordinator.model, diy_code=resolve_diy_code(item, None))
    assert isinstance(compiled, CompiledEffect)
    foreground: asyncio.Task[None] | None = None

    async def run_foreground() -> None:
        async with arbiter.hold(ControlIntent.USER):
            pass

    async def write(packet: bytes) -> None:
        nonlocal foreground
        coordinator.writes.append(packet)
        if foreground is None:
            foreground = asyncio.create_task(run_foreground())
            await asyncio.sleep(0)

    coordinator.async_preview_write.side_effect = write
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    events: list[PreviewStatus] = []
    session_id = _open(manager, owner, events)

    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=item,
    )
    await manager.async_wait_idle("entry-a")
    assert foreground is not None
    await foreground

    assert coordinator.writes == list(compiled.packets)
    assert any(
        event.phase is PreviewPhase.CANCELLED
        and event.error_code == "superseded"
        and event.write_disposition is PreviewWriteDisposition.COMPLETED
        for event in events
    )
    assert "entry-a" not in manager._health_targets
    await manager.async_shutdown()


async def test_preview_admitted_during_foreground_intent_applies_after_release(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator(readable=True)
    arbiter = BLEControlArbiter()
    coordinator._control_arbiter = arbiter
    coordinator._control_arbiter = arbiter
    coordinator.admit_preview = arbiter.admit_preview
    coordinator.invalidate_previews = arbiter.invalidate_previews
    original_sequence = coordinator.async_write_effect_sequence.side_effect
    foreground_acquired = asyncio.Event()
    release_foreground = asyncio.Event()

    async def write_sequence(*args, intent, **kwargs) -> None:
        async with arbiter.hold(intent):
            await original_sequence(*args, intent=intent, **kwargs)

    async def hold_foreground() -> None:
        async with arbiter.hold(ControlIntent.USER):
            foreground_acquired.set()
            await release_foreground.wait()

    coordinator.async_write_effect_sequence.side_effect = write_sequence
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    events: list[PreviewStatus] = []
    session_id = _open(manager, owner, events)
    foreground = asyncio.create_task(hold_foreground())
    await foreground_acquired.wait()

    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=_item("after foreground"),
    )
    await asyncio.sleep(0)
    coordinator.async_preview_write.assert_not_awaited()

    release_foreground.set()
    await foreground
    await manager.async_wait_idle("entry-a")

    assert coordinator.async_preview_write.await_count > 0
    assert any(event.phase is PreviewPhase.CONFIRMED for event in events)
    await manager.async_shutdown()


async def test_foreground_superseded_sequence_cannot_replay_after_reconnect(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator()
    arbiter = BLEControlArbiter()
    coordinator._control_arbiter = arbiter
    coordinator.admit_preview = arbiter.admit_preview
    coordinator.invalidate_previews = arbiter.invalidate_previews
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    session_id = _open(manager, owner, [])
    item = _item("reconnect fenced")

    async with arbiter.hold(ControlIntent.USER):
        accepted = await manager.async_queue_snapshot(
            session_id=session_id,
            owner=owner,
            config_entry_id="entry-a",
            sequence=1,
            updated_at="2026-08-17T00:00:00Z",
            item=item,
        )
        assert accepted.accepted

        await manager.async_supersede_device("entry-a")
        replay = await manager.async_queue_snapshot(
            session_id=session_id,
            owner=owner,
            config_entry_id="entry-a",
            sequence=1,
            updated_at="2026-08-17T00:00:00Z",
            item=item,
        )

    await manager.async_wait_idle("entry-a")
    assert not replay.accepted
    assert replay.reason == "superseded_by_foreground"
    coordinator.async_preview_write.assert_not_awaited()
    await manager.async_shutdown()


async def test_foreground_superseded_completed_sequence_cannot_replay(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator(readable=True)
    coordinator.async_observe_effect.return_value = False
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    session_id = _open(manager, owner, [])
    item = _item("completed reconnect fenced")
    accepted = await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=item,
    )
    assert accepted.accepted
    await manager.async_wait_idle("entry-a")
    assert manager._device_status["entry-a"].phase is PreviewPhase.UNCONFIRMED
    writes = coordinator.async_preview_write.await_count

    await manager.async_supersede_device("entry-a")
    replay = await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=item,
    )

    assert not replay.accepted
    assert replay.reason == "superseded_by_foreground"
    assert coordinator.async_preview_write.await_count == writes
    await manager.async_shutdown()


@pytest.mark.parametrize("storage_failure", [False, True])
async def test_superseded_default_save_completes_without_replacing_device_status(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
    storage_failure: bool,
) -> None:
    coordinator = _coordinator()
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    storage_started = asyncio.Event()
    finish_storage = asyncio.Event()

    async def persist_default(_request) -> None:
        storage_started.set()
        await finish_storage.wait()
        if storage_failure:
            raise OSError("storage failed")

    monkeypatch.setattr(manager, "_async_persist_built_in_default", persist_default)
    owner = object()
    events: list[PreviewStatus] = []
    session_id = _open(manager, owner, events)
    template = resolve_catalogue_template("H617A", "template:single:0:0")
    assert isinstance(template.content, SingleEffect)
    default_item = LibraryItem.new(
        "Default save",
        replace(template.content, speed=75),
        origin=Origin(SourceKind.CATALOGUE_TEMPLATE, template.id),
    )

    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=default_item,
        persist_default=True,
    )
    await storage_started.wait()
    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=2,
        updated_at="2026-08-17T00:00:01Z",
        item=_item("takeover"),
    )
    finish_storage.set()
    await manager.async_wait_idle("entry-a")

    storage_status = next(
        event
        for event in events
        if event.sequence == 1 and event.phase is (PreviewPhase.FAILED if storage_failure else PreviewPhase.WRITTEN)
    )
    assert storage_status.storage_only
    assert manager._device_status["entry-a"].session_id == session_id
    assert manager._device_status["entry-a"].sequence == 2
    assert storage_status in manager.latest_statuses(session_id, owner)
    await manager.async_shutdown()


async def test_cancelled_completed_sequence_stays_fenced_after_restore_failure(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator()
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    session_id = _open(manager, owner, [])
    item = _item("failed restore")
    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=item,
    )
    await manager.async_wait_idle("entry-a")
    coordinator.async_restore_effect_control_state.return_value = False

    outcomes = await manager.async_cancel(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
    )
    replay = await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=item,
    )

    assert outcomes[0].outcome is PreviewCancellationOutcome.FAILED
    assert not replay.accepted
    assert replay.reason == "session_cancelled"
    await manager.async_shutdown()


async def test_cancel_finalization_does_not_replace_newer_device_status(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator(readable=True)
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    first_owner = object()
    second_owner = object()
    first_session = _open(manager, first_owner, [])
    second_session = _open(manager, second_owner, [])
    await manager.async_queue_snapshot(
        session_id=first_session,
        owner=first_owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=_item("first"),
    )
    await manager.async_wait_idle("entry-a")
    finalizer_released = asyncio.Event()
    finish_finalizer = asyncio.Event()

    async def delayed_finalizer(
        config_entry_id: str,
        session_id: str,
    ) -> PreviewCancellation:
        async with manager._lock:
            worker = manager._devices[config_entry_id]
            worker.finalizing = False
        finalizer_released.set()
        await finish_finalizer.wait()
        return PreviewCancellation(
            config_entry_id,
            PreviewCancellationOutcome.RESTORED,
        )

    monkeypatch.setattr(manager, "_async_finalize_cancelled_device", delayed_finalizer)
    cancelling = asyncio.create_task(
        manager.async_cancel(
            session_id=first_session,
            owner=first_owner,
            config_entry_id="entry-a",
        )
    )
    await finalizer_released.wait()
    await manager.async_queue_snapshot(
        session_id=second_session,
        owner=second_owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:01Z",
        item=_item("replacement"),
    )
    assert manager._device_status["entry-a"].session_id == second_session

    finish_finalizer.set()
    await cancelling

    assert manager._device_status["entry-a"].session_id == second_session
    await manager.async_shutdown()


async def test_session_cancel_finishes_active_sequence_without_replaying_pending_work(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator()
    write_started = asyncio.Event()
    release_write = asyncio.Event()
    write_count = 0

    async def write(packet: bytes) -> None:
        nonlocal write_count
        write_count += 1
        if write_count == 1:
            write_started.set()
            await release_write.wait()
        coordinator.writes.append(packet)

    coordinator.async_preview_write.side_effect = write
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    events: list[PreviewStatus] = []
    session_id = _open(manager, owner, events)
    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=_item("active"),
    )
    await write_started.wait()
    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=2,
        updated_at="2026-08-17T00:00:01Z",
        item=_item("pending", 60),
    )

    cancellation = asyncio.create_task(
        manager.async_cancel(
            session_id=session_id,
            owner=owner,
            config_entry_id="entry-a",
        )
    )
    await asyncio.sleep(0)
    assert not cancellation.done()
    release_write.set()
    await cancellation
    await manager.async_wait_idle("entry-a")

    assert not any(event.sequence == 1 and event.error_code == "session_cancelled" for event in events)
    assert any(event.sequence == 2 and event.error_code == "session_cancelled" for event in events)
    assert not any(event.phase is PreviewPhase.WRITTEN for event in events)
    await manager.async_shutdown()


async def test_cancel_during_revision_preparation_fences_admission_without_writing(hass, monkeypatch):
    from custom_components.ha_govee_led_ble import effect_preview

    coordinator = _coordinator(model="H619A")
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    session_id = _open(manager, owner, [])
    entered, finish = asyncio.Event(), asyncio.Event()

    async def prepare(_coordinator, **kwargs):
        entered.set()
        await finish.wait()
        return coordinator.profile

    monkeypatch.setattr(effect_preview, "async_prepare_effect_profile", prepare)
    request = asyncio.create_task(
        manager.async_queue_snapshot(
            session_id=session_id,
            owner=owner,
            config_entry_id="entry-a",
            sequence=1,
            updated_at="2026-08-17T00:00:00Z",
            item=_item("Preparing"),
        )
    )
    try:
        await asyncio.wait_for(entered.wait(), 1)
        outcomes = await manager.async_cancel(session_id=session_id, owner=owner, config_entry_id="entry-a")
        finish.set()
        with pytest.raises(PreviewError, match="cancelled"):
            await request
        replay = await manager.async_queue_snapshot(
            session_id=session_id,
            owner=owner,
            config_entry_id="entry-a",
            sequence=1,
            updated_at="2026-08-17T00:00:00Z",
            item=_item("Preparing"),
        )
        assert not replay.accepted
        assert replay.reason == "session_cancelled"
        assert outcomes == ()
        coordinator.async_preview_write.assert_not_awaited()
        assert manager._sessions[session_id].last_sequence == 0
    finally:
        finish.set()
        await asyncio.gather(request, return_exceptions=True)
        await manager.async_shutdown()


async def test_completed_static_previews_share_one_recovery_epoch_and_restore_on_cancel(hass, monkeypatch):
    from custom_components.ha_govee_led_ble import effect_preview

    coordinator = _coordinator(readable=True)
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    session_id = _open(manager, owner, [])
    baseline = coordinator.capture_effect_control_state.return_value
    apply = AsyncMock()

    async def apply_static(*args, writer, intent, **kwargs):
        await apply(*args, writer=writer, intent=intent, **kwargs)
        await writer(b"static-preview")

    monkeypatch.setattr(
        effect_preview,
        "async_prepare_effect_profile",
        AsyncMock(return_value=coordinator.profile),
    )
    monkeypatch.setattr(effect_preview, "async_apply_compiled_profile", apply_static)
    content = StaticRgbComposition(((10, 20, 30),) * coordinator.profile.segment_count)

    for sequence in (1, 2):
        await manager.async_queue_snapshot(
            session_id=session_id,
            owner=owner,
            config_entry_id="entry-a",
            sequence=sequence,
            updated_at=f"2026-08-17T00:00:0{sequence}Z",
            item=LibraryItem.new(f"Static {sequence}", content),
        )
        await manager.async_wait_idle("entry-a")

    coordinator._notification_token = object()
    coordinator._planned_release_generation += 1
    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=3,
        updated_at="2026-08-17T00:00:03Z",
        item=LibraryItem.new("Static 3", content),
    )
    await manager.async_wait_idle("entry-a")
    outcomes = await manager.async_cancel(session_id=session_id, owner=owner, config_entry_id="entry-a")

    assert [outcome.outcome for outcome in outcomes] == [PreviewCancellationOutcome.RESTORED]
    assert coordinator.capture_effect_control_state.call_count == 1
    assert [call.kwargs["intent"] for call in apply.await_args_list] == [
        ControlIntent.PREVIEW,
        ControlIntent.PREVIEW,
        ControlIntent.PREVIEW,
    ]
    coordinator.async_restore_effect_control_state.assert_awaited_once_with(
        replace(baseline, video_restore_controls=()),
        overwritten_diy_code=None,
        require_complete_scene_body=True,
    )
    await manager.async_shutdown()


async def test_selector_confirmed_scene_recovery_clears_workspace_and_records_evidence_gap(hass, monkeypatch):
    from custom_components.ha_govee_led_ble.effect_active_workspace import ActiveEffectWorkspace
    from custom_components.ha_govee_led_ble.effect_domain import Origin

    coordinator = _coordinator(readable=True)
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    session_id = _open(manager, owner, [])
    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:01Z",
        item=_item("Preview"),
    )
    await manager.async_wait_idle("entry-a")
    worker = manager._devices["entry-a"]
    assert worker.recovery is not None
    workspace = ActiveEffectWorkspace(
        config_entry_id="entry-a",
        model=coordinator.model,
        selector_label="Original",
        content=_item("Original").content,
        origin=Origin(),
        observable_signature="scene-code:321",
        updated_at="2026-08-17T00:00:00Z",
        generation=1,
        confidence=ObservationConfidence.ACTIVATION_MATCH,
    )
    retained = RetainedSceneBody(
        selector=321,
        scene_key="original",
        scene_id=1,
        effect_id=2,
        canonical_body=b"body",
        speed_index=None,
        authored_palette=False,
        packets=(b"upload", b"activation"),
        subscription=coordinator._notification_token,
        profile_generation=coordinator._profile_generation,
        route_signature=(
            coordinator.profile.command_grammar,
            coordinator.profile.effect_grammar,
            coordinator.profile.selector_only_scene_bits,
            None,
        ),
        physical_ic_count=coordinator.profile.physical_ic_count,
        rgbic_scene_v0=coordinator.profile.rgbic_scene_v0,
    )
    worker.recovery = replace(
        worker.recovery,
        workspace=workspace,
        retained_scene_body=retained,
    )
    assert manager._active_workspaces is not None
    manager._active_workspaces.set(workspace)

    async def legacy_restore(*_args, **_kwargs):
        raise AssertionError("typed recovery outcome should be used")

    coordinator.async_restore_effect_control_state = legacy_restore
    coordinator.async_restore_effect_control_state_outcome = AsyncMock(
        return_value=EffectRecoveryOutcome.DELIVERED_SELECTOR_CONFIRMED
    )

    outcomes = await manager.async_cancel(session_id=session_id, owner=owner, config_entry_id="entry-a")

    assert outcomes[0].outcome is PreviewCancellationOutcome.RESTORED
    assert manager._active_workspaces.get("entry-a") is None
    assert any(
        event["code"] == "preview_recovery_body_unverified"
        for event in manager._diagnostics.snapshot(config_entry_id="entry-a")["events"]
    )
    await manager.async_shutdown()


@pytest.mark.parametrize("finish", ["cancel", "close", "supersede", "unload", "shutdown"])
async def test_subscription_bound_scene_recovery_holds_and_releases_connection_lease(hass, monkeypatch, finish):
    coordinator = _coordinator(readable=True)
    baseline = replace(
        coordinator.capture_effect_control_state.return_value,
        mode="scene",
        scene_code=321,
        effect="Original",
    )
    coordinator.capture_effect_control_state.return_value = baseline
    coordinator.scene_body = RetainedSceneBody(
        selector=321,
        scene_key="original",
        scene_id=1,
        effect_id=2,
        canonical_body=b"body",
        speed_index=None,
        authored_palette=False,
        packets=(b"upload", b"activation"),
        subscription=coordinator._notification_token,
        profile_generation=coordinator._profile_generation,
        route_signature=(
            coordinator.profile.command_grammar,
            coordinator.profile.effect_grammar,
            coordinator.profile.selector_only_scene_bits,
            None,
        ),
        physical_ic_count=coordinator.profile.physical_ic_count,
        rgbic_scene_v0=coordinator.profile.rgbic_scene_v0,
    )
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    session_id = _open(manager, owner, [])
    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=_item("Preview"),
    )
    await manager.async_wait_idle("entry-a")
    assert coordinator._connection_lease_holders

    if finish == "cancel":
        await manager.async_cancel(session_id=session_id, owner=owner, config_entry_id="entry-a")
    elif finish == "close":
        await manager.async_close_session(session_id, owner)
    elif finish == "supersede":
        await manager.async_supersede_device("entry-a")
    elif finish == "unload":
        await manager.async_unload_device("entry-a")
    else:
        await manager.async_shutdown()

    assert not coordinator._connection_lease_holders
    await manager.async_shutdown()


async def test_state_changing_supersession_relinquishes_preview_recovery(hass, monkeypatch):
    coordinator = _coordinator()
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    session_id = _open(manager, owner, [])

    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=_item("Preview"),
    )
    await manager.async_wait_idle("entry-a")
    await manager.async_supersede_device("entry-a", reason="home_assistant_control")
    outcomes = await manager.async_cancel(session_id=session_id, owner=owner, config_entry_id="entry-a")

    assert outcomes == ()
    coordinator.async_restore_effect_control_state.assert_not_awaited()
    await manager.async_shutdown()


async def test_unplanned_subscription_loss_revokes_preview_recovery(hass, monkeypatch):
    coordinator = _coordinator()
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    session_id = _open(manager, owner, [])
    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=_item("Preview"),
    )
    await manager.async_wait_idle("entry-a")
    coordinator._notification_token = object()

    outcomes = await manager.async_cancel(session_id=session_id, owner=owner, config_entry_id="entry-a")

    assert [outcome.outcome for outcome in outcomes] == [PreviewCancellationOutcome.FAILED]
    coordinator.async_restore_effect_control_state.assert_not_awaited()
    await manager.async_shutdown()


async def test_unexpected_loss_revokes_recovery_after_planned_release(hass, monkeypatch):
    coordinator = _coordinator()
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    session_id = _open(manager, owner, [])
    for sequence in (1, 2):
        await manager.async_queue_snapshot(
            session_id=session_id,
            owner=owner,
            config_entry_id="entry-a",
            sequence=sequence,
            updated_at=f"2026-08-17T00:00:0{sequence}Z",
            item=_item(f"Preview {sequence}"),
        )
        await manager.async_wait_idle("entry-a")
        if sequence == 1:
            coordinator._notification_token = object()
            coordinator._planned_release_generation += 1

    coordinator._notification_token = object()
    coordinator._recovery_invalidation_generation += 1
    outcomes = await manager.async_cancel(session_id=session_id, owner=owner, config_entry_id="entry-a")

    assert [outcome.outcome for outcome in outcomes] == [PreviewCancellationOutcome.FAILED]
    coordinator.async_restore_effect_control_state.assert_not_awaited()
    await manager.async_shutdown()


async def test_cancel_after_recovery_capture_before_first_write_reports_not_written(hass, monkeypatch):
    coordinator = _coordinator()
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    session_id = _open(manager, owner, [])
    captured, release = asyncio.Event(), asyncio.Event()
    prepare_recovery = manager._async_prepare_recovery

    async def gated_recovery(*args, **kwargs):
        await prepare_recovery(*args, **kwargs)
        captured.set()
        await release.wait()

    monkeypatch.setattr(manager, "_async_prepare_recovery", gated_recovery)
    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=_item("Capture"),
    )
    await captured.wait()
    cancellation = asyncio.create_task(
        manager.async_cancel(session_id=session_id, owner=owner, config_entry_id="entry-a")
    )
    await asyncio.sleep(0)
    release.set()
    outcomes = await cancellation

    assert [outcome.outcome for outcome in outcomes] == [PreviewCancellationOutcome.NOT_WRITTEN]
    coordinator.async_preview_write.assert_not_awaited()
    coordinator.async_restore_effect_control_state.assert_not_awaited()
    await manager.async_shutdown()


async def test_parameterized_resident_scene_rejects_live_before_write(hass, monkeypatch):
    coordinator = GoveeBLECoordinator(
        hass,
        "AA:BB:CC:DD:EE:FF",
        "H617A",
        configuration_url="homeassistant://ha-govee-led-ble/editor/entry-a",
    )
    scene = next(entry for entry in SCENE_ENTRIES["H617A"] if entry.param)
    baseline = _known_static_baseline(coordinator)
    state = replace(
        baseline,
        mode="scene",
        scene_code=scene_selector_code("H617A", scene, profile=coordinator.profile),
        effect=None,
    )
    coordinator.capture_effect_control_state = MagicMock(return_value=state)
    monkeypatch.setattr(coordinator, "async_prepare_static_baseline", AsyncMock(return_value=baseline))
    coordinator.async_preview_preflight = AsyncMock()
    coordinator.async_preview_write = AsyncMock()
    manager, _cache = await _manager(hass, monkeypatch, coordinator, strict_recovery=True)
    owner = object()
    events: list[PreviewStatus] = []
    session_id = _open(manager, owner, events)

    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=_item("New preview"),
    )
    await manager.async_wait_idle("entry-a")

    assert events[-1].phase is PreviewPhase.FAILED
    assert events[-1].error_code == "state_not_restorable"
    coordinator.async_preview_write.assert_not_awaited()
    await manager.async_shutdown()


def test_incomplete_resident_music_and_video_targets_are_not_recoverable(hass):
    from tests.test_h6199_capabilities import set_qualified_identity

    music = GoveeBLECoordinator(
        hass,
        "AA:BB:CC:DD:EE:01",
        "H617A",
        configuration_url=None,
    )
    music_state = replace(
        _known_static_baseline(music),
        mode="music",
        is_on=False,
        music_mode="hopping",
        music_model="H617A",
        music_body=None,
    )
    assert not music.preview_recovery_target_available(music_state)

    video = GoveeBLECoordinator(
        hass,
        "AA:BB:CC:DD:EE:02",
        "H605C",
        configuration_url=None,
    )
    video_state = replace(
        _known_static_baseline(video),
        mode="video",
        video_mode="movie",
        video_parameters=None,
    )
    assert not video.preview_recovery_target_available(video_state)

    native_video = GoveeBLECoordinator(
        hass,
        "AA:BB:CC:DD:EE:03",
        "H6199",
        configuration_url=None,
    )
    set_qualified_identity(native_video)
    native_video_state = replace(
        _known_static_baseline(native_video),
        mode="video",
        video_mode="movie",
        video_parameters=None,
    )
    assert native_video.preview_recovery_target_available(native_video_state)


async def test_unload_waits_for_owned_live_restoration(hass, monkeypatch):
    coordinator = _coordinator()
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    session_id = _open(manager, owner, [])
    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=_item("Written"),
    )
    await manager.async_wait_idle("entry-a")
    entered, release = asyncio.Event(), asyncio.Event()

    async def restore(*_args, **_kwargs):
        entered.set()
        await release.wait()
        return True

    coordinator.async_restore_effect_control_state.side_effect = restore
    cancellation = asyncio.create_task(
        manager.async_cancel(session_id=session_id, owner=owner, config_entry_id="entry-a")
    )
    await entered.wait()
    unload = asyncio.create_task(manager.async_unload_device("entry-a"))
    await asyncio.sleep(0)
    assert not unload.done()
    release.set()
    outcomes = await cancellation
    await unload

    assert [outcome.outcome for outcome in outcomes] == [PreviewCancellationOutcome.RESTORED]
    assert "entry-a" not in manager._devices
    await manager.async_shutdown()


async def test_shutdown_marks_active_sequence_incomplete_and_rejects_new_sessions(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator()
    write_started = asyncio.Event()
    release_write = asyncio.Event()

    async def write(packet: bytes) -> None:
        write_started.set()
        await release_write.wait()
        coordinator.writes.append(packet)

    coordinator.async_preview_write.side_effect = write
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    events: list[PreviewStatus] = []
    session_id = _open(manager, owner, events)
    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=_item("shutdown"),
    )
    await write_started.wait()

    shutdown = asyncio.create_task(manager.async_shutdown())
    await asyncio.sleep(0)
    release_write.set()
    await shutdown

    assert any(
        event.phase is PreviewPhase.FAILED
        and event.error_code == "shutdown_incomplete"
        and event.write_disposition is PreviewWriteDisposition.MAY_HAVE_STARTED
        for event in events
    )
    with pytest.raises(PreviewShutdownError):
        manager.open_session(owner=object())


async def test_scene_preview_validation_errors(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator()
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    session_id = _open(manager, owner, [])
    speed_scene = next(entry for entry in SCENE_ENTRIES["H617A"] if entry.speed is not None)
    no_speed_scene = next(entry for entry in SCENE_ENTRIES["H617A"] if entry.speed is None)

    with pytest.raises(PreviewError, match="does not expose"):
        await manager.async_queue_scene(
            session_id=session_id,
            owner=owner,
            config_entry_id="entry-a",
            sequence=1,
            updated_at="2026-08-17T00:00:00Z",
            scene_id=no_speed_scene.scene_id,
            effect_id=no_speed_scene.effect_id,
            speed_index=1,
        )
    assert speed_scene.speed is not None
    with pytest.raises(PreviewError, match="outside"):
        await manager.async_queue_scene(
            session_id=session_id,
            owner=owner,
            config_entry_id="entry-a",
            sequence=1,
            updated_at="2026-08-17T00:00:00Z",
            scene_id=speed_scene.scene_id,
            effect_id=speed_scene.effect_id,
            speed_index=speed_scene.speed.option_count,
        )
    await manager.async_shutdown()


@pytest.mark.parametrize("fresh", [False, True])
async def test_toggle_only_live_preview_uses_fresh_external_policy(hass, monkeypatch, virtual_clock, fresh):
    from custom_components.ha_govee_led_ble.generated_protocol_adapter import build_blank_screen_query
    from custom_components.ha_govee_led_ble.video_applicability import video_identity_fields
    from tests.test_h6099 import frame

    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H6099", configuration_url="test")
    coordinator._notify_callback(None, bytearray(frame("aaa90a0600020a007800")))
    coordinator.is_on = True
    monkeypatch.setattr(
        coordinator, "async_prepare_static_baseline", AsyncMock(return_value=_known_static_baseline(coordinator))
    )
    monkeypatch.setattr(coordinator, "preview_recovery_target_available", lambda _state: True)
    client = MagicMock(is_connected=True, write_gatt_char=AsyncMock(), disconnect=AsyncMock())
    coordinator._client = client
    monkeypatch.setattr(coordinator, "_ensure_connected", AsyncMock(return_value=client))
    monkeypatch.setattr(coordinator, "_renew_foreground_lease", lambda: None)
    refresh = coordinator.refresh_state

    async def immediate_refresh(request=DEFAULT_REFRESH_REQUEST):
        return await refresh(replace(request, timeout=0.01))

    monkeypatch.setattr(coordinator, "refresh_state", immediate_refresh)

    async def reconnect(**kwargs):
        coordinator._clear_client_state(client)
        coordinator._client = client
        coordinator._confirmed_identity_fields.update(video_identity_fields(coordinator.profile))

    monkeypatch.setattr(coordinator, "async_preview_preflight", reconnect)
    monkeypatch.setattr(coordinator, "async_observe_effect", AsyncMock(return_value=True))
    retained_policy_expectations: list[dict[str, object]] = []

    async def transmit(_uuid, packet, **kwargs):
        if packet == build_blank_screen_query("H6099") and fresh:
            coordinator._notify_callback(None, bytearray(frame("aaa90a0600011e00f000")))
        elif packet[:3] == bytes.fromhex("aa0501"):
            coordinator._notify_callback(None, bytearray(frame("aa0500000832000228")))
        elif packet[:3] == bytes.fromhex("33a90a"):
            target = manager._health_targets["entry-a"]
            retained_policy_expectations.append(dict(target.expectations))

    client.write_gatt_char.side_effect = transmit
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    verify = AsyncMock()
    monkeypatch.setattr(manager, "_async_verify", verify)
    owner, events = object(), []
    session_id = _open(manager, owner, events)
    try:
        await manager.async_queue_snapshot(
            session_id=session_id,
            owner=owner,
            config_entry_id="entry-a",
            sequence=1,
            updated_at="2026-09-15T00:00:00Z",
            item=LibraryItem.new("Toggle", VideoProfile("H6099", "movie", True, 70, False, 40, None, None, True)),
        )
        await asyncio.wait_for(manager.async_wait_idle("entry-a"), 1)
        writes = [call.args[1] for call in client.write_gatt_char.await_args_list]
        assert build_blank_screen_query("H6099") in writes
        blank_writes = [packet for packet in writes if packet[:3] == bytes.fromhex("33a90a")]
        assert blank_writes == ([build_blank_screen(True, "H6099", 1, 30, 240)] if fresh else [])
        if fresh:
            assert retained_policy_expectations[-1] == {
                **retained_policy_expectations[-1],
                "blank_screen": True,
                "blank_screen_detection": 1,
                "blank_screen_low_brightness_duration_seconds": 30,
                "blank_screen_same_tone_duration_seconds": 240,
            }
            verify.assert_awaited_once()
            assert verify.await_args is not None
            assert verify.await_args.args[2]["blank_screen_low_brightness_duration_seconds"] == 30
            assert verify.await_args.args[2]["blank_screen_same_tone_duration_seconds"] == 240
        assert any(event.phase is (PreviewPhase.WRITTEN if fresh else PreviewPhase.FAILED) for event in events)
        assert not coordinator._lock.locked() and not coordinator._control_arbiter.locked()
    finally:
        await manager.async_shutdown()


async def test_h8604_live_cancel_restores_policy_when_toggle_unchanged(hass, monkeypatch):
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H8604", configuration_url="test")
    coordinator.pact_type, coordinator.pact_code = 2, 1
    coordinator._resolve_device_profile()
    coordinator.subordinate_20_version = "2.02.11"
    coordinator.subordinate_21_version = "2.01.11"
    coordinator._confirmed_identity_fields.update(frozenset({"subordinate_20_version", "subordinate_21_version"}))
    coordinator._notify_callback(None, bytearray(frame("aaa90c03007800")))
    coordinator._notify_callback(None, bytearray(frame("aaa90e0146")))
    coordinator.is_on = True
    monkeypatch.setattr(
        coordinator, "async_prepare_static_baseline", AsyncMock(return_value=_known_static_baseline(coordinator))
    )
    monkeypatch.setattr(coordinator, "preview_recovery_target_available", lambda _state: True)
    client = MagicMock(is_connected=True, write_gatt_char=AsyncMock(), disconnect=AsyncMock())
    coordinator._client = client
    coordinator._notification_token = object()
    monkeypatch.setattr(coordinator, "_ensure_connected", AsyncMock(return_value=client))
    monkeypatch.setattr(coordinator, "_renew_foreground_lease", lambda: None)
    monkeypatch.setattr(coordinator, "async_preview_preflight", AsyncMock())
    monkeypatch.setattr(coordinator, "async_observe_effect", AsyncMock(return_value=True))
    restore = coordinator.async_restore_effect_control_state
    monkeypatch.setattr(coordinator, "async_restore_effect_control_state", AsyncMock(wraps=restore))
    restore_video = coordinator._restore_video_controls
    restore_video_mock = AsyncMock(wraps=restore_video)
    monkeypatch.setattr(coordinator, "_restore_video_controls", restore_video_mock)
    queries = 0

    async def transmit(_uuid, packet, **_kwargs):
        nonlocal queries
        if packet == build_blank_screen_query("H8604"):
            queries += 1
            coordinator._notify_callback(None, bytearray(frame("aaa90c03007800")))
        elif packet[:3] == bytes.fromhex("aa0501"):
            coordinator._notify_callback(None, bytearray(frame("aa05150107d0")))
        elif packet[:3] == bytes.fromhex("aaa90e"):
            coordinator._notify_callback(None, bytearray(frame("aaa90e0146")))

    client.write_gatt_char.side_effect = transmit
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner, events = object(), []
    session_id = _open(manager, owner, events)
    item = LibraryItem.new(
        "Toggle",
        VideoProfile(
            "H8604",
            "movie",
            True,
            55,
            False,
            50,
            None,
            None,
            False,
            blank_screen_duration_seconds=300,
        ),
    )
    try:
        await manager.async_queue_snapshot(
            session_id=session_id,
            owner=owner,
            config_entry_id="entry-a",
            sequence=1,
            updated_at="2026-09-15T00:00:00Z",
            item=item,
        )
        await manager.async_wait_idle("entry-a")
        outcomes = await manager.async_cancel(session_id=session_id, owner=owner, config_entry_id="entry-a")
        await manager.async_wait_idle("entry-a")
        assert outcomes
        coordinator.async_restore_effect_control_state.assert_awaited()
        restore_video_mock.assert_awaited_once()
        assert "blank_screen_policy" in (
            coordinator.async_restore_effect_control_state.await_args.args[0].video_restore_controls or ()
        )
        assert coordinator.async_restore_effect_control_state.await_args.args[0].blank_screen_duration_seconds == 120
        writes = [call.args[1] for call in client.write_gatt_char.await_args_list]
        assert frame("33a90e0137") in writes
        assert frame("33a90e0146") in writes
        assert build_blank_screen(False, "H8604", duration_seconds=300) in writes
        assert build_blank_screen(False, "H8604", duration_seconds=120) in writes
        assert coordinator.blank_screen_duration_seconds == 120
        assert queries >= 1
    finally:
        await manager.async_shutdown()


async def test_h8604_live_deferred_hdmi_contradiction_updates_verification(hass, monkeypatch):
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H8604", configuration_url="test")
    coordinator.pact_type, coordinator.pact_code = 2, 1
    coordinator._resolve_device_profile()
    coordinator.subordinate_20_version = "1.00.00"
    coordinator.subordinate_21_version = "1.00.00"
    coordinator._confirmed_identity_fields.update(frozenset({"subordinate_20_version", "subordinate_21_version"}))
    coordinator.is_on = True
    monkeypatch.setattr(
        coordinator, "async_prepare_static_baseline", AsyncMock(return_value=_known_static_baseline(coordinator))
    )
    monkeypatch.setattr(coordinator, "preview_recovery_target_available", lambda _state: True)
    client = MagicMock(is_connected=True, write_gatt_char=AsyncMock(), disconnect=AsyncMock())
    coordinator._client = client
    coordinator._notification_token = object()
    monkeypatch.setattr(coordinator, "_ensure_connected", AsyncMock(return_value=client))
    monkeypatch.setattr(coordinator, "_renew_foreground_lease", lambda: None)
    monkeypatch.setattr(coordinator, "async_preview_preflight", AsyncMock())

    async def transmit(_uuid, packet, **_kwargs):
        if packet == build_hdmi_input(None, "H8604", profile=coordinator.profile):
            coordinator._notify_callback(None, bytearray(frame("aaa9030202f0")))

    client.write_gatt_char.side_effect = transmit
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner, events = object(), []
    session_id = _open(manager, owner, events)
    try:
        await manager.async_queue_snapshot(
            session_id=session_id,
            owner=owner,
            config_entry_id="entry-a",
            sequence=1,
            updated_at="2026-09-15T00:00:00Z",
            item=LibraryItem.new(
                "HDMI",
                VideoProfile("H8604", "movie", True, 50, False, 50, None, None, None, hdmi_input=1),
            ),
        )
        await manager.async_wait_idle("entry-a")
        assert "video_hdmi_input" not in coordinator._expected_state
        assert await coordinator.async_observe_effect({"video_hdmi_input": 1}, timeout=0.1) is False
        assert coordinator.video_hdmi_input == 2
    finally:
        await manager.async_shutdown()


async def test_h8604_live_video_to_non_video_restores_after_reconnect(hass, monkeypatch):
    from custom_components.ha_govee_led_ble import effect_preview
    from custom_components.ha_govee_led_ble.generated_protocol_adapter import build_video_mode, build_video_saturation

    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H8604", configuration_url="test")
    coordinator.pact_type, coordinator.pact_code = 2, 1
    coordinator._resolve_device_profile()
    coordinator.subordinate_20_version = "2.02.11"
    coordinator.subordinate_21_version = "2.01.11"
    coordinator._confirmed_identity_fields.update(frozenset({"subordinate_20_version", "subordinate_21_version"}))

    async def write_char(_uuid, packet, **_kwargs):
        nonlocal current_mode_reply
        if packet[:3] == bytes.fromhex("330500"):
            body = bytearray(packet)
            body[0] = 0xAA
            current_mode_reply = frame(body[:19].hex())
            coordinator._notify_callback(None, bytearray(current_mode_reply))

    client = MagicMock(is_connected=True, write_gatt_char=AsyncMock(side_effect=write_char), disconnect=AsyncMock())
    coordinator._client = client
    coordinator._notification_token = object()
    coordinator._notification_subscription_ready = True
    coordinator._notify_started_monotonic = 1.0
    coordinator._notify_callback(None, bytearray(frame("aa20322e30322e3131")))
    coordinator._notify_callback(None, bytearray(frame("aa21322e30312e3131")))
    coordinator._notify_callback(None, bytearray(frame("aa0101")))
    coordinator._notify_callback(None, bytearray(frame("aa0432")))
    coordinator._notify_callback(None, bytearray(frame("aa0500000928000202")))
    assert coordinator.video_mode == "movie"
    assert coordinator.video_mode_saturation_byte == 40
    assert coordinator.video_sound_effects_softness == 2

    current_mode_reply = frame("aa0500000928000202")

    async def refresh(_request=None):
        coordinator._notify_callback(None, bytearray(frame("aa0101")))
        coordinator._notify_callback(None, bytearray(frame("aa0432")))
        coordinator._notify_callback(None, bytearray(current_mode_reply))
        return True

    monkeypatch.setattr(coordinator, "_ensure_connected", AsyncMock(return_value=client))
    monkeypatch.setattr(coordinator, "_renew_foreground_lease", lambda: None)
    monkeypatch.setattr(coordinator, "async_preview_preflight", AsyncMock())
    monkeypatch.setattr(coordinator, "async_observe_effect", AsyncMock(return_value=True))
    monkeypatch.setattr(coordinator, "async_admit_effect_selection", AsyncMock())
    monkeypatch.setattr(coordinator, "refresh_state", AsyncMock(side_effect=refresh))

    async def apply_static(_coordinator, _compiled, *, writer, **_kwargs):
        nonlocal current_mode_reply
        await writer(b"static-preview")
        current_mode_reply = frame("aa05150107d0")
        coordinator._notify_callback(None, bytearray(current_mode_reply))

    monkeypatch.setattr(effect_preview, "async_apply_compiled_profile", AsyncMock(side_effect=apply_static))
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner, events = object(), []
    session_id = _open(manager, owner, events)
    try:
        content = StaticRgbComposition(((17, 34, 51),) * coordinator.profile.segment_count)
        await manager.async_queue_snapshot(
            session_id=session_id,
            owner=owner,
            config_entry_id="entry-a",
            sequence=1,
            updated_at="2026-09-15T00:00:00Z",
            item=LibraryItem.new("Static preview", content),
        )
        await manager.async_wait_idle("entry-a")

        # Planned idle reconnect while the device is still in the previewed static mode.
        for field in list(coordinator._field_received_at):
            coordinator._field_received_at[field] = 1.0
        coordinator._client = client
        coordinator._notification_token = object()
        coordinator._notification_subscription_ready = True
        coordinator._notify_started_monotonic = 2.0
        coordinator._planned_release_generation += 1
        coordinator._confirmed_identity_fields.clear()
        coordinator._observe_pact(2, 1)
        coordinator._notify_callback(None, bytearray(frame("aa20322e30322e3131")))
        coordinator._notify_callback(None, bytearray(frame("aa21322e30312e3131")))
        coordinator._notify_callback(None, bytearray(frame("aa05150107d0")))
        assert coordinator.identity_fields_confirmed(frozenset({"subordinate_20_version", "subordinate_21_version"}))

        outcomes = await manager.async_cancel(session_id=session_id, owner=owner, config_entry_id="entry-a")
        await manager.async_wait_idle("entry-a")

        assert [outcome.outcome for outcome in outcomes] == [PreviewCancellationOutcome.RESTORED]
        writes = [call.args[1] for call in client.write_gatt_char.await_args_list]
        assert build_video_mode("movie", True, 40, False, 2, "H8604", profile=coordinator.profile) in writes
        register_prefix = build_video_saturation(40, "H8604", profile=coordinator.profile)[:3]
        assert not any(packet[:3] == register_prefix for packet in writes)
    finally:
        await manager.async_shutdown()


async def test_preview_acceptance_rejects_stale_unloading_and_incompatible_requests(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manager, _cache = await _manager(hass, monkeypatch, _coordinator())
    owner = object()
    session_id = _open(manager, owner, [])

    with pytest.raises(PreviewSequenceError, match="from 1"):
        await manager.async_queue_snapshot(
            session_id=session_id,
            owner=owner,
            config_entry_id="entry-a",
            sequence=0,
            updated_at="2026-08-17T00:00:00Z",
            item=_item("zero"),
        )

    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=_item("first"),
    )
    retry = await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:01Z",
        item=_item("same physical state"),
    )
    assert retry.accepted
    with pytest.raises(PreviewSequenceError, match="different desired states"):
        await manager.async_queue_snapshot(
            session_id=session_id,
            owner=owner,
            config_entry_id="entry-a",
            sequence=1,
            updated_at="2026-08-17T00:00:01Z",
            item=_item("different", 60),
        )
    await manager.async_wait_idle("entry-a")

    incompatible = LibraryItem.new(
        "Video",
        VideoProfile(
            "H6199",
            "movie",
            True,
            70,
            True,
            40,
            12,
            RelativeBrightness(80, 60, 55, 45),
            False,
        ),
    )
    with pytest.raises(PreviewError, match="not supported"):
        await manager.async_queue_snapshot(
            session_id=session_id,
            owner=owner,
            config_entry_id="entry-a",
            sequence=2,
            updated_at="2026-08-17T00:00:02Z",
            item=incompatible,
        )

    await manager.async_unload_device("entry-a")
    with pytest.raises(PreviewError, match="not loaded"):
        await manager.async_queue_snapshot(
            session_id=session_id,
            owner=owner,
            config_entry_id="entry-a",
            sequence=2,
            updated_at="2026-08-17T00:00:02Z",
            item=_item("unloading"),
        )
    await manager.async_load_device("entry-a")
    manager._stopping = True
    with pytest.raises(PreviewShutdownError):
        await manager.async_queue_snapshot(
            session_id=session_id,
            owner=owner,
            config_entry_id="entry-a",
            sequence=2,
            updated_at="2026-08-17T00:00:02Z",
            item=_item("stopping"),
        )
    await manager.async_shutdown()


async def test_pending_verification_is_cancelled_by_new_work_cancel_unload_and_shutdown(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from custom_components.ha_govee_led_ble import effect_preview

    coordinator = _coordinator()
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    session_id = _open(manager, owner, [])
    request = effect_preview._PreviewRequest(
        session_id=session_id,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        fingerprint="pending",
        generation=1,
        correlation_id="correlation",
        persist_default=False,
        content_kind="h617a_single",
        item=_item("pending"),
    )
    cleaning_up = asyncio.Event()
    release_cleanup = asyncio.Event()

    async def verify():
        try:
            await asyncio.Event().wait()
        finally:
            cleaning_up.set()
            await release_cleanup.wait()

    verification = asyncio.create_task(verify())
    await asyncio.sleep(0)
    manager._devices["entry-a"] = effect_preview._DeviceWorker(
        verification_task=verification,
        verification_request=request,
    )
    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=_item("new"),
    )
    await cleaning_up.wait()
    idle = asyncio.create_task(manager.async_wait_idle("entry-a"))
    try:
        await asyncio.sleep(0)
        assert not idle.done()
    finally:
        release_cleanup.set()
        await asyncio.gather(verification, idle, return_exceptions=True)

    verification = asyncio.create_task(asyncio.sleep(10))
    worker = manager._devices["entry-a"]
    worker.verification_task = verification
    worker.verification_request = replace(request, sequence=2)
    await manager.async_cancel(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
    )
    await asyncio.gather(verification, return_exceptions=True)

    verification = asyncio.create_task(asyncio.sleep(10))
    worker.pending = replace(request, sequence=3, generation=3)
    worker.verification_task = verification
    worker.verification_request = replace(request, sequence=3)
    await manager.async_unload_device("entry-a")
    await asyncio.gather(verification, return_exceptions=True)
    await manager.async_load_device("entry-a")

    worker = effect_preview._DeviceWorker(
        pending=replace(request, sequence=4, generation=4),
        verification_task=asyncio.create_task(asyncio.sleep(10)),
        verification_request=replace(request, sequence=4),
    )
    manager._devices["entry-a"] = worker
    await manager.async_shutdown()
    assert not manager._devices


async def test_repeated_pending_preview_cancellation_does_not_accumulate_generations(hass, monkeypatch):
    coordinator = _coordinator()
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    session_id = _open(manager, owner, [])
    for sequence in range(1, 51):
        await manager.async_queue_snapshot(
            session_id=session_id,
            owner=owner,
            config_entry_id="entry-a",
            sequence=sequence,
            updated_at="2026-08-17T00:00:00Z",
            item=_item("pending"),
        )
        await manager.async_cancel(session_id=session_id, owner=owner, config_entry_id="entry-a")
    await manager.async_wait_idle("entry-a")
    worker = manager._devices["entry-a"]
    assert not worker.cancelled_generations and not worker.cancelled_verifications
    assert not worker.verification_tasks
    await manager.async_shutdown()


async def test_compilation_failure_is_reported_without_writing(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator()
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    events: list[PreviewStatus] = []
    session_id = _open(manager, owner, events)
    from custom_components.ha_govee_led_ble import effect_preview

    def compile_failure(*_args, **_kwargs):
        raise ValueError("invalid")

    monkeypatch.setattr(effect_preview, "compile_application", compile_failure)
    with pytest.raises(PreviewError, match="invalid"):
        await manager.async_queue_snapshot(
            session_id=session_id,
            owner=owner,
            config_entry_id="entry-a",
            sequence=1,
            updated_at="2026-08-17T00:00:00Z",
            item=_item("invalid"),
        )
    await manager.async_wait_idle("entry-a")

    coordinator.async_preview_write.assert_not_awaited()
    assert not events
    assert not manager._devices
    assert manager._sessions[session_id].last_sequence == 0
    await manager.async_shutdown()


async def test_foreground_control_invalidates_preview_waiting_for_revision_preparation(hass, monkeypatch):
    from custom_components.ha_govee_led_ble import effect_preview

    coordinator = _coordinator(model="H619A")
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    session_id = _open(manager, owner, [])
    entered, finish = asyncio.Event(), asyncio.Event()

    async def prepare(_coordinator, **kwargs):
        entered.set()
        await finish.wait()
        return coordinator.profile

    monkeypatch.setattr(effect_preview, "async_prepare_effect_profile", prepare)
    request = asyncio.create_task(
        manager.async_queue_snapshot(
            session_id=session_id,
            owner=owner,
            config_entry_id="entry-a",
            sequence=1,
            updated_at="2026-08-17T00:00:00Z",
            item=_item("Older preview"),
            diy_code=24,
        )
    )
    try:
        await asyncio.wait_for(entered.wait(), 1)
        async with async_control_intent(coordinator, ControlIntent.USER):
            pass
        replay = await manager.async_queue_snapshot(
            session_id=session_id,
            owner=owner,
            config_entry_id="entry-a",
            sequence=1,
            updated_at="2026-08-17T00:00:00Z",
            item=_item("Older preview"),
            diy_code=24,
        )
        assert not replay.accepted
        assert replay.reason == "superseded_by_foreground"
        finish.set()
        first_attempt = await request
        assert not first_attempt.accepted
        assert first_attempt.reason == "superseded_by_foreground"
        replay_after_finish = await manager.async_queue_snapshot(
            session_id=session_id,
            owner=owner,
            config_entry_id="entry-a",
            sequence=1,
            updated_at="2026-08-17T00:00:00Z",
            item=_item("Older preview"),
            diy_code=24,
        )
        assert not replay_after_finish.accepted
        assert replay_after_finish.reason == "superseded_by_foreground"
        coordinator.async_preview_write.assert_not_awaited()
        assert manager._sessions[session_id].last_sequence == 0
    finally:
        finish.set()
        await asyncio.gather(request, return_exceptions=True)
        await manager.async_shutdown()


async def test_delayed_other_device_status_does_not_make_completed_sequence_replay(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator(readable=True)
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    original_lookup = hass.config_entries.async_get_entry
    first_entry = original_lookup("entry-a")
    assert first_entry is not None
    monkeypatch.setattr(
        hass.config_entries,
        "async_get_entry",
        lambda entry_id: (
            first_entry
            if entry_id == "entry-a"
            else SimpleNamespace(
                entry_id=entry_id,
                domain=DOMAIN,
                state=ConfigEntryState.LOADED,
                runtime_data=coordinator,
            )
            if entry_id == "entry-b"
            else None
        ),
    )
    first_observation = asyncio.Event()
    release_observation = asyncio.Event()
    observations = 0

    async def observe(*_args, **_kwargs):
        nonlocal observations
        observations += 1
        if observations == 1:
            first_observation.set()
            await release_observation.wait()
        return True

    coordinator.async_observe_effect.side_effect = observe
    owner = object()
    session_id = _open(manager, owner, [])
    first = _item("first device")
    second = _item("second device")

    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=first,
    )
    await first_observation.wait()
    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-b",
        sequence=2,
        updated_at="2026-08-17T00:00:01Z",
        item=second,
    )
    await manager.async_wait_idle("entry-b")
    writes = coordinator.async_preview_write.await_count
    release_observation.set()
    await manager.async_wait_idle("entry-a")

    replay = await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-b",
        sequence=2,
        updated_at="2026-08-17T00:00:01Z",
        item=second,
    )

    assert replay.accepted
    assert coordinator.async_preview_write.await_count == writes
    await manager.async_shutdown()


async def test_overlapping_revision_preparations_keep_the_newest_preview(hass, monkeypatch):
    from custom_components.ha_govee_led_ble import effect_preview

    coordinator = _coordinator(model="H619A")
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    session_id = _open(manager, owner, [])
    entered = [asyncio.Event(), asyncio.Event()]
    finish = [asyncio.Event(), asyncio.Event()]
    count = 0

    async def prepare(_coordinator, **kwargs):
        nonlocal count
        index = count
        count += 1
        entered[index].set()
        await finish[index].wait()
        return coordinator.profile

    monkeypatch.setattr(effect_preview, "async_prepare_effect_profile", prepare)
    requests = []
    try:
        for index in range(2):
            requests.append(
                asyncio.create_task(
                    manager.async_queue_snapshot(
                        session_id=session_id,
                        owner=owner,
                        config_entry_id="entry-a",
                        sequence=index + 1,
                        updated_at="2026-08-17T00:00:00Z",
                        item=_item(f"Preview {index + 1}"),
                        diy_code=24,
                    )
                )
            )
            await asyncio.wait_for(entered[index].wait(), 1)
        for index in range(2):
            finish[index].set()
            await requests[index]
        assert manager._sessions[session_id].last_sequence == 2
    finally:
        for event in finish:
            event.set()
        await asyncio.gather(*requests, return_exceptions=True)
        await manager.async_shutdown()


async def test_ineligible_preview_preserves_active_admission(hass, monkeypatch, effect_catalogue_targets):
    _broad, narrow = effect_catalogue_targets
    coordinator = _coordinator(model=narrow)
    coordinator.admit_preview = MagicMock()
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    events = []
    owner = object()
    session_id = _open(manager, owner, events)
    content = SingleEffect(0, 0, 50, ((255, 0, 0), (0, 0, 255)))
    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=LibraryItem.new("Valid", content),
    )
    pending = manager._devices["entry-a"].pending
    for invalid in (
        replace(content, variant=1),
        replace(content, speed=61),
        replace(content, palette=content.palette[:1]),
    ):
        with pytest.raises(PreviewError):
            await manager.async_queue_snapshot(
                session_id=session_id,
                owner=owner,
                config_entry_id="entry-a",
                sequence=2,
                updated_at="2026-08-17T00:00:00Z",
                item=LibraryItem.new("Invalid", invalid),
            )
        assert manager._devices["entry-a"].pending is pending
        assert manager._sessions[session_id].last_sequence == 1
        assert not any(event.phase is PreviewPhase.CANCELLED for event in events)
    coordinator.admit_preview.assert_called_once()
    coordinator.async_preview_preflight.assert_not_awaited()
    assert coordinator.is_on is False
    await manager.async_shutdown()


async def test_external_supersession_clears_pending_health_and_publishes_reason(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from custom_components.ha_govee_led_ble import effect_preview

    coordinator = _coordinator()
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    events: list[PreviewStatus] = []
    session_id = _open(manager, owner, events)
    request = effect_preview._PreviewRequest(
        session_id=session_id,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        fingerprint="pending",
        generation=1,
        correlation_id="correlation",
        persist_default=False,
        content_kind="h617a_single",
        item=_item("pending"),
    )
    manager._devices["entry-a"] = effect_preview._DeviceWorker(
        pending=request,
        latest_accepted_generation=1,
    )
    manager._health_targets["entry-a"] = effect_preview._HealthTarget(
        expectations={"effect": None},
        confirmed_confidence=ObservationConfidence.ACTIVATION_MATCH,
    )

    await manager.async_supersede_device("entry-a", reason="user_command")

    assert manager._devices["entry-a"].pending is None
    assert "entry-a" not in manager._health_targets
    assert any(event.phase is PreviewPhase.CANCELLED and event.error_code == "user_command" for event in events)
    await manager.async_shutdown()


@pytest.mark.parametrize("model", ["H6179", "H600A"])
async def test_preview_requires_observed_disposable_approval_before_preflight(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
    model: str,
) -> None:
    coordinator = _coordinator(model=model, readable=True)
    coordinator.diy_code = 0x1234
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    session_id = _open(manager, owner, [])

    with pytest.raises(PreviewError, match="explicit DIY destination"):
        await manager.async_queue_snapshot(
            session_id=session_id,
            owner=owner,
            config_entry_id="entry-a",
            sequence=1,
            updated_at="2026-09-03T00:00:00Z",
            item=_h6179_item() if model == "H6179" else _item("Bulb DIY"),
        )

    coordinator.async_preview_preflight.assert_not_awaited()
    coordinator.async_preview_write.assert_not_awaited()
    await manager.async_shutdown()


async def test_h6179_preview_decodes_workspace_and_selects_only_after_upload(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator(model="H6179", readable=True)
    coordinator.is_on = True
    coordinator.diy_code = 0x1234
    coordinator.refresh_state = AsyncMock(return_value=True)
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    events: list[PreviewStatus] = []
    session_id = _open(manager, owner, events)
    item = _h6179_item()
    compiled = compile_application(item, "H6179", diy_code=0x1234)
    assert isinstance(compiled, CompiledEffect)
    consent = approve_diy_destination_operation(coordinator, "entry-a", 0x1234)

    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-09-03T00:00:00Z",
        item=item,
        diy_code=0x1234,
        destination_consent=consent,
    )
    await manager.async_wait_idle("entry-a")

    assert coordinator.writes == [*compiled.upload_packets, compiled.activation_packet]
    coordinator.async_write_effect_sequence.assert_awaited_once()
    assert coordinator.async_write_effect_sequence.await_args.args[0] == list(compiled.upload_packets)
    coordinator.refresh_state.assert_not_awaited()
    assert coordinator.async_write_effect_sequence.await_args.kwargs["final_packet"] == compiled.activation_packet
    assert events[-1].phase is PreviewPhase.CONFIRMED
    assert manager._active_workspaces is not None
    workspace = manager._active_workspaces.get("entry-a")
    assert workspace is not None
    assert workspace.content == item.content
    await manager.async_shutdown()


async def test_preview_cancellation_during_destination_preparation_prevents_writes(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from custom_components.ha_govee_led_ble import effect_preview

    coordinator = _coordinator(model="H6179", readable=True)
    coordinator.diy_code = 0x1234
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    session_id = _open(manager, owner, [])
    consent = approve_diy_destination_operation(coordinator, "entry-a", 0x1234)
    entered = asyncio.Event()
    resume = asyncio.Event()

    async def prepare(*_args, **_kwargs):
        entered.set()
        await resume.wait()
        return consent

    monkeypatch.setattr(effect_preview, "async_prepare_diy_destination_consent", prepare)
    request = asyncio.create_task(
        manager.async_queue_snapshot(
            session_id=session_id,
            owner=owner,
            config_entry_id="entry-a",
            sequence=1,
            updated_at="2026-09-03T00:00:00Z",
            item=_h6179_item(),
            diy_code=0x1234,
            destination_consent_raw={
                "config_entry_id": consent.config_entry_id,
                "model": consent.model,
                "destination": consent.destination,
                "minimum": consent.minimum,
                "maximum": consent.maximum,
                "route": consent.route,
                "authority": consent.authority,
                "overwrite_confirmed": True,
            },
        )
    )
    await entered.wait()
    await manager.async_cancel(session_id=session_id, owner=owner)
    resume.set()

    with pytest.raises(PreviewError, match="cancelled during connection preparation"):
        await request
    assert coordinator.writes == []
    coordinator.async_preview_write.assert_not_awaited()
    await manager.async_shutdown()


async def test_preview_binds_destination_consent_before_cold_profile_preparation(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from custom_components.ha_govee_led_ble import effect_preview

    coordinator = _coordinator(model="H6053", readable=True)
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    session_id = _open(manager, owner, [])
    consent = approve_diy_destination_operation(coordinator, "entry-a", 24)
    order: list[str] = []

    async def prepare_consent(*_args, **_kwargs):
        order.append("consent")
        return consent

    async def prepare_profile(*_args, **_kwargs):
        order.append("profile")
        return coordinator.profile

    monkeypatch.setattr(effect_preview, "async_prepare_diy_destination_consent", prepare_consent)
    monkeypatch.setattr(effect_preview, "async_prepare_effect_profile", prepare_profile)

    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-09-03T00:00:00Z",
        item=_item("Cold DIY"),
        diy_code=24,
        destination_consent_raw={
            "config_entry_id": consent.config_entry_id,
            "model": consent.model,
            "destination": consent.destination,
            "minimum": consent.minimum,
            "maximum": consent.maximum,
            "route": consent.route,
            "authority": consent.authority,
            "overwrite_confirmed": True,
        },
    )

    assert order == ["consent", "profile"]
    await manager.async_shutdown()


@pytest.mark.parametrize("mode", ["custom", "scene"])
def test_preview_rejects_only_recoverable_resident_diy_destination(mode: str) -> None:
    compiled = compile_application(_h6179_item(), "H6179", diy_code=73)
    state = PriorControlState(
        mode,
        True,
        50,
        (1, 2, 3),
        diy_code=73 if mode == "custom" else None,
        scene_code=73 if mode == "scene" else None,
    )

    with pytest.raises(EffectRestorationError, match="only recoverable resident"):
        EffectPreviewManager._validate_preview_recovery_target(state, compiled)


def test_native_scene_live_rejects_same_selector_without_compiled_effect() -> None:
    scene = next(entry for entry in SCENE_ENTRIES["H6053"] if entry.name == "Deep sea")
    selector = scene_selector_code("H6053", scene, profile=get_profile("H6053"))

    with pytest.raises(EffectRestorationError, match="only recoverable resident scene selector"):
        EffectPreviewManager._validate_preview_recovery_target(
            PriorControlState(
                "scene",
                True,
                50,
                (1, 2, 3),
                scene_code=selector,
            ),
            None,
            target_selector=selector,
        )


@pytest.mark.parametrize("failure", ["changed_active", "authority"])
async def test_h6179_preview_consent_ignores_active_selector_and_revalidates_authority(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    coordinator = _coordinator(model="H6179", readable=True)
    coordinator.is_on = True
    consent = approve_diy_destination_operation(coordinator, "entry-a", 0x1234)
    if failure == "changed_active":
        coordinator.diy_code = 0x5678
    else:

        async def invalidate_authority(*_args, **_kwargs) -> None:
            coordinator._authorization_generation = 1

        coordinator.async_preview_preflight.side_effect = invalidate_authority
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    events: list[PreviewStatus] = []
    session_id = _open(manager, owner, events)

    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-09-03T00:00:00Z",
        item=_h6179_item(),
        diy_code=0x1234,
        destination_consent=consent,
    )
    await manager.async_wait_idle("entry-a")

    if failure == "changed_active":
        assert coordinator.writes
        assert events[-1].phase is not PreviewPhase.FAILED
    else:
        assert coordinator.writes == []
        coordinator.async_preview_write.assert_not_awaited()
        assert events[-1].phase is PreviewPhase.FAILED
        assert events[-1].write_disposition is PreviewWriteDisposition.NOT_STARTED
    await manager.async_shutdown()


async def test_native_effect_preview_profile_narrowing_rejects_before_power_or_upload(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator(model="H7025", readable=True)
    template = next(
        item
        for item in MODEL_EFFECT_CATALOGUES["H7025"].templates
        if isinstance(item.content, NativeEffect) and item.content.preset_id == 16
    )
    original_profile = coordinator.profile
    narrowed_seen = False

    async def narrow_profile(*, timeout: float) -> None:
        nonlocal narrowed_seen
        del timeout
        coordinator.profile = replace(
            original_profile,
            command_operations=frozenset({"power", "brightness", "static", "scene", "effect_upload"}),
        )
        narrowed_seen = True

    coordinator.async_preview_preflight.side_effect = narrow_profile
    coordinator.refresh_state = AsyncMock(return_value=True)
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    events: list[PreviewStatus] = []
    session_id = _open(manager, owner, events)

    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-10-21T00:00:00Z",
        item=LibraryItem.new(template.label, template.content),
    )
    await manager.async_wait_idle("entry-a")

    assert narrowed_seen
    assert coordinator.writes == []
    coordinator.async_preview_write.assert_not_awaited()
    assert events[-1].phase is PreviewPhase.FAILED
    assert events[-1].write_disposition is PreviewWriteDisposition.NOT_STARTED
    await manager.async_shutdown()


@pytest.mark.parametrize("pact_type", [1, 10])
async def test_h6179_preview_holds_previews_through_admission_check_before_selector(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
    pact_type: int,
) -> None:
    coordinator = GoveeBLECoordinator(
        hass,
        "AA:BB:CC:DD:EE:79",
        "H6179",
        configuration_url="homeassistant://ha-govee-led-ble/editor/entry-a",
    )
    coordinator.pact_type, coordinator.pact_code = pact_type, 1
    coordinator._resolve_device_profile()
    coordinator.is_on = True
    coordinator.diy_code = None
    baseline = _known_static_baseline(coordinator)
    coordinator._pre_mode_snapshot = baseline
    monkeypatch.setattr(coordinator, "async_prepare_static_baseline", AsyncMock(return_value=baseline))
    monkeypatch.setattr(coordinator, "preview_recovery_target_available", lambda _state: True)
    coordinator.async_preview_preflight = AsyncMock()  # type: ignore[method-assign]
    coordinator.refresh_state = AsyncMock(return_value=True)  # type: ignore[method-assign]
    item = _h6179_item()
    compiled = compile_application(item, "H6179", diy_code=0x1234, profile=coordinator.profile)
    assert isinstance(compiled, CompiledEffect)
    writes: list[bytes] = []
    user_entered = asyncio.Event()
    foreground: asyncio.Task[None] | None = None

    async def user_command() -> None:
        async with coordinator._control_arbiter.hold(ControlIntent.USER):
            user_entered.set()

    async def write_gatt_char(_uuid: str, packet: bytes, *, response: bool) -> None:
        nonlocal foreground
        assert response is False
        writes.append(packet)
        if len(writes) == len(compiled.upload_packets):
            foreground = asyncio.create_task(user_command())
            await asyncio.sleep(0)

    client = MagicMock(is_connected=True, write_gatt_char=AsyncMock(side_effect=write_gatt_char))
    coordinator._client = client
    coordinator._ensure_connected = AsyncMock(return_value=client)  # type: ignore[method-assign]
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    events: list[PreviewStatus] = []
    session_id = _open(manager, owner, events)

    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-09-03T00:00:00Z",
        item=item,
        diy_code=0x1234,
        destination_consent=approve_diy_destination_operation(coordinator, "entry-a", 0x1234),
    )
    await manager.async_wait_idle("entry-a")
    assert foreground is not None
    await foreground

    assert writes == list(compiled.upload_packets)
    assert compiled.activation_packet not in writes
    assert user_entered.is_set()
    assert coordinator._pre_mode_snapshot is baseline
    assert any(event.phase is PreviewPhase.CANCELLED and event.error_code == "superseded" for event in events)
    await manager.async_shutdown()


@pytest.mark.parametrize(
    ("observation", "phase", "error_code"),
    [
        (False, PreviewPhase.UNCONFIRMED, "device_state_mismatch"),
        (RuntimeError("read failed"), PreviewPhase.WRITTEN, None),
        ("timeout", PreviewPhase.WRITTEN, None),
    ],
)
async def test_preview_verification_reports_non_successful_readback(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
    observation: object,
    phase: PreviewPhase,
    error_code: str | None,
) -> None:
    coordinator = _coordinator(readable=True)
    if observation == "timeout":
        coordinator.async_observe_effect.side_effect = TimeoutError
    elif isinstance(observation, Exception):
        coordinator.async_observe_effect.side_effect = observation
    else:
        coordinator.async_observe_effect.return_value = observation
    manager, _cache = await _manager(
        hass,
        monkeypatch,
        coordinator,
        verify_timeout=0.01,
    )
    owner = object()
    events: list[PreviewStatus] = []
    session_id = _open(manager, owner, events)

    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=_item("verify"),
    )
    await manager.async_wait_idle("entry-a")

    assert events[-1].phase is phase
    assert events[-1].error_code == error_code
    await manager.async_shutdown()


async def test_unconfirmed_completed_sequence_replay_does_not_rewrite(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _coordinator(readable=True)
    coordinator.async_observe_effect.return_value = False
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    owner = object()
    session_id = _open(manager, owner, [])
    item = _item("unconfirmed replay")

    await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=item,
    )
    await manager.async_wait_idle("entry-a")
    writes = coordinator.async_preview_write.await_count
    replay = await manager.async_queue_snapshot(
        session_id=session_id,
        owner=owner,
        config_entry_id="entry-a",
        sequence=1,
        updated_at="2026-08-17T00:00:00Z",
        item=item,
    )

    assert replay.accepted
    assert coordinator.async_preview_write.await_count == writes
    await manager.async_shutdown()
