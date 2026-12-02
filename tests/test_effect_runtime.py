"""Effect Studio deployment transactions."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from hashlib import sha256
from types import MethodType, SimpleNamespace
from typing import Any
from unittest.mock import ANY, AsyncMock, MagicMock, call
from uuid import uuid4

import pytest
from bleak.exc import BleakError
from homeassistant.core import HomeAssistant

from custom_components.ha_govee_led_ble.const import MODEL_PROFILES, ReadDomain, device_profile, get_profile
from custom_components.ha_govee_led_ble.control_arbiter import BLEControlArbiter, ControlIntent, async_control_intent
from custom_components.ha_govee_led_ble.coordinator import GoveeBLECoordinator
from custom_components.ha_govee_led_ble.coordinator_refresh import DEFAULT_REFRESH_REQUEST, RefreshRequest
from custom_components.ha_govee_led_ble.coordinator_status import ParsedMode, parse_color_mode
from custom_components.ha_govee_led_ble.effect_active_workspace import (
    ActiveEffectWorkspace,
    ActiveEffectWorkspaceRepository,
)
from custom_components.ha_govee_led_ble.effect_backend import EffectBackend
from custom_components.ha_govee_led_ble.effect_catalogue import (
    MODEL_EFFECT_CATALOGUES,
    WORKSHOP_PROTOCOL_FIXTURES,
    diy_destination_route,
    resolve_catalogue_template,
)
from custom_components.ha_govee_led_ble.effect_compiler import (
    CompiledEffect,
    compile_application,
    compile_effect,
    compile_generic_diy,
    compile_palette_diy,
)
from custom_components.ha_govee_led_ble.effect_deployments import (
    DeploymentPhase,
    DeploymentRecord,
    EffectDeploymentRepository,
    ObservationConfidence,
    PriorControlState,
)
from custom_components.ha_govee_led_ble.effect_diy_destination import (
    DiyDestinationConsent,
    async_prepare_diy_destination_consent,
    diy_destination_authority,
)
from custom_components.ha_govee_led_ble.effect_domain import (
    BuiltinScene,
    CatalogueRef,
    EffectPair,
    LibraryItem,
    MultiEffect,
    MusicProfile,
    NativeEffect,
    Origin,
    PaintedEffect,
    PaletteDiyEffect,
    RelativeBrightness,
    SingleEffect,
    SourceKind,
    VideoProfile,
)
from custom_components.ha_govee_led_ble.effect_identity import (
    EffectDeviceCache,
    ObservedDeviceState,
    legacy_effect_selector_domain,
)
from custom_components.ha_govee_led_ble.effect_runtime import (
    EffectDeploymentEngine,
    _activation_matches,
    _DeploymentTransaction,
    _record_signature,
    async_apply_compiled_profile,
    async_preflight_compiled_profile,
    async_prepare_effect_control_state,
    compiled_observation,
    observable_signature_for_compiled,
    resolve_diy_code,
)
from custom_components.ha_govee_led_ble.generated_protocol_adapter import (
    build_blank_screen,
    build_blank_screen_query,
    build_brightness,
    build_hdmi_input,
    build_power,
    build_video_mode,
)
from custom_components.ha_govee_led_ble.layered_scene_decoder import decode_catalogue_layered_scene
from custom_components.ha_govee_led_ble.light_commands import build_color_rgb
from custom_components.ha_govee_led_ble.scenes import SCENE_ENTRIES
from custom_components.ha_govee_led_ble.transport import WRITE_UUID, xor_checksum
from custom_components.ha_govee_led_ble.video_applicability import video_identity_fields
from tests.coordinator_test_support import approve_diy_destination_operation, frame, qualify_coordinator_identity
from tests.storage_test_double import InMemoryVersionedDocumentStore
from tests.test_effect_preview import _EffectCoordinator, _known_static_baseline, _manager, _open
from tests.test_music_commands import _music_transport


def _item() -> LibraryItem:
    return LibraryItem.new(
        "Paint",
        PaintedEffect("clockwise", 50, 100, (None,) * 15),
    )


def _type04_item() -> LibraryItem:
    return LibraryItem.new("Test", SingleEffect(0, 0, 50, ((255, 0, 0),)))


def _sena_item() -> LibraryItem:
    return LibraryItem.new(
        "Sena",
        SingleEffect(
            9,
            9,
            50,
            (
                (255, 0, 0),
                (255, 127, 0),
                (255, 255, 0),
                (0, 255, 0),
                (0, 0, 255),
                (75, 0, 130),
                (148, 0, 211),
            ),
        ),
    )


def _flow_workspace(
    *,
    confidence: ObservationConfidence = ObservationConfidence.WRITE_COMPLETED,
) -> ActiveEffectWorkspace:
    return ActiveEffectWorkspace(
        config_entry_id="entry-a",
        model="H617A",
        selector_label="Flow",
        content=SingleEffect(
            9,
            9,
            50,
            (
                (255, 0, 0),
                (255, 128, 0),
                (255, 255, 0),
                (0, 255, 0),
                (0, 0, 255),
            ),
        ),
        origin=Origin(SourceKind.CATALOGUE_TEMPLATE, "h617a:flow:clockwise"),
        observable_signature="custom:24",
        updated_at="2026-08-26T00:01:00Z",
        generation=1,
        confidence=confidence,
    )


def _confirmed_saved_record(item: LibraryItem, *, diy_code: int = 24) -> DeploymentRecord:
    return DeploymentRecord(
        operation_id=uuid4(),
        config_entry_id="entry-a",
        diy_code=diy_code,
        phase=DeploymentPhase.CONFIRMED,
        compiler_version=1,
        artifact_sha256=sha256(item.content_hash.encode()).hexdigest(),
        updated_at="2026-08-26T00:00:00Z",
        target_mode="custom",
        content_kind="h617a_single",
        source_kind="saved_effect",
        selector_label=item.name,
        source_origin_kind=item.origin.kind.value,
        source_origin_id=item.origin.source_id,
        source_content_hash=item.content_hash,
        item_id=item.id,
        item_version=item.version,
        verification_confidence=ObservationConfidence.ACTIVATION_MATCH,
    )


@pytest.mark.parametrize(
    ("model", "changes", "expected"),
    [
        ("H617A", {"content_kind": "h617a_single"}, "custom:24"),
        ("H617E", {"content_kind": "h617a_painted"}, "custom:24"),
        ("H6199", {"content_kind": "palette_diy"}, "scene-code:24"),
        ("H6053", {"content_kind": "workshop"}, "scene-code:24"),
        ("H6053", {"content_kind": "shared_scene"}, "scene-code:24"),
        ("H617A", {"content_kind": "unknown"}, None),
        (
            "H617A",
            {"target_mode": "scene", "target_effect": "Aurora", "diy_code": None},
            "scene:Aurora",
        ),
        (
            "H617A",
            {"target_mode": "scene", "target_effect": "Aurora", "diy_code": 401},
            "scene-code:401",
        ),
        (
            "H617A",
            {"target_model": "H617E", "observable_signature": "custom:24"},
            None,
        ),
        (
            "H617A",
            {"target_model": "H617A", "observable_signature": "custom:24"},
            "custom:24",
        ),
    ],
)
def test_legacy_record_selector_acceptance_matrix(model, changes, expected) -> None:
    record = replace(_confirmed_saved_record(_type04_item()), target_model=None, observable_signature=None)
    assert _record_signature(replace(record, **changes), model) == expected


@pytest.mark.parametrize("model", ["H617A", "H617E"])
@pytest.mark.parametrize(
    "content",
    [
        PaintedEffect("clockwise", 50, 100, (None,) * 15),
        SingleEffect(0, 0, 50, ((255, 0, 0),)),
        MultiEffect((EffectPair(0, 0),), 50, ((255, 0, 0),)),
    ],
)
def test_legacy_diy_selector_policy_matches_current_compiler(model, content) -> None:
    compiled = compile_effect(LibraryItem.new("Legacy route", content), model, diy_code=321)

    domain = legacy_effect_selector_domain(get_profile(model), compiled.content_kind)
    assert domain is not None
    assert domain.value == compiled.selector_kind


def _h6199_item(*, family: int = 8, variant: int = 9) -> LibraryItem:
    return LibraryItem.new(
        "H6199 palette",
        PaletteDiyEffect("H6199", family, variant, 60, ((255, 0, 0), (0, 0, 255))),
    )


def _music_item(model: str = "H617A") -> LibraryItem:
    return LibraryItem.new(
        "Separation",
        MusicProfile(
            model,
            "separation" if model == "H617A" else "rolling",
            50,
            None if model == "H617A" else (1, 2, 3),
            None,
            {"point": 5} if model == "H617A" else {},
        ),
    )


def test_scene_activation_uses_name_only_when_raw_code_is_unavailable() -> None:
    record = replace(
        _confirmed_saved_record(_item()),
        target_mode="scene",
        target_effect="forest",
        diy_code=2163,
    )
    coordinator = SimpleNamespace(
        is_on=True,
        scene_code=212,
        effect="forest",
        diy_code=None,
        unknown_scene_code=None,
    )

    assert not _activation_matches(coordinator, record)
    coordinator.scene_code = None
    assert _activation_matches(coordinator, record)


def test_scene_activation_rejects_ambiguous_code_with_a_different_label() -> None:
    legacy = next(scene for scene in SCENE_ENTRIES["H617A"] if scene.name == "Aurora")
    record = replace(
        _confirmed_saved_record(_item(), diy_code=legacy.code),
        target_mode="scene",
        target_effect="aurora",
    )
    coordinator = SimpleNamespace(
        is_on=True,
        model="H617E",
        scene_code=legacy.code,
        effect="racing game-a",
        diy_code=None,
        unknown_scene_code=None,
    )

    assert not _activation_matches(coordinator, record)
    coordinator.effect = "aurora-a"
    assert _activation_matches(coordinator, record)


def _video_item() -> LibraryItem:
    return LibraryItem.new(
        "Movie",
        VideoProfile(
            "H6199",
            "movie",
            False,
            63,
            True,
            27,
            10,
            RelativeBrightness(20, 30, 40, 50),
            True,
        ),
    )


def test_compiled_observation_uses_read_domains_and_explicit_music_readback() -> None:
    music = compile_application(_music_item("H6199"), "H6199")
    music = replace(music, colour=None)
    expectations, confidence = compiled_observation(music)
    assert expectations == {"is_on": True, "music_mode": "rolling", "music_sensitivity": 50, "music_color": None}
    assert confidence is ObservationConfidence.SETTINGS_MATCH
    profile = replace(get_profile("H6199"), status_grammar="H617A")
    assert compiled_observation(music, profile=profile) == (expectations, confidence)
    profile = replace(profile, music_readback_fields=frozenset())
    assert compiled_observation(music, profile=profile) == (
        {"is_on": True, "music_mode": "rolling"},
        ObservationConfidence.MODE_MATCH,
    )
    profile = replace(profile, read_domains=frozenset({ReadDomain.POWER}), setup_required_read_domains=frozenset())
    assert compiled_observation(music, profile=profile) == (None, ObservationConfidence.UNKNOWN)
    video = compile_application(_video_item(), "H6199")
    expectations, confidence = compiled_observation(video)
    assert expectations is not None
    assert expectations["relative_brightness"] is None
    assert expectations["relative_brightness_left"] == 20
    assert expectations["relative_brightness_bottom"] == 50
    assert confidence is ObservationConfidence.SETTINGS_MATCH
    profile = replace(
        get_profile("H6199"),
        read_domains=frozenset({ReadDomain.POWER, ReadDomain.COLOUR_MODE}),
        setup_required_read_domains=frozenset(),
    )
    expectations, _ = compiled_observation(video, profile=profile)
    assert expectations is not None
    assert not any(key.startswith(("white_balance", "relative_brightness", "blank_screen")) for key in expectations)


def test_h6097_music_observation_claims_only_declared_readback_fields() -> None:
    music = compile_application(_music_item("H6097"), "H6097")
    profile = replace(get_profile("H6097"), status_grammar="synthetic")

    expectations, _ = compiled_observation(music, profile=profile)

    assert expectations == {"is_on": True, "music_mode": "rolling", "music_sensitivity": 50}


@pytest.mark.parametrize("mode", ["colour", "scene", "custom", "music", "video", "off"])
async def test_prior_preflight_refreshes_master_brightness_in_every_mode(mode):
    coordinator = _coordinator()
    coordinator.active_mode = mode
    coordinator.brightness_pct = 99

    async def refresh(request=DEFAULT_REFRESH_REQUEST):
        assert request.refresh_all is False
        assert request.query_segments is False
        assert ReadDomain.BRIGHTNESS in request.required_domains
        coordinator.brightness_pct = 37
        return True

    coordinator.refresh_state.side_effect = refresh
    engine = EffectDeploymentEngine(EffectDeploymentRepository(InMemoryVersionedDocumentStore()))
    assert await engine._async_prepare_prior_state(coordinator, compile_generic_diy(_item(), 800))
    assert engine._capture_prior_state(coordinator, config_entry_id="entry-a").brightness_pct == 37
    if mode in {"colour", "off"}:
        coordinator.async_refresh_segments.assert_awaited_once()
    else:
        coordinator.async_refresh_segments.assert_not_awaited()


@pytest.mark.parametrize("model", ["H7020", "H60A1", "H60A6"])
async def test_topology_independent_apply_does_not_require_ambiguous_segment_snapshot(model):
    coordinator = _coordinator()
    coordinator.model = model
    coordinator.profile = device_profile(model, 1, 3 if model == "H60A6" else 1)
    coordinator.active_mode = "colour"
    coordinator.async_refresh_segments.return_value = False

    assert await async_prepare_effect_control_state(coordinator, require_restorable_static=False)
    assert coordinator.refresh_state.await_args.args[0].query_segments is False
    coordinator.async_refresh_segments.assert_not_awaited()


async def test_truthy_mock_is_not_successful_preflight():
    coordinator = _coordinator()
    coordinator.refresh_state = AsyncMock()
    engine = EffectDeploymentEngine(EffectDeploymentRepository(InMemoryVersionedDocumentStore()))
    with pytest.raises(RuntimeError, match="Could not read"):
        await engine._async_prepare_prior_state(coordinator, compile_generic_diy(_item(), 800))
    coordinator.send_command.assert_not_awaited()


@pytest.mark.parametrize("kind,mode", [("music", "rolling"), ("video", "movie")])
async def test_profile_reconciliation_never_revives_settings_from_mode_only(kind, mode) -> None:
    repository = EffectDeploymentRepository(InMemoryVersionedDocumentStore())
    await repository.async_load()
    record = replace(
        _confirmed_saved_record(_music_item("H6199")),
        target_mode=kind,
        content_kind=f"{kind}_profile",
        diy_code=None,
        target_model="H6199",
        observable_signature=f"{kind}:{mode}",
        verification_confidence=ObservationConfidence.SETTINGS_MATCH,
    )
    await repository.async_put(record, expected_version=None)
    coordinator = _profile_coordinator("H6199")
    engine = EffectDeploymentEngine(repository)
    for observed_mode in ("rhythm" if kind == "music" else "game", mode):
        setattr(coordinator, f"{kind}_mode", observed_mode)
        observed = engine.reconcile_current(
            coordinator, config_entry_id="entry-a", observed_at="2026-08-26T00:02:00Z", refreshed=True
        )
        assert observed.matched_operation_id is None
        assert observed.active_effect is None
        assert observed.confidence is ObservationConfidence.UNKNOWN
    legacy = replace(record, target_model=None, observable_signature=None)
    await repository.async_put(legacy, expected_version=None)
    observed = engine.reconcile_current(
        coordinator, config_entry_id="entry-a", observed_at="2026-08-26T00:03:00Z", refreshed=True
    )
    assert observed.matched_operation_id is None


@pytest.mark.parametrize("kind,mode", [("music", "rolling"), ("video", "movie")])
async def test_current_saved_profile_survives_power_and_cache_reload_but_not_native_selection(kind, mode) -> None:
    repository = EffectDeploymentRepository(InMemoryVersionedDocumentStore())
    store = InMemoryVersionedDocumentStore()
    cache = EffectDeviceCache(store)
    await repository.async_load()
    await cache.async_load()
    record = replace(
        _confirmed_saved_record(_music_item("H6199") if kind == "music" else _video_item()),
        target_mode=kind,
        content_kind=f"{kind}_profile",
        diy_code=None,
        target_model="H6199",
        observable_signature=f"{kind}:{mode}",
        verification_confidence=ObservationConfidence.SETTINGS_MATCH,
    )
    await repository.async_put(record, expected_version=None)
    coordinator = _profile_coordinator("H6199")
    setattr(coordinator, f"{kind}_mode", mode)
    engine = EffectDeploymentEngine(repository, cache)
    engine.reconcile_current(
        coordinator,
        config_entry_id="entry-a",
        observed_at=record.updated_at,
        refreshed=True,
        matched_record=record,
    )
    coordinator.is_on = False
    off = engine.reconcile_current(
        coordinator,
        config_entry_id="entry-a",
        observed_at=record.updated_at,
        refreshed=True,
    )
    assert off.active_effect is not None
    assert off.confidence is ObservationConfidence.UNKNOWN
    assert off.to_public_dict()["active_effect"] is None
    await cache.async_flush()
    cache = EffectDeviceCache(store)
    await cache.async_load()
    engine = EffectDeploymentEngine(repository, cache)
    coordinator.is_on = True
    current = engine.reconcile_current(
        coordinator,
        config_entry_id="entry-a",
        observed_at=record.updated_at,
        refreshed=True,
    )
    assert current.active_effect is not None and current.active_effect.item_id == record.item_id
    assert current.confidence is ObservationConfidence.UNKNOWN

    coordinator.is_on = False
    engine.clear_active_origin("entry-a")
    await cache.async_flush()
    cache = EffectDeviceCache(store)
    await cache.async_load()
    coordinator.is_on = True
    for _ in range(2):
        native = EffectDeploymentEngine(repository, cache).reconcile_current(
            coordinator,
            config_entry_id="entry-a",
            observed_at=record.updated_at,
            refreshed=True,
        )
        assert native.active_effect is None and native.native_mode == mode


@pytest.mark.parametrize("recovered", [False, True])
@pytest.mark.parametrize("cancelled", [False, True])
async def test_profile_failure_restores_origin_only_after_successful_physical_recovery(hass, recovered, cancelled):
    repository, cache = await _repositories(hass)
    coordinator = _profile_coordinator("H6097")
    engine = EffectDeploymentEngine(repository, cache)
    original = LibraryItem.new("Saved movie", VideoProfile("H6097", "movie", True, 63, False, 27, None, None, None))
    saved = await engine.async_apply_saved(
        coordinator,
        original,
        config_entry_id="entry-a",
        updated_at="2026-08-26T00:00:00Z",
    )
    assert saved.phase is DeploymentPhase.CONFIRMED
    original_send = coordinator.send_command.side_effect
    error = asyncio.CancelledError if cancelled else RuntimeError

    async def interrupt(packet, **kwargs):
        await original_send(packet, **kwargs)
        if (kwargs.get("state_values") or {}).get("video_mode") == "game":
            intermediate = engine.reconcile_current(
                coordinator,
                config_entry_id="entry-a",
                observed_at=saved.updated_at,
                refreshed=False,
            )
            assert intermediate.active_effect is None
            raise error()

    async def restore(_prior, **kwargs):
        if recovered:
            coordinator.video_mode = "movie"
        return recovered

    coordinator.send_command.side_effect = interrupt
    coordinator.async_restore_effect_control_state = AsyncMock(side_effect=restore)
    candidate = LibraryItem.new("Saved game", VideoProfile("H6097", "game", True, 80, False, 27, None, None, None))
    with pytest.raises(error):
        await engine.async_apply_saved(
            coordinator,
            candidate,
            config_entry_id="entry-a",
            updated_at="2026-08-26T00:01:00Z",
        )
    coordinator.async_restore_effect_control_state.assert_awaited_once()
    for _ in range(2):
        observed = engine.reconcile_current(
            coordinator,
            config_entry_id="entry-a",
            observed_at=saved.updated_at,
            refreshed=True,
        )
        assert (observed.active_effect is not None) is recovered
        if recovered:
            assert observed.active_effect.item_id == original.id
            assert observed.confidence is ObservationConfidence.UNKNOWN


@pytest.mark.parametrize("model", ["H617A", "H6199"])
@pytest.mark.parametrize("source", ["saved", "snapshot"])
@pytest.mark.parametrize("collision", [False, True])
async def test_partial_observation_does_not_confirm_or_repeat_activation(
    hass: HomeAssistant, model, source, collision
) -> None:
    repository, cache = await _repositories(hass)
    workspaces = ActiveEffectWorkspaceRepository(InMemoryVersionedDocumentStore())
    await workspaces.async_load()
    diy_code = 800 if model == "H617A" else 73
    target_signature = f"custom:{diy_code}"
    previous_signature = target_signature if collision else "custom:24"
    previous_workspace = replace(_flow_workspace(), model=model, observable_signature=previous_signature)
    workspaces.set(previous_workspace)
    coordinator = _coordinator()
    coordinator.model = model
    coordinator.profile = get_profile(model)
    if model == "H8604":
        coordinator.subordinate_20_version = "1.00.00"
        coordinator.subordinate_21_version = "1.00.00"
    coordinator.diy_code = diy_code if model == "H6199" or collision else 24
    coordinator.scene_code = None
    coordinator.async_observe_effect = AsyncMock(return_value=None)
    coordinator.async_restore_effect_control_state = AsyncMock(return_value=True)
    item = (
        LibraryItem.new("Fade", PaletteDiyEffect("H6199", 0, 0, 20, ((30, 0, 0), (0, 0, 30))))
        if model == "H6199"
        else _item()
    )
    compiled = compile_application(item, model, diy_code=diy_code, profile=coordinator.profile)
    assert isinstance(compiled, CompiledEffect)
    engine = EffectDeploymentEngine(repository, cache, workspaces)
    apply = engine.async_apply_saved if source == "saved" else engine.async_apply_snapshot
    result = await apply(
        coordinator,
        item,
        config_entry_id="entry-a",
        updated_at="2026-08-11T00:00:00Z",
        diy_code=diy_code,
        **(
            {"destination_consent": approve_diy_destination_operation(coordinator, "entry-a", diy_code)}
            if model == "H6199"
            else {}
        ),
    )
    assert result.phase is DeploymentPhase.UNCERTAIN
    assert result.error_code == "device_state_unconfirmed"
    assert result.verification_confidence is ObservationConfidence.UNKNOWN
    assert repository.get(result.operation_id) == result
    assert result.prior_state is not None
    assert coordinator.async_observe_effect.await_count == 2
    assert coordinator.send_command.await_args_list == [call(packet) for packet in compiled.packets]
    coordinator.async_restore_effect_control_state.assert_not_awaited()
    assert workspaces.get("entry-a") == (None if collision else previous_workspace)
    observed = cache.get("entry-a")
    assert observed is not None
    assert observed.confidence is (
        ObservationConfidence.UNKNOWN if collision or model == "H6199" else previous_workspace.confidence
    )
    assert observed.matched_operation_id is None
    assert observed.active_effect is None


def _coordinator(*, readable: bool = True, model: str = "H617A"):
    profile = (
        get_profile(model)
        if readable
        else replace(get_profile(model), read_domains=frozenset(), setup_required_read_domains=frozenset())
    )
    coordinator = _EffectCoordinator(
        _control_arbiter=BLEControlArbiter(),
        address="AA:BB:CC:DD:EE:FF",
        model=model,
        profile=profile,
        is_on=True,
        brightness_pct=72,
        rgb_color=(1, 2, 3),
        color_temp_kelvin=None,
        effect=None,
        scene_code=None,
        unknown_scene_code=None,
        diy_code=None,
        music_mode="off",
        video_mode="off",
        music_sensitivity=50,
        music_calm=False,
        music_color=None,
        _music_body_revision=0,
        _blank_screen_notification_revision=0,
        _blank_screen_policy_revision=0,
        _profile_generation=0,
        _authorization_generation=0,
        send_command=AsyncMock(),
        refresh_state=AsyncMock(return_value=True),
        segment_colors=[(1, 2, 3)] * 15,
        segment_brightness=[100] * 15,
        segment_state_source="initial",
        _physical_ic_count_confirmed=True,
    )

    async def refresh_segments():
        coordinator.segment_state_source = "observed"
        return True

    coordinator.async_refresh_segments = AsyncMock(side_effect=refresh_segments)

    async def write_effect_sequence(
        packets,
        *,
        intent,
        before_write=None,
        attempt_started=None,
        retry_allowed=None,
        progress=None,
        write_guard=None,
        packet_state_values=None,
        state_values=None,
        expected_values=None,
        packet_write_guard=None,
        packet_on_write=None,
        require_upload_ack=False,
        upload_ack_index=None,
        writer=None,
    ) -> None:
        if attempt_started is not None:
            await attempt_started(1)
        if before_write is not None:
            await before_write()
        for index, packet in enumerate(packets, start=1):
            if write_guard is not None:
                write_guard()
            if packet_write_guard is not None:
                packet_write_guard(index - 1)
            if packet_on_write is not None:
                packet_on_write(index - 1)
            if packet_state_values is None:
                if state_values is None:
                    await coordinator.send_command(packet)
                else:
                    await coordinator.send_command(packet, state_values=state_values)
            else:
                await coordinator.send_command(packet, state_values=packet_state_values[index - 1])
            if progress is not None:
                await progress(index)

    coordinator.async_write_effect_sequence = AsyncMock(side_effect=write_effect_sequence)
    coordinator.async_write_music_sequence = MethodType(GoveeBLECoordinator.async_write_music_sequence, coordinator)

    async def observe(expectations, *, timeout):
        refreshed = await coordinator.refresh_state()
        return refreshed and all(getattr(coordinator, field, None) == value for field, value in expectations.items())

    coordinator.async_observe_effect = AsyncMock(side_effect=observe)
    return coordinator


def _profile_coordinator(model: str):
    from tests.test_h6199_capabilities import set_qualified_identity

    coordinator = _coordinator()
    coordinator._control_arbiter = BLEControlArbiter()
    coordinator._client = MagicMock(is_connected=True)
    coordinator._notification_token = object()
    coordinator._authorization_generation = 0
    coordinator._notify_started_monotonic = None
    coordinator._field_received_at = {}
    coordinator.model = model
    coordinator.profile = get_profile(model)
    if model == "H8604":
        coordinator.subordinate_20_version = "1.00.00"
        coordinator.subordinate_21_version = "1.00.00"
    if model == "H7020":
        coordinator.profile = replace(coordinator.profile, segment_count=15, physical_ic_count=15)
        coordinator.configured_strings = 1
        coordinator._configured_strings_confirmed = True
        coordinator._lock = asyncio.Lock()
        coordinator._ensure_connected = AsyncMock(return_value=coordinator._client)
        coordinator._read_configured_strings = AsyncMock(return_value=True)
    if model == "H6199":
        set_qualified_identity(coordinator)
    coordinator.active_mode = None
    coordinator._field_revisions = {}

    async def refresh(request=DEFAULT_REFRESH_REQUEST):
        if request.refresh_all or ReadDomain.BRIGHTNESS in (request.required_domains or frozenset()):
            for field in ("is_on", "brightness_pct", "color_mode"):
                coordinator._field_revisions[field] = coordinator._field_revisions.get(field, 0) + 1
        if "blank_screen" in request.display_settings:
            for field in (
                "blank_screen_detection",
                "blank_screen_low_brightness_duration_seconds",
                "blank_screen_same_tone_duration_seconds",
            ):
                coordinator._field_revisions[field] = coordinator._field_revisions.get(field, 0) + 1
        return True

    coordinator.refresh_state.side_effect = refresh

    async def send_command(_packet, *, write_guard=None, state_values=None):
        if write_guard is not None:
            write_guard()
        for field, value in (state_values or {}).items():
            setattr(coordinator, field, value)

    coordinator.send_command = AsyncMock(side_effect=send_command)
    coordinator.video_full_screen = True
    coordinator.video_saturation = 88
    coordinator.video_sound_effects = False
    coordinator.video_sound_effects_softness = 50
    coordinator.white_balance_red = 16
    coordinator.white_balance_blue = 3
    coordinator.white_balance_flag = 1
    coordinator.white_balance_default_flag = 1
    coordinator.white_balance_default_red = 16
    coordinator.white_balance_default_blue = 3
    coordinator.relative_brightness = 75
    coordinator.relative_brightness_left = 75
    coordinator.relative_brightness_top = 75
    coordinator.relative_brightness_right = 75
    coordinator.relative_brightness_bottom = 75
    coordinator.blank_screen = False
    coordinator.blank_screen_detection = 2
    coordinator.blank_screen_low_brightness_duration_seconds = 10
    coordinator.blank_screen_same_tone_duration_seconds = 120
    coordinator.music_separation_point = 1
    coordinator.music_separation_gradient = True
    coordinator.music_hopping_brightness = 50
    coordinator.music_piano_key_count = 15
    coordinator.music_fountain_direction = "clockwise"
    coordinator.music_daynight_segments = 1
    coordinator.music_daynight_speed = 10
    coordinator.music_daynight_gradient = False
    return coordinator


@pytest.mark.parametrize(
    ("model", "name", "code"),
    [("H7020", "Twilight", 2070), ("H6179", "Sunrise", 0), ("H6053", "Deep sea", 33104)],
)
async def test_scene_snapshot_does_not_require_disposable_diy_slot(model: str, name: str, code: int) -> None:
    coordinator = _profile_coordinator(model)
    coordinator.effect = "existing"
    coordinator.diy_code = None
    coordinator.async_observe_effect = AsyncMock(return_value=True)
    entry = next(scene for scene in SCENE_ENTRIES[model] if scene.name == name and scene.code == code)
    item = LibraryItem.new(
        name,
        BuiltinScene(CatalogueRef(model, entry.scene_id, entry.effect_id)),
    )
    compiled = compile_application(item, model, profile=coordinator.profile)
    assert isinstance(compiled, CompiledEffect)
    repository = EffectDeploymentRepository(InMemoryVersionedDocumentStore())
    await repository.async_load()

    result = await EffectDeploymentEngine(repository).async_apply_snapshot(
        coordinator,
        item,
        config_entry_id="entry-a",
        updated_at="2026-10-21T00:00:00Z",
    )

    assert result.phase is DeploymentPhase.CONFIRMED
    assert coordinator.send_command.await_count == len(compiled.packets)
    if model == "H6053":
        retained = coordinator._retained_scene_body
        assert retained is not None
        assert retained.packets == compiled.packets


@pytest.mark.parametrize("source", ["saved", "snapshot"])
async def test_authored_combination_applies_as_custom_content_with_a_scene_selector(source):
    from custom_components.ha_govee_led_ble.h60b0_effects import decode_combined_scene
    from custom_components.ha_govee_led_ble.native_effect import NativeEffect
    from tests.test_h60b0_effects import _combined_payloads

    combined = decode_combined_scene(CatalogueRef("H60B0", 0, 510), _combined_payloads()[0][1])
    item = LibraryItem.new("Combined", NativeEffect(model="H60B0", family=81, layers=(), combined=combined))
    coordinator = _profile_coordinator("H60B0")
    coordinator.profile = device_profile("H60B0", 1, 1)
    coordinator.async_observe_effect = AsyncMock(return_value=True)
    compiled = compile_application(item, coordinator.model, profile=coordinator.profile)
    repository = EffectDeploymentRepository(InMemoryVersionedDocumentStore())
    workspaces = ActiveEffectWorkspaceRepository(InMemoryVersionedDocumentStore())
    await repository.async_load()
    await workspaces.async_load()
    engine = EffectDeploymentEngine(repository, active_workspaces=workspaces)
    apply = engine.async_apply_saved if source == "saved" else engine.async_apply_snapshot

    result = await apply(coordinator, item, config_entry_id="entry-a", updated_at="2026-11-14T00:00:00Z")

    assert result.phase is DeploymentPhase.CONFIRMED
    assert result.target_mode == "custom" and result.target_effect is None
    assert result.observable_signature == observable_signature_for_compiled(compiled)
    assert [entry.args[0] for entry in coordinator.send_command.await_args_list] == list(compiled.packets)
    workspace = workspaces.get("entry-a")
    assert (workspace is not None) is (source == "snapshot")
    if workspace is not None:
        assert workspace.content == item.content


@pytest.mark.parametrize("failure", ["capacity", "save"])
async def test_snapshot_workspace_failure_does_not_replay_delivered_content(monkeypatch, failure):
    from custom_components.ha_govee_led_ble.effect_limits import MAX_ACTIVE_WORKSPACE_ENTRIES
    from custom_components.ha_govee_led_ble.effect_persistence_validation import EffectLimitError

    coordinator = _coordinator()
    coordinator.async_observe_effect = AsyncMock(return_value=True)
    coordinator.async_restore_effect_control_state = AsyncMock()
    repository = EffectDeploymentRepository(InMemoryVersionedDocumentStore())
    workspaces = ActiveEffectWorkspaceRepository(InMemoryVersionedDocumentStore())
    await repository.async_load()
    await workspaces.async_load()
    if failure == "capacity":
        for index in range(MAX_ACTIVE_WORKSPACE_ENTRIES):
            workspaces.set(replace(_flow_workspace(), config_entry_id=f"occupied-{index}", generation=index + 1))
    else:
        monkeypatch.setattr(workspaces, "set", MagicMock(side_effect=OSError("storage failed")))
    engine = EffectDeploymentEngine(repository, active_workspaces=workspaces)
    if failure == "capacity":
        with pytest.raises(EffectLimitError):
            await engine.async_apply_snapshot(
                coordinator, _item(), config_entry_id="entry-a", updated_at="2026-11-14T00:00:00Z"
            )
        coordinator.send_command.assert_not_awaited()
        assert repository.snapshot().records == ()
    else:
        result = await engine.async_apply_snapshot(
            coordinator, _item(), config_entry_id="entry-a", updated_at="2026-11-14T00:00:00Z"
        )
        assert result.phase is DeploymentPhase.CONFIRMED
        assert result.error_code == "workspace_storage_failed"
        assert repository.get_optional(result.operation_id) == result
        assert coordinator.send_command.await_count == len(
            compile_application(_item(), "H617A", diy_code=result.diy_code).packets
        )
    coordinator.async_restore_effect_control_state.assert_not_awaited()
    assert workspaces.get("entry-a") is None


@pytest.mark.parametrize("edited", [False, True])
async def test_h1771_native_scene_deployment_requires_ack_only_for_uploaded_edits(edited):
    from custom_components.ha_govee_led_ble.effect_scenes import _scene_content
    from custom_components.ha_govee_led_ble.native_effect import NativeDiyLayer, NativeEffect

    coordinator = _profile_coordinator("H1771")
    coordinator.effect = "existing"
    coordinator.diy_code = None
    coordinator.async_observe_effect = AsyncMock(return_value=True)
    entry = next(scene for scene in SCENE_ENTRIES["H1771"] if scene.name == "Dreamland")
    content = _scene_content(entry, CatalogueRef("H1771", entry.scene_id, entry.effect_id), None, None)
    assert isinstance(content, NativeEffect)
    if edited:
        first = content.layers[0]
        assert isinstance(first, NativeDiyLayer)
        content = replace(content, layers=(replace(first, speed=(first.speed + 1) % 101), content.layers[1]))
    item = LibraryItem.new("Dreamland", content)
    repository = EffectDeploymentRepository(InMemoryVersionedDocumentStore())
    await repository.async_load()

    result = await EffectDeploymentEngine(repository).async_apply_snapshot(
        coordinator, item, config_entry_id="entry-a", updated_at="2026-10-21T00:00:00Z"
    )
    assert result.phase is DeploymentPhase.CONFIRMED
    options = coordinator.async_write_effect_sequence.await_args.kwargs
    assert options.get("require_upload_ack", False) is edited
    if edited:
        assert options["upload_ack_index"] >= 0
    else:
        assert "upload_ack_index" not in options


@pytest.mark.parametrize("template_id", [17, 18, 19])
async def test_h7020_native_template_snapshot_uses_custom_capability(template_id: int) -> None:
    coordinator = _profile_coordinator("H7020")
    coordinator.diy_code = 321
    coordinator.effect = "existing"
    coordinator.async_observe_effect = AsyncMock(return_value=True)
    template = resolve_catalogue_template("H7020", f"template:native-diy:{template_id}")
    repository = EffectDeploymentRepository(InMemoryVersionedDocumentStore())
    await repository.async_load()

    result = await EffectDeploymentEngine(repository).async_apply_snapshot(
        coordinator,
        LibraryItem.new(template.label, template.content),
        config_entry_id="entry-a",
        updated_at="2026-10-21T00:00:00Z",
        diy_code=321,
        destination_consent=approve_diy_destination_operation(coordinator, "entry-a", 321),
    )

    assert result.phase is DeploymentPhase.CONFIRMED
    assert result.diy_code == 321
    assert coordinator.send_command.await_count > 1


async def test_h7020_native_template_snapshot_accepts_changed_active_selector() -> None:
    coordinator = _profile_coordinator("H7020")
    coordinator.diy_code = 320
    coordinator.effect = "existing"
    template = resolve_catalogue_template("H7020", "template:native-diy:17")
    repository = EffectDeploymentRepository(InMemoryVersionedDocumentStore())
    await repository.async_load()

    consent = approve_diy_destination_operation(coordinator, "entry-a", 321)
    coordinator.diy_code = 320
    result = await EffectDeploymentEngine(repository).async_apply_snapshot(
        coordinator,
        LibraryItem.new(template.label, template.content),
        config_entry_id="entry-a",
        updated_at="2026-10-21T00:00:00Z",
        diy_code=321,
        destination_consent=consent,
    )
    assert result.diy_code == 321


async def test_h6199_palette_accepts_changed_active_selector_after_compilation() -> None:
    coordinator = _coordinator()
    coordinator.model = "H6199"
    coordinator.profile = get_profile("H6199")
    coordinator.diy_code = 73
    item = _h6199_item()
    compiled = compile_palette_diy(item, 73)
    consent = approve_diy_destination_operation(coordinator, "entry-a", 73)
    coordinator.diy_code = 74
    repository = EffectDeploymentRepository(InMemoryVersionedDocumentStore())
    await repository.async_load()

    result = await EffectDeploymentEngine(repository).async_apply_saved(
        coordinator,
        item,
        config_entry_id="entry-a",
        updated_at="2026-10-21T00:00:00Z",
        diy_code=73,
        compiled=compiled,
        destination_consent=consent,
    )
    assert result.diy_code == 73


async def test_activation_retry_revalidates_destination_consent_before_write() -> None:
    coordinator = _coordinator()
    coordinator.model = "H6199"
    coordinator.profile = get_profile("H6199")
    compiled = compile_palette_diy(_h6199_item(), 73)
    consent = approve_diy_destination_operation(coordinator, "entry-a", 73)
    engine = EffectDeploymentEngine(EffectDeploymentRepository(InMemoryVersionedDocumentStore()))

    def guard() -> None:
        consent.require_current(coordinator)

    async def fail_first(_packet: bytes, **_kwargs: Any) -> None:
        coordinator._authorization_generation += 1
        raise BleakError("activation interrupted")

    coordinator.send_command.side_effect = fail_first

    with pytest.raises(ValueError, match="authority changed"):
        await engine._async_activate(coordinator, compiled, guard)

    coordinator.send_command.assert_awaited_once()


async def test_h6199_missing_destination_consent_rejects_before_power_or_upload() -> None:
    coordinator = _coordinator()
    coordinator.model = "H6199"
    coordinator.profile = get_profile("H6199")
    coordinator.is_on = False
    repository = EffectDeploymentRepository(InMemoryVersionedDocumentStore())
    await repository.async_load()

    with pytest.raises(ValueError, match="explicit overwrite confirmation"):
        await EffectDeploymentEngine(repository).async_apply_saved(
            coordinator,
            _h6199_item(),
            config_entry_id="entry-a",
            updated_at="2026-10-21T00:00:00Z",
            diy_code=73,
        )

    coordinator.send_command.assert_not_awaited()
    coordinator.async_write_effect_sequence.assert_not_awaited()


def test_diy_destination_consent_rejects_malformed_stale_and_wrong_device_values() -> None:
    coordinator = _coordinator()
    coordinator.model = "H6199"
    coordinator.profile = get_profile("H6199")
    valid = {
        "config_entry_id": "entry-a",
        "model": "H6199",
        "destination": 73,
        "minimum": 1,
        "maximum": 240,
        "route": diy_destination_route("H6199", coordinator.profile),
        "authority": diy_destination_authority(coordinator),
        "overwrite_confirmed": True,
    }

    for patch in (
        {"config_entry_id": "entry-b"},
        {"model": "H6179"},
        {"destination": True},
        {"destination": 241},
        {"minimum": 0},
        {"maximum": 255},
        {"route": "stale-route"},
        {"authority": "9:9"},
        {"overwrite_confirmed": False},
        {"overwrite_confirmed": 1},
    ):
        with pytest.raises(ValueError):
            DiyDestinationConsent.bind(coordinator, "entry-a", {**valid, **patch})

    consent = DiyDestinationConsent.bind(coordinator, "entry-a", valid)
    coordinator.diy_code = 74
    consent.require_current(coordinator)
    coordinator._authorization_generation += 1
    with pytest.raises(ValueError, match="authority changed"):
        consent.require_current(coordinator)


def test_diy_destination_authority_distinguishes_reloaded_coordinators() -> None:
    first = _coordinator()
    first.model = "H6199"
    first.profile = get_profile("H6199")
    first._physical_authority_id = "first-incarnation"
    second = _coordinator()
    second.model = "H6199"
    second.profile = get_profile("H6199")
    second._physical_authority_id = "second-incarnation"
    consent = approve_diy_destination_operation(first, "entry-a", 73)

    with pytest.raises(ValueError, match="authority changed"):
        consent.require_current(second)


async def test_disconnected_destination_consent_binds_to_prepared_subscription() -> None:
    coordinator = _coordinator()
    coordinator.model = "H6199"
    coordinator.profile = get_profile("H6199")
    coordinator._client = None
    coordinator._notification_token = None
    coordinator._physical_authority_id = "disconnected"
    coordinator._lock = asyncio.Lock()
    raw = {
        "config_entry_id": "entry-a",
        "model": "H6199",
        "destination": 73,
        "minimum": 1,
        "maximum": 240,
        "route": diy_destination_route("H6199", coordinator.profile),
        "authority": diy_destination_authority(coordinator),
        "overwrite_confirmed": True,
    }

    async def connect() -> None:
        coordinator._client = object()
        coordinator._notification_token = object()
        coordinator._physical_authority_id = "connected"
        coordinator._authorization_generation += 1

    coordinator._ensure_connected = AsyncMock(side_effect=connect)

    consent = await async_prepare_diy_destination_consent(coordinator, "entry-a", raw)

    consent.require_current(coordinator)
    assert consent.subscription is coordinator._notification_token
    coordinator._ensure_connected.assert_awaited_once_with()


@pytest.mark.parametrize("change", ["profile", "subscription"])
def test_diy_destination_consent_revalidates_profile_and_subscription(change: str) -> None:
    coordinator = _coordinator()
    coordinator.model = "H6199"
    coordinator.profile = get_profile("H6199")
    coordinator._client = object()
    coordinator._notification_token = object()
    consent = approve_diy_destination_operation(coordinator, "entry-a", 73)

    if change == "profile":
        coordinator.profile = replace(
            coordinator.profile,
            diy_requires_upload_ack=not coordinator.profile.diy_requires_upload_ack,
        )
        coordinator._profile_generation += 1
    else:
        coordinator._notification_token = object()
        coordinator._authorization_generation += 1

    with pytest.raises(ValueError, match="authority changed"):
        consent.require_current(coordinator)


async def test_native_effect_profile_narrowing_rejects_before_apply_power_or_upload() -> None:
    coordinator = _coordinator()
    coordinator.model = "H7025"
    coordinator.profile = get_profile("H7025")
    coordinator.is_on = False
    template = next(
        item
        for item in MODEL_EFFECT_CATALOGUES["H7025"].templates
        if isinstance(item.content, NativeEffect) and item.content.preset_id == 16
    )
    item = LibraryItem.new(template.label, template.content)
    compiled = compile_application(item, "H7025")
    assert isinstance(compiled, CompiledEffect)
    narrowed = replace(
        coordinator.profile,
        command_operations=frozenset({"power", "brightness", "static", "scene", "effect_upload"}),
    )
    coordinator.profile = narrowed
    repository = EffectDeploymentRepository(InMemoryVersionedDocumentStore())
    await repository.async_load()

    with pytest.raises(ValueError, match="activation route"):
        await EffectDeploymentEngine(repository).async_apply_saved(
            coordinator,
            item,
            config_entry_id="entry-a",
            updated_at="2026-10-21T00:00:00Z",
            compiled=compiled,
        )

    coordinator.send_command.assert_not_awaited()


class YieldingVersionedDocumentStore(InMemoryVersionedDocumentStore):
    async def async_save(self, data) -> None:
        await asyncio.sleep(0)
        await super().async_save(data)


def _confirm_on_call(coordinator, call_number: int, diy_code: int) -> None:
    async def refresh(request=DEFAULT_REFRESH_REQUEST) -> bool:
        if coordinator.refresh_state.await_count >= call_number:
            coordinator.diy_code = diy_code
        return True

    coordinator.refresh_state.side_effect = refresh


def _confirm_scene_code_on_call(coordinator, call_number: int, scene_code: int) -> None:
    async def refresh(request=DEFAULT_REFRESH_REQUEST) -> bool:
        if coordinator.refresh_state.await_count >= call_number:
            coordinator.scene_code = scene_code
        return True

    coordinator.refresh_state.side_effect = refresh


async def _repositories(hass: HomeAssistant):
    deployments = EffectDeploymentRepository(hass)
    cache = EffectDeviceCache(hass)
    await deployments.async_load()
    await cache.async_load()
    return deployments, cache


async def test_saved_effect_uploads_activates_then_confirms_selector(
    hass: HomeAssistant,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _coordinator()
    coordinator.data = {}
    coordinator.async_set_updated_data = MagicMock()
    _confirm_on_call(coordinator, 2, 800)
    item = _item()
    compiled = compile_generic_diy(item, 800)

    result = await EffectDeploymentEngine(repository, cache).async_apply_saved(
        coordinator,
        item,
        config_entry_id="entry-a",
        updated_at="2026-08-11T00:00:00Z",
    )

    assert result.phase is DeploymentPhase.CONFIRMED
    assert result.verification_confidence is ObservationConfidence.ACTIVATION_MATCH
    assert result.prior_state is not None
    assert result.prior_state.rgb_color == (1, 2, 3)
    assert coordinator.send_command.await_args_list == [call(packet) for packet in compiled.packets]
    assert repository.get(result.operation_id) == result
    assert cache.get("entry-a") is not None
    assert cache.get("entry-a").confidence is ObservationConfidence.ACTIVATION_MATCH
    assert cache.get("entry-a").matched_operation_id == result.operation_id
    assert cache.get("entry-a").active_effect is not None
    assert cache.get("entry-a").active_effect.item_id == item.id
    assert cache.get("entry-a").active_effect.item_version == item.version
    assert cache.get("entry-a").active_effect.content_hash == item.content_hash
    assert cache.get("entry-a").active_effect.observable_signature == "custom:800"
    coordinator.async_set_updated_data.assert_called_once_with({})


async def test_saved_effect_powers_on_before_committed_upload(
    hass: HomeAssistant,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _coordinator()
    coordinator.is_on = False
    coordinator.data = {}
    coordinator.async_set_updated_data = MagicMock()
    _confirm_on_call(coordinator, 2, 800)
    item = _item()
    compiled = compile_generic_diy(item, 800)

    result = await EffectDeploymentEngine(repository, cache).async_apply_saved(
        coordinator,
        item,
        config_entry_id="entry-a",
        updated_at="2026-08-11T00:00:00Z",
    )

    assert result.phase is DeploymentPhase.CONFIRMED
    assert coordinator.is_on is True
    assert coordinator.send_command.await_args_list == [
        call(build_power(True, coordinator.model), write_guard=ANY),
        *(call(packet) for packet in compiled.packets),
    ]


@pytest.mark.parametrize("advanced", [False, True])
@pytest.mark.parametrize("source", ["saved", "snapshot"])
async def test_layered_scene_uses_shared_transaction_and_identity_verification(
    hass: HomeAssistant,
    advanced,
    source,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _coordinator()
    entry = next(scene for scene in SCENE_ENTRIES["H617A"] if scene.scene_type == 2 and scene.param)
    content = decode_catalogue_layered_scene("H617A", entry)
    assert content is not None
    item = LibraryItem.new("Layered scene", content.effect if advanced else content)
    compiled = compile_effect(item, "H617A")

    async def refresh(request=DEFAULT_REFRESH_REQUEST) -> bool:
        if coordinator.refresh_state.await_count >= 2:
            coordinator.effect = compiled.expected_effect
            coordinator.scene_code = compiled.diy_code
        return True

    coordinator.refresh_state.side_effect = refresh

    workspaces = ActiveEffectWorkspaceRepository(InMemoryVersionedDocumentStore())
    await workspaces.async_load()
    engine = EffectDeploymentEngine(repository, cache, workspaces)
    apply = engine.async_apply_saved if source == "saved" else engine.async_apply_snapshot
    result = await apply(
        coordinator,
        item,
        config_entry_id="entry-a",
        updated_at="2026-08-11T00:00:00Z",
    )

    assert result.phase is DeploymentPhase.CONFIRMED
    assert result.target_mode == "scene"
    assert result.target_effect == compiled.expected_effect
    assert result.verification_confidence is ObservationConfidence.ACTIVATION_MATCH
    assert result.evidence_codes == compiled.evidence_codes
    assert coordinator.send_command.await_args_list == [call(packet) for packet in compiled.packets]
    assert cache.get("entry-a").effect == compiled.expected_effect
    assert cache.get("entry-a").matched_operation_id == result.operation_id
    observed = engine.reconcile_current(
        coordinator, config_entry_id="entry-a", observed_at="2026-08-11T00:01:00Z", refreshed=True
    )
    assert observed.mode == "scene"
    assert observed.diy_code is None
    assert observed.effect == compiled.expected_effect
    assert (workspaces.get("entry-a") is not None) is (source == "snapshot")


async def test_h6199_layered_scene_uses_model_framing_and_identity_verification(
    hass: HomeAssistant,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _coordinator(model="H6199")
    entry = next(scene for scene in SCENE_ENTRIES["H6199"] if scene.scene_type == 2 and scene.param)
    content = decode_catalogue_layered_scene("H6199", entry)
    assert content is not None
    item = LibraryItem.new("Layered scene", content)
    compiled = compile_effect(item, "H6199")

    async def refresh(request=DEFAULT_REFRESH_REQUEST) -> bool:
        if coordinator.refresh_state.await_count >= 2:
            coordinator.effect = compiled.expected_effect
            coordinator.scene_code = compiled.diy_code
        return True

    coordinator.refresh_state.side_effect = refresh

    result = await EffectDeploymentEngine(repository, cache).async_apply_saved(
        coordinator,
        item,
        config_entry_id="entry-a",
        updated_at="2026-08-11T00:00:00Z",
    )

    assert result.phase is DeploymentPhase.CONFIRMED
    assert result.target_mode == "scene"
    assert coordinator.send_command.await_args_list == [call(packet) for packet in compiled.packets]
    assert cache.get("entry-a").effect == compiled.expected_effect


async def test_failed_layered_scene_recovers_prior_state(
    hass: HomeAssistant,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _coordinator()
    coordinator.effect = "sunrise"
    coordinator.async_restore_effect_control_state = AsyncMock(return_value=True)
    entry = next(scene for scene in SCENE_ENTRIES["H617A"] if scene.scene_type == 2 and scene.param)
    content = decode_catalogue_layered_scene("H617A", entry)
    assert content is not None
    item = LibraryItem.new("Layered scene", content)
    active_workspaces = ActiveEffectWorkspaceRepository(InMemoryVersionedDocumentStore())
    await active_workspaces.async_load()
    prior_workspace = ActiveEffectWorkspace(
        config_entry_id="entry-a",
        model="H617A",
        selector_label="Flow",
        content=SingleEffect(9, 9, 50, ((255, 0, 0),)),
        origin=item.origin,
        observable_signature="scene:sunrise",
        updated_at="2026-08-10T00:00:00Z",
        generation=1,
    )
    active_workspaces.set(prior_workspace)

    result = await EffectDeploymentEngine(
        repository,
        cache,
        active_workspaces,
    ).async_apply_saved(
        coordinator,
        item,
        config_entry_id="entry-a",
        updated_at="2026-08-11T00:00:00Z",
    )

    assert result.phase is DeploymentPhase.FAILED
    coordinator.async_restore_effect_control_state.assert_awaited_once_with(
        result.prior_state,
        overwritten_diy_code=entry.code,
    )
    assert active_workspaces.get("entry-a") == prior_workspace


async def test_failed_snapshot_does_not_publish_the_rolled_back_state(
    hass: HomeAssistant,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _coordinator()
    coordinator.effect = "sunrise"
    coordinator.async_restore_effect_control_state = AsyncMock(return_value=True)
    entry = next(scene for scene in SCENE_ENTRIES["H617A"] if scene.scene_type == 2 and scene.param)
    content = decode_catalogue_layered_scene("H617A", entry)
    assert content is not None
    active_workspaces = ActiveEffectWorkspaceRepository(InMemoryVersionedDocumentStore())
    await active_workspaces.async_load()

    result = await EffectDeploymentEngine(
        repository,
        cache,
        active_workspaces,
    ).async_apply_snapshot(
        coordinator,
        LibraryItem.new("Layered scene", content),
        config_entry_id="entry-a",
        updated_at="2026-08-11T00:00:00Z",
    )

    assert result.phase is DeploymentPhase.FAILED
    assert active_workspaces.get("entry-a") is None


async def test_verification_retry_only_repeats_safe_activation(
    hass: HomeAssistant,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _coordinator()
    item = _item()
    compiled = compile_generic_diy(item, 800)

    async def refresh(request=DEFAULT_REFRESH_REQUEST) -> bool:
        if coordinator.refresh_state.await_count == 2:
            coordinator.diy_code = 999
        elif coordinator.refresh_state.await_count >= 3:
            coordinator.diy_code = 800
        return True

    coordinator.refresh_state.side_effect = refresh

    result = await EffectDeploymentEngine(repository, cache).async_apply_saved(
        coordinator,
        item,
        config_entry_id="entry-a",
        updated_at="2026-08-11T00:00:00Z",
    )

    assert result.phase is DeploymentPhase.CONFIRMED
    assert coordinator.send_command.await_args_list == [
        *[call(packet) for packet in compiled.upload_packets],
        call(compiled.activation_packet),
        call(compiled.activation_packet, write_guard=ANY),
    ]
    assert coordinator.refresh_state.await_count == 3


async def test_h6053_builtin_scene_verification_replays_full_upload_once(hass: HomeAssistant) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _coordinator(model="H6053")
    coordinator._field_revisions = {}
    coordinator._notification_token = object()
    coordinator._retained_scene_body = None
    coordinator.color_mode = ParsedMode.COLOUR
    coordinator._scene_code = None
    entry = next(scene for scene in SCENE_ENTRIES["H6053"] if scene.name == "Deep sea")
    item = LibraryItem.new(
        "Deep sea",
        BuiltinScene(CatalogueRef("H6053", entry.scene_id, entry.effect_id)),
    )
    compiled = compile_application(item, "H6053", profile=coordinator.profile)
    assert isinstance(compiled, CompiledEffect)
    engine = EffectDeploymentEngine(repository, cache)
    record = engine._new_record(
        compiled,
        config_entry_id="entry-a",
        updated_at="2026-12-02T00:00:00Z",
        operation_id=uuid4(),
        source_item=item,
        source_kind="saved_effect",
    )
    transaction = _DeploymentTransaction(repository, record, len(compiled.upload_packets))
    observations = 0

    async def observe(_expectations, *, timeout=4.0):
        nonlocal observations
        observations += 1
        coordinator.color_mode = ParsedMode.SCENE
        coordinator._scene_code = compiled.diy_code if observations > 1 else 123
        coordinator.is_on = True
        coordinator._field_revisions["color_mode"] = coordinator._field_revisions.get("color_mode", 0) + 1
        coordinator._field_revisions["scene_code"] = coordinator._field_revisions.get("scene_code", 0) + 1
        return observations > 1

    coordinator.async_observe_effect = AsyncMock(side_effect=observe)

    assert await engine._async_verify(
        coordinator,
        compiled,
        transaction,
        lambda: True,
    ) == (True, ObservationConfidence.ACTIVATION_MATCH)
    assert coordinator.async_write_effect_sequence.await_count == 1
    assert coordinator.async_write_effect_sequence.await_args.args[0] == compiled.packets
    assert coordinator.async_write_effect_sequence.await_args.kwargs["retry_allowed"]() is False


async def test_non_transport_sequence_failure_is_not_retried(
    hass: HomeAssistant,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _coordinator()
    item = _item()
    compiled = compile_generic_diy(item, 800)
    coordinator.send_command.side_effect = [
        *([None] * len(compiled.upload_packets)),
        RuntimeError("ambiguous activation write"),
    ]

    with pytest.raises(RuntimeError, match="ambiguous activation write"):
        await EffectDeploymentEngine(repository, cache).async_apply_saved(
            coordinator,
            item,
            config_entry_id="entry-a",
            updated_at="2026-08-11T00:00:00Z",
        )

    assert coordinator.send_command.await_args_list == [
        *[call(packet) for packet in compiled.upload_packets],
        call(compiled.activation_packet),
    ]


async def test_upload_does_not_start_if_uploading_phase_cannot_be_persisted(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _coordinator()
    operation_id = uuid4()
    original_put = repository.async_put

    async def fail_uploading(record, *, expected_version, durable=True, expected_record=None):
        if record.phase is DeploymentPhase.UPLOADING:
            raise OSError("storage unavailable")
        return await original_put(
            record, expected_version=expected_version, durable=durable, expected_record=expected_record
        )

    monkeypatch.setattr(repository, "async_put", fail_uploading)

    with pytest.raises(OSError, match="storage unavailable"):
        await EffectDeploymentEngine(repository, cache).async_apply_saved(
            coordinator,
            _item(),
            config_entry_id="entry-a",
            updated_at="2026-08-11T00:00:00Z",
            operation_id=operation_id,
        )

    failed = repository.get(operation_id)
    assert failed.phase is DeploymentPhase.FAILED
    assert failed.error_code == "deployment_failed"
    coordinator.send_command.assert_not_awaited()


async def test_mid_upload_failure_is_uncertain_without_supported_recovery(
    hass: HomeAssistant,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _coordinator()
    item = _item()
    compiled = compile_generic_diy(item, 800)
    coordinator.send_command.side_effect = [None, RuntimeError("write failed")]
    operation_id = uuid4()

    with pytest.raises(RuntimeError, match="write failed"):
        await EffectDeploymentEngine(repository, cache).async_apply_saved(
            coordinator,
            item,
            config_entry_id="entry-a",
            updated_at="2026-08-11T00:00:00Z",
            operation_id=operation_id,
        )

    failed = repository.get(operation_id)
    assert failed.phase is DeploymentPhase.UNCERTAIN
    assert failed.error_code == "deployment_failed"
    assert failed.progress_current == 1
    assert failed.progress_total == len(compiled.packets)
    assert coordinator.send_command.await_args_list == [
        call(compiled.upload_packets[0]),
        call(compiled.upload_packets[1]),
    ]


async def test_mid_upload_failure_recovers_prior_state_and_fails_cleanly(
    hass: HomeAssistant,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _coordinator()
    coordinator.async_restore_effect_control_state = AsyncMock(return_value=True)
    coordinator.send_command.side_effect = [None, RuntimeError("write failed")]
    operation_id = uuid4()

    with pytest.raises(RuntimeError, match="write failed"):
        await EffectDeploymentEngine(repository, cache).async_apply_saved(
            coordinator,
            _item(),
            config_entry_id="entry-a",
            updated_at="2026-08-11T00:00:00Z",
            operation_id=operation_id,
        )

    failed = repository.get(operation_id)
    assert failed.phase is DeploymentPhase.FAILED
    coordinator.async_restore_effect_control_state.assert_awaited_once()
    assert coordinator.async_restore_effect_control_state.await_args.kwargs == {"overwritten_diy_code": 800}


@pytest.mark.parametrize(("content_kind", "overwritten_diy_code"), [("h617a_single", 800), ("unknown", -1)])
async def test_legacy_record_signature_controls_failure_recovery(
    hass: HomeAssistant,
    content_kind: str,
    overwritten_diy_code: int,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _coordinator()
    coordinator.async_restore_effect_control_state = AsyncMock(return_value=True)
    record = replace(
        _confirmed_saved_record(_type04_item(), diy_code=800),
        content_kind=content_kind,
        target_model=None,
        observable_signature=None,
        phase=DeploymentPhase.UPLOADING,
        progress_current=1,
        progress_total=3,
        prior_state=PriorControlState("custom", True, 50, (0, 0, 0)),
    )
    await repository.async_put(record, expected_version=None)

    failed = await EffectDeploymentEngine(repository, cache)._async_finish_failure(
        coordinator,
        record,
        error_code="write_failed",
    )

    assert failed.phase is DeploymentPhase.FAILED
    coordinator.async_restore_effect_control_state.assert_awaited_once_with(
        record.prior_state,
        overwritten_diy_code=overwritten_diy_code,
    )


@pytest.mark.parametrize("live", [False, True])
@pytest.mark.parametrize("interrupt_after", [1, 2])
async def test_queued_user_does_not_interrupt_owned_native_profile_settings(h6199, monkeypatch, live, interrupt_after):
    coordinator = h6199
    coordinator.fw_version, coordinator.hw_version = "1.10.04", "3.02.01"
    coordinator.subordinate_20_version, coordinator.subordinate_21_version = "1.03.00", "1.00.33"
    coordinator.pact_type, coordinator.pact_code = 2, 1
    coordinator._confirmed_identity_fields.update(video_identity_fields(coordinator.profile))
    coordinator.is_on = True
    coordinator.color_mode = ParsedMode.COLOUR
    prior = PriorControlState("colour", True, 50, (10, 20, 30), static_rgb_known=True)
    monkeypatch.setattr(coordinator, "async_prepare_static_baseline", AsyncMock(return_value=prior))
    monkeypatch.setattr(coordinator, "_capture_static_state", lambda: prior)
    monkeypatch.setattr(coordinator, "refresh_state", AsyncMock(return_value=True))
    monkeypatch.setattr(coordinator, "async_observe_effect", AsyncMock(return_value=True))
    monkeypatch.setattr(coordinator, "_renew_foreground_lease", lambda: None)
    entered, release, queued = asyncio.Event(), asyncio.Event(), asyncio.Event()
    writes = []

    async def transmit(_uuid, packet, **_kwargs):
        writes.append(packet)
        if len(writes) == interrupt_after:
            entered.set()
            await release.wait()

    client = MagicMock(is_connected=True, write_gatt_char=AsyncMock(side_effect=transmit))
    coordinator._client = client
    qualify_coordinator_identity(coordinator)
    monkeypatch.setattr(coordinator, "_ensure_connected", AsyncMock(return_value=client))
    repository = EffectDeploymentRepository(InMemoryVersionedDocumentStore())
    await repository.async_load()
    engine = EffectDeploymentEngine(repository)
    monkeypatch.setattr(engine, "_async_prepare_prior_state", AsyncMock(return_value=(True, None)))
    item = LibraryItem.new(
        "Video", VideoProfile("H6199", "movie", True, 50, False, 50, 17, RelativeBrightness(10, 20, 30, 40), None)
    )
    deployment = asyncio.create_task(
        engine.async_apply_saved(
            coordinator, item, config_entry_id="entry-a", updated_at="2026-11-16T13:00:00Z", live=live
        )
    )
    await entered.wait()
    invalidate = coordinator._control_arbiter.invalidate_previews

    def invalidate_and_signal():
        invalidate()
        queued.set()

    monkeypatch.setattr(coordinator._control_arbiter, "invalidate_previews", invalidate_and_signal)
    user = asyncio.create_task(coordinator.send_command(build_power(False, "H6199")))
    await queued.wait()
    release.set()
    try:
        result = await deployment
    finally:
        await user
    assert result.phase is DeploymentPhase.CONFIRMED and result.item_id == item.id
    assert [packet[:2] for packet in writes] == [b"\x33\x05", b"\x33\xa9", b"\x33\xae", b"\x33\x01"]


async def test_queued_user_command_runs_after_recovery_under_original_lock(
    hass: HomeAssistant,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _coordinator()
    failed_write_started = asyncio.Event()
    release_failed_write = asyncio.Event()
    order: list[str] = []
    write_count = 0

    async def send_command(_packet: bytes) -> None:
        nonlocal write_count
        write_count += 1
        if write_count == 2:
            failed_write_started.set()
            await release_failed_write.wait()
            raise RuntimeError("write failed")

    async def restore_prior_state(*_args, **_kwargs) -> bool:
        order.append("recovery")
        coordinator.brightness_pct = 72
        return True

    coordinator.send_command.side_effect = send_command
    coordinator.async_restore_effect_control_state = AsyncMock(side_effect=restore_prior_state)
    deployment_task = asyncio.create_task(
        EffectDeploymentEngine(repository, cache).async_apply_saved(
            coordinator,
            _item(),
            config_entry_id="entry-a",
            updated_at="2026-08-11T00:00:00Z",
        )
    )
    await failed_write_started.wait()

    async def queued_user_command() -> None:
        async with coordinator._control_arbiter:
            order.append("user")
            coordinator.brightness_pct = 10

    user_task = asyncio.create_task(queued_user_command())
    await asyncio.sleep(0)
    release_failed_write.set()

    with pytest.raises(RuntimeError, match="write failed"):
        await deployment_task
    await user_task

    assert order == ["recovery", "user"]
    assert coordinator.brightness_pct == 10


async def test_verification_failure_retries_reads_then_recovers(
    hass: HomeAssistant,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _coordinator()
    coordinator.async_restore_effect_control_state = AsyncMock(return_value=True)

    async def refresh(request=DEFAULT_REFRESH_REQUEST) -> bool:
        if coordinator.refresh_state.await_count == 1:
            return True
        raise RuntimeError("read failed")

    coordinator.refresh_state.side_effect = refresh
    item = _item()
    compiled = compile_generic_diy(item, 800)
    operation_id = uuid4()

    with pytest.raises(RuntimeError, match="read failed"):
        await EffectDeploymentEngine(repository, cache).async_apply_saved(
            coordinator,
            item,
            config_entry_id="entry-a",
            updated_at="2026-08-11T00:00:00Z",
            operation_id=operation_id,
        )

    failed = repository.get(operation_id)
    assert failed.phase is DeploymentPhase.FAILED
    assert failed.progress_current == len(compiled.packets)
    assert coordinator.refresh_state.await_count == 3
    assert coordinator.send_command.await_args_list == [call(packet) for packet in compiled.packets]
    coordinator.async_restore_effect_control_state.assert_awaited_once()


async def test_cancelled_partial_upload_is_not_resumed(
    hass: HomeAssistant,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _coordinator()
    coordinator.async_restore_effect_control_state = AsyncMock(return_value=False)
    coordinator.send_command.side_effect = [None, asyncio.CancelledError()]
    operation_id = uuid4()

    with pytest.raises(asyncio.CancelledError):
        await EffectDeploymentEngine(repository, cache).async_apply_saved(
            coordinator,
            _item(),
            config_entry_id="entry-a",
            updated_at="2026-08-11T00:00:00Z",
            operation_id=operation_id,
        )

    interrupted = repository.get(operation_id)
    assert interrupted.phase is DeploymentPhase.UNCERTAIN
    assert interrupted.error_code == "operation_cancelled"
    assert interrupted.progress_current == 1
    assert coordinator.send_command.await_count == 2


@pytest.mark.parametrize("attempted", [False, True], ids=["before-first-control", "after-one-attempt"])
async def test_video_deployment_cancellation_recovers_only_after_physical_attempt(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
    attempted: bool,
) -> None:
    from custom_components.ha_govee_led_ble.generated_protocol_adapter import (
        build_relative_brightness,
        build_white_balance,
    )
    from custom_components.ha_govee_led_ble.transport import xor_checksum
    from tests.test_video_semantics import alternate, reply

    alternate(monkeypatch)
    coordinator = GoveeBLECoordinator(hass, "11:22:33:44:55:66", "H7000", configuration_url="test")
    repository = EffectDeploymentRepository(InMemoryVersionedDocumentStore())
    await repository.async_load()
    engine = EffectDeploymentEngine(repository)
    operation_id = uuid4()
    reached = asyncio.Event()
    controls: list[bytes] = []
    published: list[PriorControlState] = []
    unsubscribe = coordinator.async_add_listener(lambda: published.append(coordinator.capture_effect_control_state()))
    prior_brightness = (11, 22, 33, 44, 55, 66)

    async def transmit(_uuid, packet, **kwargs):
        if packet[0] == 0x33:
            controls.append(packet)
            reached.set()
            await asyncio.Event().wait()
        elif packet[1] == 0xA9:
            coordinator._notify_callback(None, reply(build_white_balance(90, None, "H7000")))
        elif packet[1] == 0xAE:
            coordinator._notify_callback(None, reply(build_relative_brightness(11, 22, 33, 44, "H7000", 55, 66)))
        else:
            body = bytes.fromhex("aa0101" if packet[1] == 1 else "aa05000100640064")
            frame = bytearray(body + bytes(19 - len(body)))
            frame.append(xor_checksum(frame))
            coordinator._notify_callback(None, frame)

    client = MagicMock(is_connected=True, write_gatt_char=AsyncMock(side_effect=transmit))
    coordinator._client = client

    async def connect():
        record = repository.get_optional(operation_id)
        if record is not None and record.prior_state is not None:
            # Prior reads must finish before cancellation can exercise the control boundary.
            published.clear()
            if not attempted:
                reached.set()
                await asyncio.Event().wait()
        return client

    monkeypatch.setattr(coordinator, "_ensure_connected", connect)
    monkeypatch.setattr(
        coordinator,
        "async_prepare_static_baseline",
        AsyncMock(return_value=PriorControlState("colour", True, 50, (10, 20, 30), static_rgb_known=True)),
    )
    restore = AsyncMock(return_value=False)
    monkeypatch.setattr(coordinator, "async_restore_effect_control_state", restore)
    content = VideoProfile(
        "H7000",
        "movie",
        None,
        None,
        None,
        None,
        None,
        RelativeBrightness(10, 20, 30, 40, 50, 60),
        None,
        white_balance_value=2,
    )
    task = asyncio.create_task(
        engine.async_apply_snapshot(
            coordinator,
            LibraryItem.new("Cancelled video", content),
            config_entry_id="entry-a",
            updated_at="2026-09-14T00:00:00Z",
            operation_id=operation_id,
        )
    )
    try:
        await asyncio.wait_for(reached.wait(), timeout=5)
        record = repository.get(operation_id)
        assert record.phase is DeploymentPhase.UPLOADING
        assert record.prior_state is not None
        assert record.prior_state.white_balance_scalar == 90
        assert record.prior_state.relative_brightness_strip_right == 66
        assert coordinator._control_arbiter.locked() and coordinator._lock.locked()
        published.append(coordinator.capture_effect_control_state())
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, timeout=5)

        interrupted = repository.get(operation_id)
        assert interrupted.error_code == "operation_cancelled"
        assert interrupted.prior_state == record.prior_state
        assert coordinator.control_write_attempts == len(controls) == int(attempted)
        assert controls == ([build_video_mode("movie", True, 100, False, 100, "H6199")] if attempted else [])
        assert restore.await_count == int(attempted)
        if attempted:
            restore.assert_awaited_once_with(record.prior_state, overwritten_diy_code=None)
            assert interrupted.phase is DeploymentPhase.UNCERTAIN
        else:
            assert interrupted.phase is DeploymentPhase.FAILED
            before = replace(record.prior_state, video_restore_controls=None)
            assert coordinator.capture_effect_control_state() == before
            assert all(state == before for state in published)
            assert not coordinator._expected_state
        published.append(coordinator.capture_effect_control_state())
        assert all(state.white_balance_scalar == 90 for state in published)
        assert all(
            tuple(getattr(state, f"relative_brightness_{zone}") for zone in coordinator.profile.video_brightness_zones)
            == prior_brightness
            for state in published
        )
        assert not any(
            field.startswith(("white_balance", "relative_brightness")) for field in coordinator._expected_state
        )
        assert not coordinator._control_arbiter.locked()
        assert not coordinator._lock.locked()
        assert not engine._operation_locks and not engine._operation_lock_users
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        unsubscribe()


@pytest.mark.parametrize("source", ["saved", "snapshot"])
@pytest.mark.parametrize("cancelled", [False, True], ids=["connection-failure", "cancel-before-first-control"])
async def test_music_deployment_before_first_control_preserves_native_selection(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
    source: str,
    cancelled: bool,
) -> None:
    coordinator = GoveeBLECoordinator(hass, "11:22:33:44:55:66", "H6199", configuration_url="test")
    qualify_coordinator_identity(coordinator)
    coordinator._pre_mode_snapshot = PriorControlState(
        "colour",
        True,
        50,
        (10, 20, 30),
        static_rgb_known=True,
        segment_colors=((10, 20, 30),) * coordinator.profile.segment_count,
        segment_brightness=(100,) * coordinator.profile.segment_count,
        segment_kelvin=(0,) * coordinator.profile.segment_count,
    )
    for body in ("aa0101", "aa051303140000000000"):
        frame = bytearray(bytes.fromhex(body).ljust(19, b"\x00"))
        frame.append(xor_checksum(frame))
        coordinator._notify_callback(None, frame)
    before = coordinator.capture_effect_control_state()
    assert (before.mode, before.music_mode, before.music_sensitivity, before.music_calm, before.music_color) == (
        "music",
        "rhythm",
        20,
        False,
        None,
    )
    field_revisions = dict(coordinator._field_revisions)
    domain_revisions = dict(coordinator._domain_revisions)
    expected = dict(coordinator._expected_state)
    published: list[PriorControlState] = []
    unsubscribe = coordinator.async_add_listener(lambda: published.append(coordinator.capture_effect_control_state()))

    async def refresh(request=DEFAULT_REFRESH_REQUEST):
        for field in ("is_on", "brightness_pct", "color_mode"):
            coordinator._field_revisions[field] = coordinator._field_revisions.get(field, 0) + 1
        field_revisions.update(coordinator._field_revisions)
        return True

    monkeypatch.setattr(coordinator, "refresh_state", AsyncMock(side_effect=refresh))
    restore = AsyncMock(return_value=False)
    monkeypatch.setattr(coordinator, "async_restore_effect_control_state", restore)
    physical = AsyncMock()
    client = MagicMock(is_connected=True, write_gatt_char=physical)
    reached = asyncio.Event()
    release_user = asyncio.Event()

    async def connect():
        reached.set()
        if cancelled:
            await asyncio.Event().wait()
        raise RuntimeError("connection unavailable")

    monkeypatch.setattr(coordinator, "_ensure_connected", connect)
    repository = EffectDeploymentRepository(InMemoryVersionedDocumentStore())
    await repository.async_load()
    engine = EffectDeploymentEngine(repository)
    operation_id = uuid4()
    apply = engine.async_apply_saved if source == "saved" else engine.async_apply_snapshot
    task = asyncio.create_task(
        apply(
            coordinator,
            LibraryItem.new("Calm red", MusicProfile("H6199", "rhythm", 80, (255, 0, 0), True)),
            config_entry_id="entry-a",
            updated_at="2026-09-14T00:00:00Z",
            operation_id=operation_id,
        )
    )

    async def native_selection():
        async with async_control_intent(coordinator, ControlIntent.USER):
            await release_user.wait()
            await coordinator.async_select_music_slug("rhythm")

    user_task = None
    try:
        await asyncio.wait_for(reached.wait(), timeout=5)
        if cancelled:
            assert coordinator._control_arbiter.locked() and coordinator._lock.locked()
            user_task = asyncio.create_task(native_selection())
            await asyncio.sleep(0)
            assert not user_task.done()
            task.cancel()
        with pytest.raises(asyncio.CancelledError if cancelled else RuntimeError):
            await asyncio.wait_for(task, timeout=5)

        failed = repository.get(operation_id)
        assert failed.phase is DeploymentPhase.FAILED
        assert failed.verification_confidence is ObservationConfidence.UNKNOWN
        assert failed.error_code == ("operation_cancelled" if cancelled else "deployment_failed")
        assert failed.progress_current == 0
        assert failed.prior_state == replace(before, video_restore_controls=())
        assert coordinator.control_write_attempts == 0
        physical.assert_not_awaited()
        restore.assert_not_awaited()
        assert coordinator.capture_effect_control_state() == before
        assert coordinator._field_revisions == field_revisions
        assert coordinator._domain_revisions == domain_revisions
        assert coordinator._expected_state == expected
        assert published and all(state == before for state in published)
        assert not coordinator._lock.locked()
        assert not engine._operation_locks and not engine._operation_lock_users

        monkeypatch.setattr(coordinator, "_ensure_connected", AsyncMock(return_value=client))
        if user_task is None:
            user_task = asyncio.create_task(native_selection())
        release_user.set()
        await asyncio.wait_for(user_task, timeout=5)
        assert physical.await_args_list == [
            call(WRITE_UUID, build_power(True, "H6199"), response=False),
            call(WRITE_UUID, bytes.fromhex("3305130314000000000000000000000000000032"), response=False),
        ]
        assert coordinator.control_write_attempts == 2
        assert not coordinator._control_arbiter.locked()
        restore.assert_not_awaited()
    finally:
        tasks = [task] if user_task is None else [task, user_task]
        for pending in tasks:
            pending.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        unsubscribe()


@pytest.mark.parametrize("source", ["saved", "snapshot"])
@pytest.mark.parametrize("model", ["H617A", "H6199"])
async def test_preview_admitted_during_apply_persistence_writes_latest_intent(hass, monkeypatch, source, model):
    from custom_components.ha_govee_led_ble.effect_preview import PreviewPhase, PreviewWriteDisposition

    coordinator = GoveeBLECoordinator(hass, "11:22:33:44:55:66", model, configuration_url=None)
    if model == "H6199":
        qualify_coordinator_identity(coordinator)
    content = (
        MusicProfile(model, "rolling", 99, (0, 0, 0))
        if model == "H6199"
        else MusicProfile(model, "hopping", 99, parameters={"background": 0})
    )
    edited = (
        replace(content, colour=(1, 1, 1)) if model == "H6199" else replace(content, parameters={"background": 65793})
    )
    saved_item = LibraryItem.new("Saved black", content)
    preview_item = LibraryItem.new("Unsaved No colour", edited)
    store = InMemoryVersionedDocumentStore()
    repository = EffectDeploymentRepository(store)
    await repository.async_load()
    manager, cache = await _manager(hass, monkeypatch, coordinator)
    engine = EffectDeploymentEngine(repository, cache, manager._active_workspaces)
    owner = object()
    events = []
    session_id = _open(manager, owner, events)
    persisting = asyncio.Event()
    release_persistence = asyncio.Event()
    preflighting = asyncio.Event()
    release_preview = asyncio.Event()
    save = store.async_save
    preflight = coordinator.async_preview_preflight

    async def gated_save(data):
        if not persisting.is_set():
            persisting.set()
            await release_persistence.wait()
        await save(data)

    async def preview_preflight(**kwargs):
        preflighting.set()
        await release_preview.wait()
        await preflight(**kwargs)

    monkeypatch.setattr(store, "async_save", gated_save)
    monkeypatch.setattr(engine, "_async_prepare_prior_state", AsyncMock(return_value=(True, None)))
    monkeypatch.setattr(coordinator, "async_observe_effect", AsyncMock(return_value=True))
    monkeypatch.setattr(coordinator, "async_preview_preflight", preview_preflight)
    monkeypatch.setattr(coordinator, "_encryption", None)
    apply = engine.async_apply_saved if source == "saved" else engine.async_apply_snapshot
    with _music_transport(coordinator) as physical:
        older_preview = coordinator.admit_preview()
        task = asyncio.create_task(
            apply(coordinator, saved_item, config_entry_id="entry-a", updated_at="2026-09-17T00:00:00Z")
        )
        try:
            async with asyncio.timeout(5):
                await persisting.wait()
                accepted = await manager.async_queue_snapshot(
                    session_id=session_id,
                    owner=owner,
                    config_entry_id="entry-a",
                    sequence=1,
                    updated_at="2026-09-17T00:00:01Z",
                    item=preview_item,
                )
                await preflighting.wait()
                assert accepted.accepted and not task.done()
                physical.assert_not_awaited()
                release_persistence.set()
                assert (await task).phase is DeploymentPhase.CONFIRMED
                release_preview.set()
                await manager.async_wait_idle("entry-a")

            assert not older_preview.is_current
            assert events[-1].phase is PreviewPhase.CONFIRMED
            assert events[-1].write_disposition is PreviewWriteDisposition.COMPLETED
            assert [write.args[1] for write in physical.await_args_list] == [
                *compile_application(saved_item, model).packets,
                *compile_application(preview_item, model).packets,
            ]
            assert manager._active_workspaces.get("entry-a").content == edited
            assert not coordinator._control_arbiter.locked() and not coordinator._lock.locked()
            assert not engine._operation_locks and not engine._operation_lock_users
        finally:
            release_persistence.set()
            release_preview.set()
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            await manager.async_shutdown()


@pytest.mark.parametrize("source", ["saved", "snapshot"])
@pytest.mark.parametrize("model", ["H617A", "H6199"])
@pytest.mark.parametrize("storage_fails", [False, True])
async def test_cancelled_apply_waiter_preserves_newer_preview(hass, monkeypatch, caplog, source, model, storage_fails):
    from custom_components.ha_govee_led_ble.effect_preview import PreviewPhase, PreviewWriteDisposition

    coordinator = GoveeBLECoordinator(hass, "11:22:33:44:55:66", model, configuration_url=None)
    if model == "H6199":
        qualify_coordinator_identity(coordinator)
    store = InMemoryVersionedDocumentStore()
    repository = EffectDeploymentRepository(store)
    await repository.async_load()
    manager, cache = await _manager(hass, monkeypatch, coordinator)
    engine = EffectDeploymentEngine(repository, cache, manager._active_workspaces)
    restore = AsyncMock()
    monkeypatch.setattr(coordinator, "async_restore_effect_control_state", restore)
    monkeypatch.setattr(coordinator, "async_observe_effect", AsyncMock(return_value=True))
    if storage_fails:
        monkeypatch.setattr(store, "async_save", AsyncMock(side_effect=OSError("terminal storage unavailable")))
    admitted = asyncio.Event()
    invalidate = coordinator._control_arbiter.invalidate_previews

    def foreground_admitted():
        invalidate()
        admitted.set()

    owner = object()
    events = []
    session_id = _open(manager, owner, events)
    preview_item = _music_item(model)
    operation_id = uuid4()
    apply = engine.async_apply_saved if source == "saved" else engine.async_apply_snapshot
    task = None
    try:
        with _music_transport(coordinator) as physical:
            async with coordinator._control_arbiter.hold(ControlIntent.USER):
                monkeypatch.setattr(coordinator._control_arbiter, "invalidate_previews", foreground_admitted)
                task = asyncio.create_task(
                    apply(
                        coordinator,
                        preview_item,
                        config_entry_id="entry-a",
                        updated_at="2026-09-17T00:00:00Z",
                        operation_id=operation_id,
                    )
                )
                async with asyncio.timeout(2):
                    await admitted.wait()
                    assert not task.done()
                    accepted = await manager.async_queue_snapshot(
                        session_id=session_id,
                        owner=owner,
                        config_entry_id="entry-a",
                        sequence=1,
                        updated_at="2026-09-17T00:00:01Z",
                        item=preview_item,
                    )
                    assert accepted.accepted
                    generation = coordinator._control_arbiter.preview_generation
                    task.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await asyncio.shield(task)
                    assert task.done()
                assert coordinator._control_arbiter.preview_generation == generation
                assert coordinator._control_arbiter.current_task_intent is ControlIntent.USER
                assert coordinator.control_write_attempts == 0
                physical.assert_not_awaited()
                restore.assert_not_awaited()
                assert not engine._operation_locks and not engine._operation_lock_users
                assert all(waiter.task is not task for waiter in coordinator._control_arbiter._waiters)
                if storage_fails:
                    assert repository.get_optional(operation_id) is None
                    assert "Failed to persist the terminal state" in caplog.text
                else:
                    failed = repository.get(operation_id)
                    assert failed.phase is DeploymentPhase.FAILED
                    assert failed.error_code == "operation_cancelled"
                    assert failed.prior_state is None and failed.progress_current == 0

            async with asyncio.timeout(2):
                await manager.async_wait_idle("entry-a")
            assert events[-1].phase is PreviewPhase.CONFIRMED
            assert events[-1].write_disposition is PreviewWriteDisposition.COMPLETED
            assert [write.args[1] for write in physical.await_args_list] == list(
                compile_application(preview_item, model).packets
            )
            assert not coordinator._control_arbiter.locked() and not coordinator._lock.locked()
    finally:
        if task is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        await manager.async_shutdown()


async def test_same_operation_id_does_not_repeat_uncertain_upload(
    hass: HomeAssistant,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _coordinator()
    coordinator.send_command.side_effect = RuntimeError("write failed")
    operation_id = uuid4()
    engine = EffectDeploymentEngine(repository, cache)

    with pytest.raises(RuntimeError, match="write failed"):
        await engine.async_apply_saved(
            coordinator,
            _item(),
            config_entry_id="entry-a",
            updated_at="2026-08-11T00:00:00Z",
            operation_id=operation_id,
        )
    writes_after_failure = coordinator.send_command.await_count

    with pytest.raises(RuntimeError, match="already exists"):
        await engine.async_apply_saved(
            coordinator,
            _item(),
            config_entry_id="entry-a",
            updated_at="2026-08-11T00:00:00Z",
            operation_id=operation_id,
        )

    assert coordinator.send_command.await_count == writes_after_failure


async def test_simultaneous_same_operation_id_shares_one_device_transaction() -> None:
    deployment_store = YieldingVersionedDocumentStore()
    repository = EffectDeploymentRepository(deployment_store)
    await repository.async_load()
    coordinator = _coordinator()
    item = _item()
    compiled = compile_generic_diy(item, 800)
    _confirm_on_call(coordinator, 2, 800)
    operation_id = uuid4()
    engine = EffectDeploymentEngine(repository)

    first, second = await asyncio.gather(
        engine.async_apply_saved(
            coordinator,
            item,
            config_entry_id="entry-a",
            updated_at="2026-08-11T00:00:00Z",
            operation_id=operation_id,
        ),
        engine.async_apply_saved(
            coordinator,
            item,
            config_entry_id="entry-a",
            updated_at="2026-08-11T00:00:00Z",
            operation_id=operation_id,
        ),
    )

    assert first == second
    assert first.phase is DeploymentPhase.CONFIRMED
    assert coordinator.send_command.await_args_list == [call(packet) for packet in compiled.packets]
    assert repository.snapshot().records == (first,)
    assert engine._operation_locks == {}
    assert engine._operation_lock_users == {}


async def test_custom_writes_wait_for_coordinator_control_lock(
    hass: HomeAssistant,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _coordinator()
    _confirm_on_call(coordinator, 2, 800)
    engine = EffectDeploymentEngine(repository, cache)
    hold = coordinator._control_arbiter.hold(ControlIntent.USER)
    await hold.__aenter__()

    task = asyncio.create_task(
        engine.async_apply_saved(
            coordinator,
            _item(),
            config_entry_id="entry-a",
            updated_at="2026-08-11T00:00:00Z",
        )
    )
    await asyncio.sleep(0)
    coordinator.send_command.assert_not_awaited()

    await hold.__aexit__(None, None, None)
    result = await task

    assert result.phase is DeploymentPhase.CONFIRMED


async def test_passive_observations_keep_fresh_timestamps_without_rescheduling_storage():
    repository = EffectDeploymentRepository(InMemoryVersionedDocumentStore())
    store = InMemoryVersionedDocumentStore()
    cache = EffectDeviceCache(store)
    await repository.async_load()
    await cache.async_load()
    engine = EffectDeploymentEngine(repository, cache)
    coordinator = _coordinator()
    engine.reconcile_current(coordinator, config_entry_id="entry-a", observed_at="2026-08-11T00:00:00Z", refreshed=True)
    scheduled = store.delayed_data_func
    for second in range(1, 5):
        state = engine.reconcile_current(
            coordinator, config_entry_id="entry-a", observed_at=f"2026-08-11T00:00:0{second}Z", refreshed=True
        )
        assert cache.get("entry-a") == state
        assert store.delayed_data_func is scheduled
    await store.async_fire_delayed_save()
    assert store.data["devices"]["entry-a"]["observed_at"] == "2026-08-11T00:00:04Z"
    coordinator.diy_code = 24
    engine.reconcile_current(coordinator, config_entry_id="entry-a", observed_at="2026-08-11T00:00:05Z", refreshed=True)
    assert store.delayed_data_func is not None


async def test_reconciliation_matches_only_latest_confirmed_selector(
    hass: HomeAssistant,
) -> None:
    repository, cache = await _repositories(hass)
    confirmed_item = _item()
    confirmed = DeploymentRecord(
        operation_id=uuid4(),
        config_entry_id="entry-a",
        diy_code=800,
        phase=DeploymentPhase.CONFIRMED,
        content_kind="h617a_painted",
        compiler_version=1,
        artifact_sha256=sha256(b"confirmed").hexdigest(),
        updated_at="2026-08-11T00:00:00Z",
        source_kind="saved_effect",
        selector_label=confirmed_item.name,
        source_origin_kind=confirmed_item.origin.kind.value,
        source_content_hash=confirmed_item.content_hash,
        item_id=confirmed_item.id,
        item_version=confirmed_item.version,
        verification_confidence=ObservationConfidence.ACTIVATION_MATCH,
    )
    await repository.async_put(confirmed, expected_version=None)
    coordinator = _coordinator()
    coordinator.diy_code = 800

    matched = await EffectDeploymentEngine(repository, cache).async_reconcile(
        coordinator,
        config_entry_id="entry-a",
        observed_at="2026-08-11T00:01:00Z",
    )

    assert matched.confidence is ObservationConfidence.ACTIVATION_MATCH
    assert matched.matched_operation_id == confirmed.operation_id

    uncertain_item = _item()
    uncertain = DeploymentRecord(
        operation_id=uuid4(),
        config_entry_id="entry-a",
        diy_code=800,
        phase=DeploymentPhase.UNCERTAIN,
        content_kind="h617a_painted",
        compiler_version=1,
        artifact_sha256=sha256(b"uncertain").hexdigest(),
        updated_at="2026-08-11T00:02:00Z",
        source_kind="saved_effect",
        selector_label=uncertain_item.name,
        source_origin_kind=uncertain_item.origin.kind.value,
        source_content_hash=uncertain_item.content_hash,
        item_id=uncertain_item.id,
        item_version=uncertain_item.version,
    )
    await repository.async_put(uncertain, expected_version=None)

    unmatched = await EffectDeploymentEngine(repository, cache).async_reconcile(
        coordinator,
        config_entry_id="entry-a",
        observed_at="2026-08-11T00:03:00Z",
    )

    assert unmatched.confidence is ObservationConfidence.UNKNOWN
    assert unmatched.matched_operation_id is None
    assert unmatched.active_effect is not None
    assert unmatched.active_effect.item_id == confirmed_item.id
    assert unmatched.active_effect.confidence is ObservationConfidence.UNKNOWN

    coordinator.diy_code = 801
    changed = await EffectDeploymentEngine(repository, cache).async_reconcile(
        coordinator,
        config_entry_id="entry-a",
        observed_at="2026-08-11T00:04:00Z",
    )

    assert changed.active_effect is None


async def test_reconciliation_matches_scene_deployments_by_raw_selector_code(
    hass: HomeAssistant,
) -> None:
    repository, cache = await _repositories(hass)
    item = _item()
    official_codes = {scene.code for scene in SCENE_ENTRIES["H617E"]}
    legacy = next(scene for scene in SCENE_ENTRIES["H617A"] if scene.code not in official_codes)
    confirmed = replace(
        _confirmed_saved_record(item, diy_code=legacy.code),
        target_mode="scene",
        target_effect=legacy.name.casefold(),
    )
    await repository.async_put(confirmed, expected_version=None)
    active_workspaces = ActiveEffectWorkspaceRepository(InMemoryVersionedDocumentStore())
    await active_workspaces.async_load()
    active_workspaces.set(
        replace(
            _flow_workspace(),
            model="H617E",
            selector_label=item.name,
            content=BuiltinScene(CatalogueRef("H617A", legacy.scene_id, legacy.effect_id)),
            origin=item.origin,
            observable_signature=f"scene:{legacy.name.casefold()}",
        )
    )
    coordinator = _coordinator()
    coordinator.model = "H617E"
    coordinator.effect = None
    coordinator.scene_code = legacy.code

    observed = await EffectDeploymentEngine(repository, cache, active_workspaces).async_reconcile(
        coordinator,
        config_entry_id="entry-a",
        observed_at="2026-08-11T00:01:00Z",
    )

    assert observed.matched_operation_id == confirmed.operation_id
    assert observed.active_effect is not None
    assert observed.active_effect.item_id == item.id
    workspace = active_workspaces.get("entry-a")
    assert workspace is not None
    assert workspace.observable_signature == f"scene-code:{legacy.code}"


async def test_reconciliation_does_not_attribute_shared_authored_palette_selector(hass: HomeAssistant) -> None:
    repository, cache = await _repositories(hass)
    item = _item()
    previous = replace(
        _confirmed_saved_record(item, diy_code=198),
        target_mode="scene",
        target_effect=None,
        content_kind="scene_palette",
        target_model="H6159",
        observable_signature="scene-code:198",
    )
    await repository.async_put(previous, expected_version=None)
    coordinator = _coordinator()
    coordinator.model = "H6159"
    coordinator.profile = MODEL_PROFILES["H6159"]
    coordinator.scene_code = 198
    coordinator.effect = None

    observed = await EffectDeploymentEngine(repository, cache).async_reconcile(
        coordinator,
        config_entry_id="entry-a",
        observed_at="2026-08-11T00:01:00Z",
    )

    assert observed.matched_operation_id is None
    assert observed.active_effect is None


async def test_reconciliation_does_not_fall_back_to_scene_name_when_codes_differ(
    hass: HomeAssistant,
) -> None:
    repository, cache = await _repositories(hass)
    item = _item()
    legacy = next(scene for scene in SCENE_ENTRIES["H617A"] if scene.name == "Forest")
    exact = next(scene for scene in SCENE_ENTRIES["H617E"] if scene.name == "Forest")
    await repository.async_put(
        replace(
            _confirmed_saved_record(item, diy_code=legacy.code),
            target_mode="scene",
            target_effect="forest",
        ),
        expected_version=None,
    )
    coordinator = _coordinator()
    coordinator.model = "H617E"
    coordinator.effect = "forest"
    coordinator.scene_code = exact.code

    observed = await EffectDeploymentEngine(repository, cache).async_reconcile(
        coordinator,
        config_entry_id="entry-a",
        observed_at="2026-08-11T00:01:00Z",
    )

    assert observed.matched_operation_id is None
    assert observed.active_effect is None


async def test_prior_state_uses_the_confirmed_scene_identity_for_ambiguous_codes(
    hass: HomeAssistant,
) -> None:
    repository, cache = await _repositories(hass)
    item = _item()
    legacy = next(scene for scene in SCENE_ENTRIES["H617A"] if scene.name == "Aurora")
    confirmed = replace(
        _confirmed_saved_record(item, diy_code=legacy.code),
        target_mode="scene",
        target_effect="aurora",
    )
    await repository.async_put(confirmed, expected_version=None)
    cache.set(
        ObservedDeviceState(
            config_entry_id="entry-a",
            mode="scene",
            observed_at="2026-08-11T00:01:00Z",
            matched_operation_id=confirmed.operation_id,
        )
    )
    coordinator = _coordinator()
    coordinator.capture_effect_control_state = lambda: PriorControlState(
        mode="scene",
        is_on=True,
        brightness_pct=72,
        rgb_color=(1, 2, 3),
        effect="racing game-a",
        scene_code=legacy.code,
    )

    captured = EffectDeploymentEngine(repository, cache)._capture_prior_state(
        coordinator,
        config_entry_id="entry-a",
    )

    assert captured.effect == "aurora"


async def test_matching_flow_workspace_suppresses_saved_sena_selector_history(
    hass: HomeAssistant,
) -> None:
    repository, cache = await _repositories(hass)
    sena = _sena_item()
    await repository.async_put(_confirmed_saved_record(sena), expected_version=None)
    active_workspaces = ActiveEffectWorkspaceRepository(InMemoryVersionedDocumentStore())
    await active_workspaces.async_load()
    workspace = _flow_workspace(confidence=ObservationConfidence.ACTIVATION_MATCH)
    active_workspaces.set(workspace)
    coordinator = _coordinator()
    coordinator.diy_code = 24

    observed = EffectDeploymentEngine(repository, cache, active_workspaces).reconcile_current(
        coordinator,
        config_entry_id="entry-a",
        observed_at="2026-08-26T00:02:00Z",
        refreshed=True,
    )

    assert observed.mode == "custom"
    assert observed.diy_code == 24
    assert observed.confidence is workspace.confidence
    assert observed.matched_operation_id is None
    assert observed.active_effect is None
    assert cache.get("entry-a") == observed
    assert active_workspaces.get("entry-a") == workspace


async def test_matching_flow_workspace_replaces_persisted_sena_hint_after_restart() -> None:
    deployment_store = InMemoryVersionedDocumentStore()
    cache_store = InMemoryVersionedDocumentStore()
    workspace_store = InMemoryVersionedDocumentStore()
    repository = EffectDeploymentRepository(deployment_store)
    cache = EffectDeviceCache(cache_store)
    active_workspaces = ActiveEffectWorkspaceRepository(workspace_store)
    await repository.async_load()
    await cache.async_load()
    await active_workspaces.async_load()
    sena = _sena_item()
    await repository.async_put(_confirmed_saved_record(sena), expected_version=None)
    coordinator = _coordinator()
    coordinator.diy_code = 24
    stale = EffectDeploymentEngine(repository, cache).reconcile_current(
        coordinator,
        config_entry_id="entry-a",
        observed_at="2026-08-26T00:00:30Z",
        refreshed=True,
    )
    assert stale.active_effect is not None
    assert stale.active_effect.item_id == sena.id
    await cache.async_flush()
    active_workspaces.set(_flow_workspace())
    await active_workspaces.async_flush()

    restored_repository = EffectDeploymentRepository(deployment_store)
    restored_cache = EffectDeviceCache(cache_store)
    restored_workspaces = ActiveEffectWorkspaceRepository(workspace_store)
    await restored_repository.async_load()
    restored_states = await restored_cache.async_load()
    await restored_workspaces.async_load()
    assert restored_states[0].active_effect is not None
    observed = EffectDeploymentEngine(
        restored_repository,
        restored_cache,
        restored_workspaces,
    ).reconcile_current(
        coordinator,
        config_entry_id="entry-a",
        observed_at="2026-08-26T00:02:00Z",
        refreshed=True,
    )

    assert observed.active_effect is None
    assert observed.matched_operation_id is None
    await restored_cache.async_flush()
    reloaded_cache = EffectDeviceCache(cache_store)
    assert (await reloaded_cache.async_load())[0].active_effect is None


async def test_confirmed_saved_sena_reapply_clears_matching_flow_workspace(
    hass: HomeAssistant,
) -> None:
    repository, cache = await _repositories(hass)
    active_workspaces = ActiveEffectWorkspaceRepository(InMemoryVersionedDocumentStore())
    await active_workspaces.async_load()
    active_workspaces.set(_flow_workspace())
    coordinator = _coordinator()
    published_workspaces = []
    coordinator.async_set_updated_data = MagicMock(
        side_effect=lambda _data: published_workspaces.append(active_workspaces.get("entry-a"))
    )
    coordinator.diy_code = 24
    _confirm_on_call(coordinator, 2, 24)
    sena = _sena_item()

    result = await EffectDeploymentEngine(
        repository,
        cache,
        active_workspaces,
    ).async_apply_saved(
        coordinator,
        sena,
        config_entry_id="entry-a",
        updated_at="2026-08-26T00:03:00Z",
        diy_code=24,
    )

    observed = cache.get("entry-a")
    assert result.phase is DeploymentPhase.CONFIRMED
    assert active_workspaces.get("entry-a") is None
    assert observed is not None
    assert observed.active_effect is not None
    assert observed.active_effect.item_id == sena.id
    assert observed.active_effect.item_version == sena.version
    assert observed.active_effect.content_hash == sena.content_hash
    assert len(published_workspaces) == 1
    assert published_workspaces[-1] is None


async def test_workspace_signature_mismatch_suspends_without_clearing() -> None:
    repository = EffectDeploymentRepository(InMemoryVersionedDocumentStore())
    cache = EffectDeviceCache(InMemoryVersionedDocumentStore())
    active_workspaces = ActiveEffectWorkspaceRepository(InMemoryVersionedDocumentStore())
    await repository.async_load()
    await cache.async_load()
    await active_workspaces.async_load()
    workspace = _flow_workspace()
    active_workspaces.set(workspace)
    coordinator = _coordinator()
    coordinator.diy_code = 25

    observed = EffectDeploymentEngine(repository, cache, active_workspaces).reconcile_current(
        coordinator,
        config_entry_id="entry-a",
        observed_at="2026-08-26T00:04:00Z",
        refreshed=True,
    )

    assert observed.diy_code == 25
    assert observed.active_effect is None
    assert active_workspaces.get("entry-a") == workspace


@pytest.mark.parametrize(
    ("mode_attribute", "native_mode"),
    [
        ("effect", "candlelight"),
        ("music_mode", "separation"),
        ("video_mode", "movie"),
    ],
)
async def test_reconciliation_preserves_native_mode_with_unknown_confidence(
    hass: HomeAssistant,
    mode_attribute: str,
    native_mode: str,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _coordinator()
    setattr(coordinator, mode_attribute, native_mode)

    observed = await EffectDeploymentEngine(repository, cache).async_reconcile(
        coordinator,
        config_entry_id="entry-a",
        observed_at="2026-08-11T00:00:00Z",
    )

    assert observed.native_mode == native_mode
    assert observed.confidence is ObservationConfidence.UNKNOWN

    coordinator.refresh_state.return_value = False
    stale = await EffectDeploymentEngine(repository, cache).async_reconcile(
        coordinator,
        config_entry_id="entry-a",
        observed_at="2026-08-11T00:01:00Z",
    )

    assert stale.native_mode == native_mode
    assert stale.confidence is ObservationConfidence.UNKNOWN


@pytest.mark.parametrize("readable_power", [False, True])
async def test_unobservable_effect_is_applied_without_rollback(
    hass: HomeAssistant,
    readable_power: bool,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _coordinator(readable=False)
    if readable_power:
        coordinator.profile = replace(
            get_profile("H617A"),
            read_domains=frozenset({ReadDomain.POWER}),
            setup_required_read_domains=frozenset({ReadDomain.POWER}),
        )
    coordinator.async_restore_effect_control_state = AsyncMock(return_value=True)

    result = await EffectDeploymentEngine(repository, cache).async_apply_saved(
        coordinator,
        _item(),
        config_entry_id="entry-a",
        updated_at="2026-08-11T00:00:00Z",
    )

    assert result.phase is DeploymentPhase.APPLIED
    assert result.error_code is None
    assert result.verification_confidence is ObservationConfidence.WRITE_COMPLETED
    if readable_power:
        coordinator.refresh_state.assert_awaited_once()
    else:
        coordinator.refresh_state.assert_not_awaited()
    coordinator.async_restore_effect_control_state.assert_not_awaited()


@pytest.mark.parametrize("source", ["saved", "snapshot"])
@pytest.mark.parametrize("mode", ["dynamic", "bloom"])
async def test_h6181_music_is_applied_without_claiming_unavailable_selector_verification(
    hass, monkeypatch, source, mode
):
    from custom_components.ha_govee_led_ble.coordinator_status import decode_status_frame

    repository, cache = await _repositories(hass)
    coordinator = GoveeBLECoordinator(hass, "11:22:33:44:55:66", "H6181", configuration_url=None)
    coordinator.profile = replace(
        device_profile("H6181", 10, 2, firmware="2.04.00", hardware="2.01.01"),
        profile_identity_fields=frozenset(),
    )
    qualify_coordinator_identity(coordinator, pact=(10, 2), firmware="2.04.00", hardware="2.01.01")
    coordinator.async_observe_effect = AsyncMock(return_value=False)
    coordinator.async_restore_effect_control_state = AsyncMock(return_value=True)
    workspaces = ActiveEffectWorkspaceRepository(InMemoryVersionedDocumentStore())
    await workspaces.async_load()
    engine = EffectDeploymentEngine(repository, cache, workspaces)
    monkeypatch.setattr(engine, "_async_prepare_prior_state", AsyncMock(return_value=(True, None)))
    item = LibraryItem.new("Music", MusicProfile("H6181", mode, 73))
    apply = engine.async_apply_saved if source == "saved" else engine.async_apply_snapshot
    with _music_transport(coordinator) as physical:
        result = await apply(coordinator, item, config_entry_id="entry-a", updated_at="2026-11-10T00:00:00Z")
        assert result.phase is DeploymentPhase.APPLIED
        assert result.error_code is None and result.verification_confidence is ObservationConfidence.WRITE_COMPLETED
        assert cache.get("entry-a").confidence is ObservationConfidence.WRITE_COMPLETED
        if source == "snapshot":
            assert workspaces.get("entry-a").confidence is ObservationConfidence.WRITE_COMPLETED
        assert physical.await_count == len(compile_application(item, "H6181", profile=coordinator.profile).packets)
        coordinator.async_observe_effect.assert_not_awaited()
        coordinator.async_restore_effect_control_state.assert_not_awaited()
        retained = coordinator._music_body, coordinator._music_palette
        raw = bytes.fromhex("aa051300320101ff0000").ljust(19, b"\0")
        decoded = decode_status_frame(raw + bytes([xor_checksum(raw)]), "H6181", profile=coordinator.profile)
        assert decoded is not None
        observed = coordinator._apply_color_mode_payload(
            parse_color_mode(decoded.generated, coordinator.model, profile=coordinator.profile)
        )
        assert coordinator.music_mode == mode and "music_mode" not in observed
        assert (coordinator._music_body, coordinator._music_palette) == retained
        reconciled = engine.reconcile_current(
            coordinator, config_entry_id="entry-a", observed_at="2026-11-10T00:00:01Z", refreshed=True
        )
        assert reconciled.confidence in {ObservationConfidence.UNKNOWN, ObservationConfidence.WRITE_COMPLETED}
        coordinator._clear_client_state(coordinator._client)
        assert coordinator.music_mode == "off" and coordinator._music_body is None


async def test_readable_h601c_deployment_installs_optimistic_state_without_rollback_writes(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository, cache = await _repositories(hass)
    active_workspaces = ActiveEffectWorkspaceRepository(InMemoryVersionedDocumentStore())
    await active_workspaces.async_load()
    active_workspaces.set(replace(_flow_workspace(), model="H601C"))
    coordinator = GoveeBLECoordinator(hass, "11:22:33:44:55:66", "H601C", configuration_url=None)
    coordinator.is_on = True
    client = MagicMock(is_connected=True, write_gatt_char=AsyncMock())
    coordinator._client = client
    coordinator._notification_token = object()
    coordinator._notify_started_monotonic = 0
    monkeypatch.setattr(coordinator, "_ensure_connected", AsyncMock(return_value=client))
    monkeypatch.setattr(coordinator, "_renew_foreground_lease", lambda: None)
    mode = bytes.fromhex("0d0a141e000000000000")

    async def respond(_uuid, packet, **_kwargs):
        nonlocal mode
        if packet[:3] == b"\x33\x05\x0d":
            mode = packet[2:11]
        elif packet[:3] in {b"\x33\x05\x04", b"\x33\x05\x0a"}:
            mode = packet[2:5]
        replies = {
            0x01: "aa0101",
            0x04: "aa0432",
        }
        if packet[:1] == b"\xaa" and (reply := replies.get(packet[1])) is not None:
            coordinator._notify_callback(None, bytearray(frame(reply)))
        elif packet[:2] == b"\xaa\x05":
            coordinator._notify_callback(None, bytearray(frame("aa05" + mode.hex())))
        elif packet[:2] == b"\xa3\xff":
            coordinator._notify_callback(None, bytearray(frame("a30400")))

    client.write_gatt_char.side_effect = respond
    await coordinator.send_command(build_power(True, coordinator.model))
    await coordinator.send_command(build_brightness(50, coordinator.model))
    await coordinator.send_command(build_color_rgb(10, 20, 30, coordinator.model))
    coordinator._notify_callback(None, bytearray(frame("aa0101")))
    coordinator._notify_callback(None, bytearray(frame("aa0432")))
    coordinator._notify_callback(None, bytearray(frame("aa050d0a141e000000000000")))
    client.write_gatt_char.reset_mock()
    item = _type04_item()
    compiled = compile_generic_diy(item, 24, model="H601C")
    engine = EffectDeploymentEngine(repository, cache, active_workspaces)

    result = await engine.async_apply_saved(
        coordinator,
        item,
        config_entry_id="entry-a",
        updated_at="2026-08-11T00:00:00Z",
    )

    assert result.phase is DeploymentPhase.CONFIRMED
    assert result.error_code is None
    assert [
        call.args[1] for call in client.write_gatt_char.await_args_list if not call.args[1].startswith(b"\xaa")
    ] == list(compiled.packets)
    assert coordinator.active_mode == "custom"
    assert coordinator.diy_code == 24
    assert active_workspaces.get("entry-a") is None
    observed = cache.get("entry-a")
    assert observed is not None and observed.confidence is ObservationConfidence.ACTIVATION_MATCH
    assert observed.active_effect is not None and observed.active_effect.item_id == item.id

    snapshot_item = LibraryItem.new("Draft Jump", SingleEffect(1, 0, 60, ((0, 0, 255),)))
    snapshot_result = await engine.async_apply_snapshot(
        coordinator,
        snapshot_item,
        config_entry_id="entry-a",
        updated_at="2026-08-11T00:01:00Z",
    )
    assert snapshot_result.phase is DeploymentPhase.CONFIRMED
    workspace = active_workspaces.get("entry-a")
    assert workspace is not None and workspace.selector_label == "Draft Jump"
    assert workspace.confidence is ObservationConfidence.ACTIVATION_MATCH


async def test_h6199_is_rejected_before_any_write(hass: HomeAssistant) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _coordinator()
    coordinator.model = "H6199"

    with pytest.raises(ValueError, match="not supported"):
        await EffectDeploymentEngine(repository, cache).async_apply_saved(
            coordinator,
            _item(),
            config_entry_id="entry-a",
            updated_at="2026-08-11T00:00:00Z",
        )

    coordinator.send_command.assert_not_awaited()


@pytest.mark.parametrize("selector", (501, 502, 504, 505, 506))
async def test_h61f5_native_presets_apply_through_public_runtime(hass: HomeAssistant, selector: int) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _profile_coordinator("H61F5")
    coordinator._lock = asyncio.Lock()
    coordinator._ensure_connected = AsyncMock(return_value=coordinator._client)
    coordinator.segment_colors = [(1, 2, 3)] * 10
    coordinator.segment_brightness = [100] * 10
    coordinator.segment_kelvin = [0] * 10
    refresh = coordinator.refresh_state.side_effect

    async def refresh_with_scene(request=DEFAULT_REFRESH_REQUEST):
        result = await refresh(request)
        if coordinator.refresh_state.await_count >= 2:
            coordinator.scene_code = selector
        return result

    coordinator.refresh_state.side_effect = refresh_with_scene
    template = resolve_catalogue_template("H61F5", f"template:native-diy:{selector}")
    item = LibraryItem.new(template.label, template.content)
    compiled = compile_application(item, "H61F5", profile=coordinator.profile)
    assert isinstance(compiled, CompiledEffect)

    result = await EffectDeploymentEngine(repository, cache).async_apply_saved(
        coordinator,
        item,
        config_entry_id="entry-a",
        updated_at="2026-08-11T00:00:00Z",
    )

    assert result.phase is DeploymentPhase.CONFIRMED
    assert result.error_code is None
    assert result.verification_confidence is ObservationConfidence.ACTIVATION_MATCH
    assert [call.args[0] for call in coordinator.send_command.await_args_list] == list(compiled.packets)
    assert cache.get("entry-a") is not None


async def test_h61f5_native_preset_recovery_uses_public_application_state(hass: HomeAssistant) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _profile_coordinator("H61F5")
    coordinator._lock = asyncio.Lock()
    coordinator._ensure_connected = AsyncMock(return_value=coordinator._client)
    coordinator.segment_colors = [(1, 2, 3)] * 10
    coordinator.segment_brightness = [100] * 10
    coordinator.segment_kelvin = [0] * 10
    coordinator.async_restore_effect_control_state = AsyncMock(return_value=True)
    template = resolve_catalogue_template("H61F5", "template:native-diy:506")

    result = await EffectDeploymentEngine(repository, cache).async_apply_saved(
        coordinator,
        LibraryItem.new(template.label, template.content),
        config_entry_id="entry-a",
        updated_at="2026-08-11T00:00:00Z",
    )

    assert result.phase is DeploymentPhase.FAILED
    coordinator.async_restore_effect_control_state.assert_awaited_once_with(
        result.prior_state,
        overwritten_diy_code=506,
    )


async def test_h6199_upload_without_selector_readback_stays_uncertain(
    hass: HomeAssistant,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _coordinator()
    coordinator.model = "H6199"
    coordinator.profile = get_profile("H6199")
    coordinator.unknown_scene_code = None
    coordinator.diy_code = 73
    coordinator.async_observe_effect = AsyncMock(return_value=None)
    item = _h6199_item()
    compiled = compile_palette_diy(item, 73)

    result = await EffectDeploymentEngine(repository, cache).async_apply_saved(
        coordinator,
        item,
        config_entry_id="entry-a",
        updated_at="2026-08-11T00:00:00Z",
        diy_code=73,
        destination_consent=approve_diy_destination_operation(coordinator, "entry-a", 73),
    )

    assert result.phase is DeploymentPhase.UNCERTAIN
    assert result.error_code == "device_state_unconfirmed"
    assert result.verification_confidence is ObservationConfidence.UNKNOWN
    assert coordinator.send_command.await_args_list == [
        *[call(packet) for packet in compiled.upload_packets],
        call(compiled.activation_packet),
    ]
    assert coordinator.async_observe_effect.await_count == 2


async def test_h6199_slot_readback_confirms_selection_without_claiming_content_readback(
    hass: HomeAssistant,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _coordinator()
    coordinator.model = "H6199"
    coordinator.profile = get_profile("H6199")
    coordinator.unknown_scene_code = None
    coordinator.diy_code = 73

    _confirm_on_call(coordinator, 2, 73)

    result = await EffectDeploymentEngine(repository, cache).async_apply_saved(
        coordinator,
        _h6199_item(),
        config_entry_id="entry-a",
        updated_at="2026-08-11T00:00:00Z",
        diy_code=73,
        destination_consent=approve_diy_destination_operation(coordinator, "entry-a", 73),
    )

    assert result.phase is DeploymentPhase.CONFIRMED
    assert result.error_code is None
    assert result.verification_confidence is ObservationConfidence.ACTIVATION_MATCH
    assert result.evidence_codes == ("native_diy_positive_ack_required", "effect_content_readback_unavailable")
    assert cache.get("entry-a") is not None
    assert cache.get("entry-a").mode == "custom"
    assert cache.get("entry-a").diy_code == 73
    assert cache.get("entry-a").confidence is ObservationConfidence.ACTIVATION_MATCH
    assert cache.get("entry-a").matched_operation_id == result.operation_id


async def test_h6199_rejects_unsupported_variation_before_any_write(
    hass: HomeAssistant,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _coordinator()
    coordinator.model = "H6199"
    coordinator.profile = get_profile("H6199")

    with pytest.raises(ValueError, match="is not supported"):
        await EffectDeploymentEngine(repository, cache).async_apply_saved(
            coordinator,
            _h6199_item(family=8, variant=11),
            config_entry_id="entry-a",
            updated_at="2026-08-11T00:00:00Z",
        )

    coordinator.send_command.assert_not_awaited()
    coordinator.refresh_state.assert_not_awaited()


@pytest.mark.parametrize("snapshot", [False, True])
async def test_target_content_limits_reject_before_deployment(hass, effect_catalogue_targets, snapshot):
    _broad, narrow = effect_catalogue_targets
    repository, cache = await _repositories(hass)
    coordinator = _coordinator()
    coordinator.model = narrow
    coordinator.is_on = False
    engine = EffectDeploymentEngine(repository, cache)
    apply = engine.async_apply_snapshot if snapshot else engine.async_apply_saved
    item = LibraryItem.new("Unsupported", SingleEffect(0, 1, 50, ((255, 0, 0), (0, 0, 255))))
    before = repository.snapshot()
    with pytest.raises(ValueError, match="variation 1"):
        await apply(coordinator, item, config_entry_id="entry-a", updated_at="2026-08-11T00:00:00Z")
    coordinator.send_command.assert_not_awaited()
    coordinator.refresh_state.assert_not_awaited()
    assert coordinator.is_on is False
    assert repository.snapshot() == before
    assert cache.get("entry-a") is None


async def test_h6199_uncertain_result_emits_structured_evidence_gap(
    hass: HomeAssistant,
) -> None:
    backend = await EffectBackend.async_create(hass)
    coordinator = _coordinator()
    coordinator.model = "H6199"
    coordinator.profile = get_profile("H6199")
    coordinator.unknown_scene_code = None
    coordinator.diy_code = 73
    coordinator.async_observe_effect = AsyncMock(return_value=None)

    result = await backend.engine.async_apply_saved(
        coordinator,
        _h6199_item(),
        config_entry_id="entry-a",
        updated_at="2026-08-11T00:00:00Z",
        diy_code=73,
        destination_consent=approve_diy_destination_operation(coordinator, "entry-a", 73),
    )

    gap = backend.diagnostics.snapshot(config_entry_id="entry-a")["events"][-1]
    assert result.phase is DeploymentPhase.UNCERTAIN
    assert gap["stage"] == "evidence_gap"
    assert gap["code"] == "device_state_uncertain"
    assert gap["presentation"] == "diagnostic_only"
    assert gap["details"] == {
        "confidence": "unknown",
        "error_code": "device_state_unconfirmed",
        "progress_current": 3,
        "progress_total": 3,
    }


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
async def test_workshop_uses_evidenced_model_application(
    hass: HomeAssistant,
    model: str,
    kind: str,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _coordinator()
    coordinator.model = model
    coordinator.profile = get_profile(model)
    item = (
        _type04_item()
        if kind == "basic"
        else _h6199_item()
        if kind == "palette"
        else LibraryItem.new("Workshop", WORKSHOP_PROTOCOL_FIXTURES[0].content(model))
    )
    approved_code = 73 if kind == "palette" else None
    if approved_code is not None:
        coordinator.diy_code = approved_code
    compiled = compile_effect(item, model, diy_code=approved_code or resolve_diy_code(item, model=model))
    domain = legacy_effect_selector_domain(get_profile(model), compiled.content_kind)
    assert domain is not None
    assert domain.value == ("scene" if kind == "palette" else compiled.selector_kind)
    workshop_code = compiled.diy_code
    if kind == "basic":
        _confirm_on_call(coordinator, 2, workshop_code)
    elif kind == "palette":
        _confirm_on_call(coordinator, 2, workshop_code)
    else:
        _confirm_scene_code_on_call(coordinator, 2, workshop_code)
        coordinator.effect = "named catalogue collision"
        coordinator.unknown_scene_code = None

    result = await EffectDeploymentEngine(repository, cache).async_apply_saved(
        coordinator,
        item,
        config_entry_id="entry-a",
        updated_at="2026-08-11T00:00:00Z",
        diy_code=approved_code,
        **(
            {"destination_consent": approve_diy_destination_operation(coordinator, "entry-a", approved_code)}
            if kind == "palette"
            else {}
        ),
    )

    assert result.phase is DeploymentPhase.CONFIRMED
    assert result.diy_code == workshop_code
    assert result.verification_confidence is ObservationConfidence.ACTIVATION_MATCH
    assert coordinator.send_command.await_args_list == [call(packet) for packet in compiled.packets]
    assert cache.get("entry-a").mode == "custom"
    assert cache.get("entry-a").diy_code == workshop_code
    assert cache.get("entry-a").effect is None
    assert result.target_model == model
    assert result.observable_signature == observable_signature_for_compiled(compiled)
    coordinator.async_observe_effect.assert_awaited_once_with(
        {
            "is_on": True,
            "diy_code" if kind in {"basic", "palette"} else "scene_code": workshop_code,
        },
        timeout=4.0,
    )
    await repository.async_load()
    observed = EffectDeploymentEngine(repository, cache).reconcile_current(
        coordinator,
        config_entry_id="entry-a",
        observed_at="2026-08-11T00:01:00Z",
        refreshed=True,
    )
    assert observed.matched_operation_id == result.operation_id
    coordinator.scene_code = workshop_code if kind in {"basic", "palette"} else None
    coordinator.diy_code = None if kind in {"basic", "palette"} else workshop_code
    assert not _activation_matches(coordinator, result)


@pytest.mark.parametrize(
    ("target", "source", "reason"),
    [("H6199", "H617A", "Opaque Workshop"), ("H6179", "H6179", "Workshop application is not supported")],
)
async def test_incompatible_workshop_is_rejected_before_any_write(
    hass: HomeAssistant,
    target: str,
    source: str,
    reason: str,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _coordinator()
    coordinator.model = target
    coordinator.profile = get_profile(target)
    item = LibraryItem.new("Workshop", replace(WORKSHOP_PROTOCOL_FIXTURES[0].content("H617A"), model=source))

    with pytest.raises(ValueError, match=reason):
        await EffectDeploymentEngine(repository, cache).async_apply_saved(
            coordinator,
            item,
            config_entry_id="entry-a",
            updated_at="2026-08-11T00:00:00Z",
        )
    coordinator.send_command.assert_not_awaited()
    coordinator.send_command.assert_not_awaited()


async def test_type04_uses_evidenced_code_and_confirms_readback(
    hass: HomeAssistant,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _coordinator()
    _confirm_on_call(coordinator, 2, 24)

    result = await EffectDeploymentEngine(repository, cache).async_apply_saved(
        coordinator,
        _type04_item(),
        config_entry_id="entry-a",
        updated_at="2026-08-11T00:00:00Z",
    )

    assert result.phase is DeploymentPhase.CONFIRMED
    assert result.diy_code == 24


async def test_h617a_music_profile_applies_base_then_parameters_with_mode_confidence(
    hass: HomeAssistant,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _profile_coordinator("H617A")

    result = await EffectDeploymentEngine(repository, cache).async_apply_saved(
        coordinator,
        _music_item(),
        config_entry_id="entry-a",
        updated_at="2026-08-11T00:00:00Z",
    )

    assert coordinator.music_separation_point == 5
    assert coordinator.music_separation_gradient is True
    assert coordinator.send_command.await_count == 4
    assert result.phase is DeploymentPhase.CONFIRMED
    assert result.diy_code is None
    assert result.content_kind == "music_profile"
    assert result.progress_current == result.progress_total == 2
    assert result.verification_confidence is ObservationConfidence.MODE_MATCH
    coordinator.async_observe_effect.assert_awaited_once_with(
        {"is_on": True, "music_mode": "separation"},
        timeout=4.0,
    )


async def test_h617a_music_profile_applies_style_companion_parameters(
    hass: HomeAssistant,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _profile_coordinator("H617A")
    item = LibraryItem.new(
        "Bloom",
        MusicProfile("H617A", "bloom", 50, None, True, {}),
    )

    result = await EffectDeploymentEngine(repository, cache).async_apply_saved(
        coordinator,
        item,
        config_entry_id="entry-a",
        updated_at="2026-08-11T00:00:00Z",
    )

    assert coordinator.music_calm is True
    assert coordinator.send_command.await_count == 4
    assert result.progress_current == result.progress_total == 2
    assert result.verification_confidence is ObservationConfidence.MODE_MATCH


async def test_music_profile_rejects_parameters_not_owned_by_the_mode(
    hass: HomeAssistant,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _profile_coordinator("H617A")
    item = LibraryItem.new(
        "Rhythm",
        MusicProfile("H617A", "rhythm", 50, None, False, {"point": 3}),
    )

    with pytest.raises(ValueError, match="does not support parameter point"):
        await EffectDeploymentEngine(repository, cache).async_apply_saved(
            coordinator,
            item,
            config_entry_id="entry-a",
            updated_at="2026-08-11T00:00:00Z",
        )

    assert repository.snapshot().records == ()


async def test_music_profile_rejects_a_diy_code_override(
    hass: HomeAssistant,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _profile_coordinator("H617A")

    with pytest.raises(ValueError, match="profiles do not use a DIY code"):
        await EffectDeploymentEngine(repository, cache).async_apply_saved(
            coordinator,
            _music_item(),
            config_entry_id="entry-a",
            updated_at="2026-08-11T00:00:00Z",
            diy_code=24,
        )

    assert repository.snapshot().records == ()


async def test_h6199_music_profile_confirms_all_written_settings(
    hass: HomeAssistant,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _profile_coordinator("H6199")

    result = await EffectDeploymentEngine(repository, cache).async_apply_saved(
        coordinator,
        _music_item("H6199"),
        config_entry_id="entry-a",
        updated_at="2026-08-11T00:00:00Z",
    )

    assert result.progress_current == result.progress_total == 1
    assert result.verification_confidence is ObservationConfidence.SETTINGS_MATCH
    assert coordinator.send_command.await_count == 2


async def test_unsaved_music_profile_persists_the_applied_snapshot(
    hass: HomeAssistant,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _profile_coordinator("H6199")
    item = _music_item("H6199")
    active_workspaces = ActiveEffectWorkspaceRepository(InMemoryVersionedDocumentStore())
    await active_workspaces.async_load()
    published_workspaces = []
    coordinator.async_set_updated_data = MagicMock(
        side_effect=lambda _data: published_workspaces.append(active_workspaces.get("entry-a"))
    )
    result = await EffectDeploymentEngine(
        repository,
        cache,
        active_workspaces,
    ).async_apply_snapshot(
        coordinator,
        item,
        config_entry_id="entry-a",
        updated_at="2026-08-11T00:00:00Z",
    )

    persisted = repository.get(result.operation_id)
    assert persisted.source_kind == "snapshot"
    assert persisted.selector_label == item.name
    assert persisted.source_content_hash == item.content_hash
    assert persisted.item_id is None
    assert persisted.content_kind == "music_profile"
    workspace = active_workspaces.get("entry-a")
    assert workspace is not None
    assert workspace.selector_label == item.name
    assert workspace.content == item.content
    assert isinstance(workspace.content, MusicProfile)
    assert workspace.observable_signature == f"music:{workspace.content.mode}"
    assert workspace.confidence is ObservationConfidence.SETTINGS_MATCH
    assert published_workspaces == [workspace]


@pytest.mark.parametrize("allow_replay", [False, True])
@pytest.mark.parametrize("first_observation", [False, None])
async def test_music_verification_never_replays_profile_to_obtain_readback(
    hass: HomeAssistant,
    allow_replay: bool,
    first_observation: bool | None,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _profile_coordinator("H617A")
    coordinator.profile = replace(coordinator.profile, effect_retry_after_upload=allow_replay)
    coordinator.async_observe_effect.side_effect = [first_observation, True]

    result = await EffectDeploymentEngine(repository, cache).async_apply_saved(
        coordinator,
        _music_item(),
        config_entry_id="entry-a",
        updated_at="2026-08-11T00:00:00Z",
    )

    assert result.phase is DeploymentPhase.CONFIRMED
    packets = [call.args[0] for call in coordinator.send_command.await_args_list]
    assert len(packets) == 4


async def test_profile_delivery_without_readback_does_not_replay_or_restore(hass):
    repository, cache = await _repositories(hass)
    coordinator = _profile_coordinator("H617A")
    coordinator.profile = replace(coordinator.profile, effect_retry_after_upload=True, music_retry_after_upload=True)
    coordinator.async_observe_effect = AsyncMock(return_value=None)
    coordinator.async_restore_effect_control_state = AsyncMock(return_value=True)
    item = _music_item()
    compiled = compile_application(item, coordinator.model, profile=coordinator.profile)
    result = await EffectDeploymentEngine(repository, cache).async_apply_saved(
        coordinator,
        item,
        config_entry_id="entry-a",
        updated_at="2026-11-14T00:00:00Z",
    )
    assert result.phase is DeploymentPhase.UNCERTAIN
    assert result.verification_confidence is ObservationConfidence.UNKNOWN
    assert result.error_code == "device_state_unconfirmed"
    assert [entry.args[0] for entry in coordinator.send_command.await_args_list] == list(compiled.packets)
    coordinator.async_restore_effect_control_state.assert_not_awaited()


@pytest.mark.parametrize("source", ["saved", "snapshot"])
async def test_h6199_video_profile_uses_native_writers_in_profile_order(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
    source: str,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _profile_coordinator("H6199")
    initial = {
        field: value
        for field, value in vars(coordinator).items()
        if field.startswith(("video_", "white_balance_", "relative_brightness", "blank_screen"))
    }
    writers = MagicMock()
    for name in ("active_video_mode", "white_balance", "relative_brightness", "blank_screen"):
        writer = AsyncMock(return_value=True)
        writers.attach_mock(writer, name)
        monkeypatch.setattr(f"custom_components.ha_govee_led_ble.effect_runtime.apply_{name}", writer)
    coordinator.async_observe_effect = AsyncMock(return_value=True)

    engine = EffectDeploymentEngine(repository, cache)
    apply = engine.async_apply_saved if source == "saved" else engine.async_apply_snapshot
    result = await apply(
        coordinator,
        _video_item(),
        config_entry_id="entry-a",
        updated_at="2026-08-11T00:00:00Z",
    )

    assert writers.mock_calls == [
        call.active_video_mode(
            coordinator,
            mode="movie",
            requested_values={
                "full_screen": False,
                "saturation": 63,
                "sound_effects": True,
                "sound_effects_softness": 27,
            },
            relative_brightness=(20, 30, 40, 50),
            writer=ANY,
            verify=True,
            on_write=ANY,
            write_guard=ANY,
        ),
        call.white_balance(coordinator, (13, 3), writer=ANY, verify=False),
        call.relative_brightness(coordinator, (20, 30, 40, 50), writer=ANY, verify=False),
        call.blank_screen(
            coordinator,
            True,
            writer=ANY,
            verify=False,
            on_write=ANY,
        ),
    ]
    assert {field: getattr(coordinator, field) for field in initial} == initial
    coordinator.send_command.assert_not_awaited()
    expectations, _ = compiled_observation(compile_application(_video_item(), "H6199"))
    assert expectations is not None
    expectations.update(
        blank_screen_detection=2,
        blank_screen_low_brightness_duration_seconds=10,
        blank_screen_same_tone_duration_seconds=120,
    )
    coordinator.async_observe_effect.assert_awaited_once_with(expectations, timeout=4.0)
    assert result.phase is DeploymentPhase.CONFIRMED
    assert result.content_kind == "video_profile"
    assert result.diy_code is None
    assert result.progress_current == result.progress_total == 4
    assert result.verification_confidence is ObservationConfidence.SETTINGS_MATCH
    assert result.prior_state is not None
    assert result.prior_state.relative_brightness_left == 75


async def test_h8604_deferred_box_light_write_retires_previous_expectations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = _profile_coordinator("H8604")
    old_values = {
        "hdmi_box_light": True,
        "hdmi_box_brightness": 10,
        "hdmi_box_automatic": True,
        "hdmi_box_effect": 1,
    }
    coordinator._expected_state = {}
    coordinator._expected_state.update((field, (value, float("inf"))) for field, value in old_values.items())
    monkeypatch.setattr(
        "custom_components.ha_govee_led_ble.effect_runtime.apply_active_video_mode",
        AsyncMock(return_value=True),
    )
    coordinator.hdmi_box_light = True
    coordinator.hdmi_box_brightness = 10
    coordinator.hdmi_box_automatic = True
    coordinator.hdmi_box_effect = 1
    item = LibraryItem.new(
        "H8604 box light",
        VideoProfile(
            "H8604",
            "movie",
            True,
            50,
            False,
            50,
            None,
            None,
            None,
            hdmi_box_light=True,
            hdmi_box_brightness=20,
            hdmi_box_automatic=True,
            hdmi_box_effect=1,
        ),
    )
    compiled = compile_application(item, "H8604")
    writes: list[tuple[bytes, object]] = []

    async def writer(packet, *, state_values=None, **_kwargs):
        writes.append((packet, state_values))
        assert not old_values.keys() & coordinator._expected_state.keys()

    await async_apply_compiled_profile(
        coordinator,
        compiled,
        writer=writer,
        defer_confirmation=True,
    )

    assert len(writes) == 1
    assert writes[0][1] == {
        "hdmi_box_light": True,
        "hdmi_box_brightness": 20,
        "hdmi_box_automatic": True,
        "hdmi_box_effect": 1,
    }


async def test_h8604_deferred_hdmi_readback_accepts_fresh_contradiction_and_retries_once(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H8604", configuration_url=None)
    coordinator.pact_type, coordinator.pact_code = 2, 1
    coordinator._resolve_device_profile()
    coordinator.subordinate_20_version = "1.00.00"
    coordinator.subordinate_21_version = "1.00.00"
    coordinator._confirmed_identity_fields.update(frozenset({"subordinate_20_version", "subordinate_21_version"}))
    coordinator.is_on = True
    coordinator.video_full_screen = True
    coordinator.video_saturation = 50
    coordinator.video_sound_effects = False
    coordinator.video_sound_effects_softness = 50
    query = build_hdmi_input(None, "H8604", profile=coordinator.profile)
    replies = iter((1, 2, 2))
    packets: list[bytes] = []

    async def write_gatt_char(_uuid, packet, **_kwargs):
        packet = bytes(packet)
        packets.append(packet)
        if packet == query:
            value = next(replies)
            coordinator._notify_callback(None, bytearray(frame(f"aaa90301{value:02x}")))

    client = MagicMock(is_connected=True, write_gatt_char=AsyncMock(side_effect=write_gatt_char))
    coordinator._client = client
    coordinator._notification_token = object()
    monkeypatch.setattr(coordinator, "_ensure_connected", AsyncMock(return_value=client))
    monkeypatch.setattr(coordinator, "_async_prepare_control_identity", AsyncMock())
    monkeypatch.setattr(
        "custom_components.ha_govee_led_ble.effect_runtime.apply_active_video_mode",
        AsyncMock(return_value=True),
    )
    monkeypatch.setattr(
        coordinator,
        "async_prepare_static_baseline",
        AsyncMock(return_value=_known_static_baseline(coordinator)),
    )
    item = LibraryItem.new(
        "Deferred HDMI",
        VideoProfile("H8604", "movie", True, 50, False, 50, None, None, None, hdmi_input=1),
    )
    compiled = compile_application(item, "H8604", profile=coordinator.profile)
    prepared_video = await async_preflight_compiled_profile(
        coordinator,
        compiled,
    )
    await async_apply_compiled_profile(
        coordinator,
        compiled,
        defer_confirmation=True,
        prepared_video=prepared_video,
    )

    assert build_hdmi_input(1, "H8604", profile=coordinator.profile) in packets
    assert "video_hdmi_input" not in coordinator._expected_state
    monkeypatch.setattr(
        "custom_components.ha_govee_led_ble.effect_runtime.compiled_observation",
        lambda *_args, **_kwargs: ({"video_hdmi_input": 1}, ObservationConfidence.SETTINGS_MATCH),
    )
    engine = EffectDeploymentEngine(AsyncMock())
    transaction = SimpleNamespace(
        current=replace(
            _confirmed_saved_record(item),
            phase=DeploymentPhase.VERIFYING,
            content_kind="video_profile",
            target_mode="video",
        ),
        store=AsyncMock(),
        profile_progress=AsyncMock(),
    )

    result = await engine._async_verify_profile(
        coordinator,
        compiled,
        transaction,
        lambda: True,
        prepared_video=prepared_video,
    )

    assert result[0] is False
    assert packets.count(build_hdmi_input(1, "H8604", profile=coordinator.profile)) == 2
    assert coordinator.video_hdmi_input == 2
    assert "video_hdmi_input" not in coordinator._expected_state


async def test_h8604_toggle_reuses_prepared_policy_and_retries_after_register_mismatch(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H8604", configuration_url=None)
    coordinator.pact_type, coordinator.pact_code = 1, 1
    coordinator._resolve_device_profile()
    coordinator.subordinate_20_version = "1.00.00"
    coordinator.subordinate_21_version = "1.00.00"
    coordinator._confirmed_identity_fields.update(frozenset({"subordinate_20_version", "subordinate_21_version"}))
    coordinator.is_on = True
    coordinator.video_full_screen = True
    coordinator.video_saturation = 50
    coordinator.video_sound_effects = False
    coordinator.video_sound_effects_softness = 50
    blank_query = build_blank_screen_query("H8604")
    hdmi_query = build_hdmi_input(None, "H8604", profile=coordinator.profile)
    packets: list[bytes] = []
    queries = {"blank": 0, "hdmi": 0}

    async def write_gatt_char(_uuid, packet, **_kwargs):
        packet = bytes(packet)
        packets.append(packet)
        if packet == blank_query:
            queries["blank"] += 1
            coordinator._notify_callback(None, bytearray(frame("aaa90c03007800")))
        elif packet == hdmi_query:
            queries["hdmi"] += 1
            value = 1 if queries["hdmi"] == 1 else 2
            coordinator._notify_callback(None, bytearray(frame(f"aaa90301{value:02x}")))

    client = MagicMock(is_connected=True, write_gatt_char=AsyncMock(side_effect=write_gatt_char))
    coordinator._client = client
    coordinator._notification_token = object()
    monkeypatch.setattr(coordinator, "_ensure_connected", AsyncMock(return_value=client))
    monkeypatch.setattr(coordinator, "_async_prepare_control_identity", AsyncMock())
    monkeypatch.setattr(
        coordinator,
        "async_prepare_static_baseline",
        AsyncMock(return_value=_known_static_baseline(coordinator)),
    )
    monkeypatch.setattr(
        "custom_components.ha_govee_led_ble.effect_runtime.apply_active_video_mode",
        AsyncMock(return_value=True),
    )
    monkeypatch.setattr(
        "custom_components.ha_govee_led_ble.effect_runtime.compiled_observation",
        lambda *_args, **_kwargs: (
            {"video_hdmi_input": 1, "blank_screen": False},
            ObservationConfidence.SETTINGS_MATCH,
        ),
    )
    item = LibraryItem.new(
        "Deferred toggle",
        VideoProfile(
            "H8604",
            "movie",
            True,
            50,
            False,
            50,
            None,
            None,
            False,
            hdmi_input=1,
        ),
    )
    compiled = compile_application(item, "H8604", profile=coordinator.profile)
    prepared = await async_preflight_compiled_profile(coordinator, compiled)
    engine = EffectDeploymentEngine(AsyncMock())
    transaction = SimpleNamespace(
        current=replace(
            _confirmed_saved_record(item),
            phase=DeploymentPhase.VERIFYING,
            content_kind="video_profile",
            target_mode="video",
        ),
        store=AsyncMock(),
        profile_progress=AsyncMock(),
    )

    await async_apply_compiled_profile(
        coordinator,
        compiled,
        defer_confirmation=True,
        prepared_video=prepared,
    )
    assert queries["blank"] == 1
    result = await engine._async_verify_profile(
        coordinator,
        compiled,
        transaction,
        lambda: True,
        prepared_video=prepared,
    )

    assert result[0] is False
    assert queries["blank"] == 4
    assert packets.count(build_blank_screen(False, "H8604", duration_seconds=120)) == 2
    assert packets.count(build_hdmi_input(1, "H8604", profile=coordinator.profile)) == 2
    assert "video_hdmi_input" not in coordinator._expected_state


async def test_reduced_video_profile_skips_unsupported_companion_workflows(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    model = "H7000"
    profile = replace(
        MODEL_PROFILES["H6199"],
        name="Synthetic video device",
        supports_video_capture_region=False,
        supports_video_saturation=False,
        supports_video_sound_effects=False,
        supports_white_balance=False,
        supports_relative_brightness=False,
        supports_blank_screen=False,
    )
    monkeypatch.setitem(MODEL_PROFILES, model, profile)
    repository, cache = await _repositories(hass)
    coordinator = GoveeBLECoordinator(
        hass, "AA:BB:CC:DD:EE:FF", model, configuration_url="homeassistant://ha-govee-led-ble/editor/entry-a"
    )
    qualify_coordinator_identity(coordinator)
    coordinator.is_on = True
    coordinator.video_saturation = 88
    coordinator.video_sound_effects_softness = 50
    monkeypatch.setattr(
        coordinator,
        "async_prepare_static_baseline",
        AsyncMock(return_value=PriorControlState("colour", True, 50, (10, 20, 30), static_rgb_known=True)),
    )
    client = MagicMock(is_connected=True, write_gatt_char=AsyncMock())
    monkeypatch.setattr(coordinator, "_ensure_connected", AsyncMock(return_value=client))

    async def refresh(request=DEFAULT_REFRESH_REQUEST):
        for field in ("is_on", "brightness_pct", "color_mode"):
            coordinator._field_revisions[field] = coordinator._field_revisions.get(field, 0) + 1
        return True

    monkeypatch.setattr(coordinator, "refresh_state", AsyncMock(side_effect=refresh))

    async def refresh_segments():
        coordinator.segment_colors = [(1, 2, 3)] * coordinator.profile.segment_count
        coordinator.segment_brightness = [100] * coordinator.profile.segment_count
        coordinator.segment_state_source = "observed"
        return True

    monkeypatch.setattr(coordinator, "async_refresh_segments", AsyncMock(side_effect=refresh_segments))
    monkeypatch.setattr(
        coordinator,
        "async_observe_effect",
        AsyncMock(
            side_effect=lambda values, *, timeout: all(
                getattr(coordinator, key) == value for key, value in values.items()
            )
        ),
    )
    apply_white = AsyncMock()
    apply_brightness = AsyncMock()
    apply_blank = AsyncMock()
    monkeypatch.setattr("custom_components.ha_govee_led_ble.effect_runtime.apply_white_balance", apply_white)
    monkeypatch.setattr("custom_components.ha_govee_led_ble.effect_runtime.apply_relative_brightness", apply_brightness)
    monkeypatch.setattr("custom_components.ha_govee_led_ble.effect_runtime.apply_blank_screen", apply_blank)
    item = LibraryItem.new("Movie", VideoProfile(model, "movie", None, None, None, None, None, None, None))

    result = await EffectDeploymentEngine(repository, cache).async_apply_saved(
        coordinator,
        item,
        config_entry_id="entry-a",
        updated_at="2026-08-11T00:00:00Z",
    )

    client.write_gatt_char.assert_awaited_once_with(
        WRITE_UUID, build_video_mode("movie", True, 88, False, 50, "H6199"), response=False
    )
    assert coordinator.video_mode == "movie"
    assert call(RefreshRequest(on=True, video_mode="movie")) in coordinator.refresh_state.await_args_list
    coordinator.async_observe_effect.assert_awaited_once_with({"is_on": True, "video_mode": "movie"}, timeout=4.0)
    apply_white.assert_not_awaited()
    apply_brightness.assert_not_awaited()
    apply_blank.assert_not_awaited()
    assert result.phase is DeploymentPhase.CONFIRMED
    assert result.progress_current == result.progress_total == 1
    assert result.verification_confidence is ObservationConfidence.MODE_MATCH


async def test_video_profile_requires_complete_prior_display_state(
    hass: HomeAssistant,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _profile_coordinator("H6199")
    coordinator.blank_screen = None
    operation_id = uuid4()

    with pytest.raises(RuntimeError, match="current video settings are incomplete"):
        await EffectDeploymentEngine(repository, cache).async_apply_saved(
            coordinator,
            _video_item(),
            config_entry_id="entry-a",
            updated_at="2026-08-11T00:00:00Z",
            operation_id=operation_id,
        )

    failed = repository.get(operation_id)
    assert failed.phase is DeploymentPhase.FAILED
    assert failed.error_code == "deployment_failed"
    assert failed.prior_state is None


async def test_video_profile_failure_restores_complete_prior_state(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository, cache = await _repositories(hass)
    coordinator = _profile_coordinator("H6199")
    coordinator.async_restore_effect_control_state = AsyncMock(return_value=True)
    monkeypatch.setattr(
        "custom_components.ha_govee_led_ble.effect_runtime.apply_active_video_mode",
        AsyncMock(return_value=True),
    )
    monkeypatch.setattr(
        "custom_components.ha_govee_led_ble.effect_runtime.apply_white_balance",
        AsyncMock(return_value=True),
    )
    monkeypatch.setattr(
        "custom_components.ha_govee_led_ble.effect_runtime.apply_relative_brightness",
        AsyncMock(side_effect=RuntimeError("write failed")),
    )
    operation_id = uuid4()

    with pytest.raises(RuntimeError, match="write failed"):
        await EffectDeploymentEngine(repository, cache).async_apply_saved(
            coordinator,
            _video_item(),
            config_entry_id="entry-a",
            updated_at="2026-08-11T00:00:00Z",
            operation_id=operation_id,
        )

    failed = repository.get(operation_id)
    assert failed.phase is DeploymentPhase.FAILED
    assert failed.progress_current == 2
    coordinator.async_restore_effect_control_state.assert_awaited_once()
    assert coordinator.async_restore_effect_control_state.await_args.kwargs == {"overwritten_diy_code": None}
