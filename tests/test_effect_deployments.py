"""Deployment, observation and user-state persistence remain separate from the library."""

from __future__ import annotations

from dataclasses import replace
from hashlib import sha256
from typing import Any
from uuid import uuid4

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from custom_components.ha_govee_led_ble.effect_deployments import (
    DEPLOYMENT_STORE_KEY,
    DEPLOYMENT_STORE_MINOR_VERSION,
    DEPLOYMENT_STORE_VERSION,
    DeploymentPhase,
    DeploymentRecord,
    EffectDeploymentRepository,
    ObservationConfidence,
    PriorControlState,
)
from custom_components.ha_govee_led_ble.effect_domain import (
    LibraryItem,
    PaintedEffect,
    SingleEffect,
    effect_content_hash,
)
from custom_components.ha_govee_led_ble.effect_identity import (
    DEVICE_CACHE_STORE_KEY,
    DEVICE_CACHE_STORE_MINOR_VERSION,
    DEVICE_CACHE_STORE_VERSION,
    ActiveEffectHint,
    EffectDeviceCache,
    ObservedDeviceState,
)
from custom_components.ha_govee_led_ble.effect_limits import (
    MAX_DEPLOYMENT_RECORDS,
    MAX_DEPLOYMENT_STORE_BYTES,
    MAX_JSON_STRING_LENGTH,
    MAX_STORE_JSON_NODES,
    validate_json_document_metrics,
)
from custom_components.ha_govee_led_ble.effect_storage import (
    EffectNotFoundError,
    EffectStorageError,
    EffectVersionConflictError,
)
from custom_components.ha_govee_led_ble.effect_user_state import (
    MAX_RECENT_COLOURS,
    USER_STATE_STORE_KEY,
    USER_STATE_STORE_MINOR_VERSION,
    USER_STATE_STORE_VERSION,
    EffectUserState,
    EffectUserStateRepository,
)
from tests.storage_test_double import InMemoryVersionedDocumentStore


def _item() -> LibraryItem:
    return LibraryItem.new("Test", SingleEffect(0, 0, 50, ((255, 0, 0),)))


def _deployment(phase: DeploymentPhase = DeploymentPhase.COMPILING) -> DeploymentRecord:
    item = _item()
    return DeploymentRecord(
        operation_id=uuid4(),
        config_entry_id="entry-a",
        diy_code=800,
        phase=phase,
        compiler_version=1,
        artifact_sha256=sha256(b"artifact").hexdigest(),
        updated_at="2026-08-11T00:00:00Z",
        source_kind="saved_effect",
        selector_label=item.name,
        source_origin_kind=item.origin.kind.value,
        source_content_hash=item.content_hash,
        item_id=item.id,
        item_version=1,
    )


async def test_personal_repositories_use_injected_stores_without_home_assistant() -> None:
    user_store = InMemoryVersionedDocumentStore()
    user_state = EffectUserStateRepository(user_store)
    await user_state.async_load()
    state = EffectUserState("user-a", navigation={"section": "scenes"})
    user_state.set(state)

    assert user_store.data is None
    assert user_store.delayed_seconds == 5

    await user_store.async_fire_delayed_save()
    reloaded_user_state = EffectUserStateRepository(user_store)
    await reloaded_user_state.async_load()
    assert reloaded_user_state.get("user-a") == state


async def test_optional_observation_metadata_and_legacy_records_reload() -> None:
    legacy = _deployment(DeploymentPhase.CONFIRMED).to_dict()
    legacy.pop("target_model")
    legacy.pop("observable_signature")
    parsed = DeploymentRecord.from_dict(legacy)
    assert parsed.target_model is parsed.observable_signature is None
    record = replace(parsed, target_model="H6199", observable_signature="scene-code:401")
    store = InMemoryVersionedDocumentStore()
    repository = EffectDeploymentRepository(store)
    await repository.async_load()
    await repository.async_put(record, expected_version=None)
    reloaded = EffectDeploymentRepository(store)
    assert (await reloaded.async_load()).records == (record,)
    assert "target_model" not in record.to_public_dict()


async def test_library_hash_reconciliation_updates_deployments_and_active_hints() -> None:
    item = _item()
    stale_hash = "0" * 64
    deployment_store = InMemoryVersionedDocumentStore()
    deployments = EffectDeploymentRepository(deployment_store)
    await deployments.async_load()
    record = replace(
        _deployment(DeploymentPhase.CONFIRMED),
        item_id=item.id,
        item_version=item.version,
        source_content_hash=stale_hash,
    )
    await deployments.async_put(record, expected_version=0)

    cache_store = InMemoryVersionedDocumentStore()
    cache = EffectDeviceCache(cache_store)
    await cache.async_load()
    state = ObservedDeviceState(
        config_entry_id="entry-a",
        mode="custom",
        observed_at="2026-08-11T00:00:00Z",
        confidence=ObservationConfidence.ACTIVATION_MATCH,
        diy_code=800,
        active_effect=replace(
            ActiveEffectHint.from_record(
                record,
                observable_signature="custom:800",
                confidence=ObservationConfidence.ACTIVATION_MATCH,
            ),
            content_hash=stale_hash,
        ),
    )
    cache.set(state)
    await cache.async_flush()

    await deployments.async_reconcile_library_hashes((item,))
    await cache.async_reconcile_library_hashes((item,))

    assert deployments.get(record.operation_id).source_content_hash == item.content_hash
    reconciled = cache.get("entry-a")
    assert reconciled is not None
    assert reconciled.active_effect is not None
    assert reconciled.active_effect.content_hash == item.content_hash


async def test_config_entry_removal_purges_device_scoped_effect_state() -> None:
    deployment_store = InMemoryVersionedDocumentStore()
    deployments = EffectDeploymentRepository(deployment_store)
    await deployments.async_load()
    removed = _deployment()
    retained = replace(
        _deployment(),
        config_entry_id="entry-b",
    )
    await deployments.async_put(removed, expected_version=0)
    await deployments.async_put(retained, expected_version=1)

    await deployments.async_delete_device("entry-a")

    assert deployments.get_optional(removed.operation_id) is None
    assert deployments.get(retained.operation_id) == retained

    cache_store = InMemoryVersionedDocumentStore()
    cache = EffectDeviceCache(cache_store)
    await cache.async_load()
    cache.set(
        ObservedDeviceState(
            config_entry_id="entry-a",
            mode="custom",
            observed_at="2026-08-11T00:00:00Z",
        )
    )
    await cache.async_delete_device("entry-a")
    assert cache.get("entry-a") is None

    user_store = InMemoryVersionedDocumentStore()
    user_state = EffectUserStateRepository(user_store)
    await user_state.async_load()
    user_state.set(
        EffectUserState(
            "user-a",
            selected_config_entry_id="entry-a",
            navigation={"section": "scenes"},
        )
    )
    await user_state.async_clear_config_entry("entry-a")
    assert user_state.get("user-a").selected_config_entry_id is None
    assert user_state.get("user-a").navigation == {"section": "scenes"}


async def test_deployment_repositories_use_injected_stores_without_home_assistant() -> None:
    deployment_store = InMemoryVersionedDocumentStore()
    deployments = EffectDeploymentRepository(deployment_store)
    await deployments.async_load()
    pending = _deployment()
    await deployments.async_put(pending, expected_version=0)

    reloaded_deployments = EffectDeploymentRepository(deployment_store)
    snapshot = await reloaded_deployments.async_load()

    assert snapshot.version == 2
    interrupted = reloaded_deployments.get(pending.operation_id)
    assert interrupted.phase is DeploymentPhase.FAILED
    assert interrupted.error_code == "home_assistant_restarted_before_write"
    assert deployment_store.save_count == 2

    progress = replace(
        interrupted,
        progress_current=1,
        progress_total=2,
    )
    await reloaded_deployments.async_put(
        progress,
        expected_version=snapshot.version,
        durable=False,
    )
    assert deployment_store.save_count == 2
    assert deployment_store.delayed_seconds == 5

    cache_store = InMemoryVersionedDocumentStore()
    cache = EffectDeviceCache(cache_store)
    await cache.async_load()
    observed = ObservedDeviceState(
        config_entry_id="entry-a",
        mode="diy",
        observed_at="2026-08-11T00:00:00Z",
        confidence=ObservationConfidence.EXACT_SESSION,
        matched_operation_id=pending.operation_id,
    )
    cache.set(observed)

    assert cache_store.data is None
    assert cache_store.delayed_seconds == 5

    await cache_store.async_fire_delayed_save()
    reloaded_cache = EffectDeviceCache(cache_store)
    states = await reloaded_cache.async_load()
    assert states[0].confidence is ObservationConfidence.UNKNOWN
    assert states[0].matched_operation_id is None


async def test_deployment_transitions_are_durable(hass: HomeAssistant) -> None:
    repository = EffectDeploymentRepository(hass)
    assert (await repository.async_load()).version == 0
    pending = _deployment()

    saved = await repository.async_put(pending, expected_version=0)
    confirmed = replace(
        pending,
        phase=DeploymentPhase.CONFIRMED,
        updated_at="2026-08-11T00:00:10Z",
    )
    saved = await repository.async_put(confirmed, expected_version=saved.version)

    reloaded = EffectDeploymentRepository(hass)
    assert (await reloaded.async_load()).version == saved.version
    assert reloaded.get(pending.operation_id).phase is DeploymentPhase.CONFIRMED

    with pytest.raises(EffectVersionConflictError):
        await reloaded.async_put(confirmed, expected_version=0)
    with pytest.raises(EffectNotFoundError):
        reloaded.get(uuid4())


@pytest.mark.parametrize(
    ("phase", "progress_current", "progress_total", "terminal_phase", "error_code"),
    [
        (
            DeploymentPhase.COMPILING,
            0,
            5,
            DeploymentPhase.FAILED,
            "home_assistant_restarted_before_write",
        ),
        (DeploymentPhase.UPLOADING, 2, 5, DeploymentPhase.UNCERTAIN, "home_assistant_restarted"),
        (DeploymentPhase.ACTIVATING, 4, 5, DeploymentPhase.UNCERTAIN, "home_assistant_restarted"),
        (DeploymentPhase.VERIFYING, 5, 5, DeploymentPhase.UNCERTAIN, "home_assistant_restarted"),
        (DeploymentPhase.RECOVERING, 5, 5, DeploymentPhase.UNCERTAIN, "home_assistant_restarted"),
    ],
)
async def test_inflight_deployment_gets_truthful_terminal_state_after_restart(
    hass: HomeAssistant,
    phase: DeploymentPhase,
    progress_current: int,
    progress_total: int,
    terminal_phase: DeploymentPhase,
    error_code: str,
) -> None:
    repository = EffectDeploymentRepository(hass)
    await repository.async_load()
    inflight = replace(
        _deployment(phase),
        progress_current=progress_current,
        progress_total=progress_total,
    )
    await repository.async_put(inflight, expected_version=0)

    reloaded = EffectDeploymentRepository(hass)
    snapshot = await reloaded.async_load()
    interrupted = reloaded.get(inflight.operation_id)

    assert snapshot.version == 2
    assert interrupted.phase is terminal_phase
    assert interrupted.error_code == error_code
    assert interrupted.progress_current == progress_current
    assert interrupted.progress_total == progress_total


@pytest.mark.parametrize(
    ("legacy_phase", "canonical_phase"),
    [
        (DeploymentPhase.PENDING, DeploymentPhase.FAILED),
        (DeploymentPhase.UNKNOWN, DeploymentPhase.UNCERTAIN),
        (DeploymentPhase.INTERRUPTED, DeploymentPhase.UNCERTAIN),
    ],
)
async def test_legacy_deployment_phases_remain_loadable(
    hass: HomeAssistant,
    legacy_phase: DeploymentPhase,
    canonical_phase: DeploymentPhase,
) -> None:
    legacy = _deployment(legacy_phase)
    store = Store[dict[str, Any]](
        hass,
        1,
        DEPLOYMENT_STORE_KEY,
        private=True,
        atomic_writes=True,
        minor_version=3,
    )
    legacy_document = legacy.to_dict()
    legacy_document["item_revision"] = legacy_document.pop("item_version")
    for key in (
        "source_kind",
        "selector_label",
        "source_origin_kind",
        "source_origin_id",
        "source_content_hash",
    ):
        legacy_document.pop(key)
    await store.async_save(
        {
            "revision": 1,
            "records": {str(legacy.operation_id): legacy_document},
        }
    )

    repository = EffectDeploymentRepository(hass)
    await repository.async_load()

    assert repository.get(legacy.operation_id).phase is canonical_phase


async def test_legacy_painted_snapshot_uses_shared_schema_migration(hass: HomeAssistant) -> None:
    legacy = _deployment(DeploymentPhase.CONFIRMED)
    document = legacy.to_dict()
    document["item_id"] = None
    document["item_revision"] = document.pop("item_version")
    for key in (
        "source_kind",
        "selector_label",
        "source_origin_kind",
        "source_origin_id",
        "source_content_hash",
    ):
        document.pop(key)
    document["snapshot"] = {
        "name": "Legacy paint",
        "content": {
            "kind": "h617a_painted",
            "effect": "clockwise",
            "speed": 50,
            "brightness": 100,
            "background": [0, 0, 0],
            "groups": [{"fill": [255, 0, 0], "segments": [0]}],
        },
        "provenance": {
            "source_kind": "authored",
            "source_id": None,
        },
    }
    await Store[dict[str, Any]](
        hass,
        1,
        DEPLOYMENT_STORE_KEY,
        private=True,
        atomic_writes=True,
        minor_version=3,
    ).async_save(
        {
            "revision": 1,
            "records": {str(legacy.operation_id): document},
        }
    )

    repository = EffectDeploymentRepository(hass)
    await repository.async_load()

    migrated = repository.get(legacy.operation_id)
    expected = PaintedEffect("clockwise", 50, 100, ((255, 0, 0),) + (None,) * 14)
    assert migrated.source_kind == "snapshot"
    assert migrated.source_content_hash == effect_content_hash(expected)


def test_unsaved_apply_records_content_free_source_metadata() -> None:
    item = _item()

    record = DeploymentRecord(
        operation_id=uuid4(),
        config_entry_id="entry-a",
        diy_code=800,
        phase=DeploymentPhase.PENDING,
        compiler_version=1,
        artifact_sha256=sha256(b"artifact").hexdigest(),
        updated_at="2026-08-11T00:00:00Z",
        source_kind="snapshot",
        selector_label=item.name,
        source_origin_kind=item.origin.kind.value,
        source_content_hash=item.content_hash,
    )

    document = record.to_dict()
    assert DeploymentRecord.from_dict(document) == record
    assert "snapshot" not in document
    assert "content" not in document


@pytest.mark.parametrize(
    "field,value",
    [
        ("music_body", 123),
        ("music_body", "zz"),
        ("music_body", "00"),
        ("music_body", "00" * (255 * 17)),
        ("music_body", ""),
        ("music_body", "3101ff000005640a"),
        ("segment_colors", []),
        ("segment_colors", [[1, 2, 3]] * 31),
        ("segment_colors", [[1, 2, True]]),
        ("segment_brightness", [True]),
        ("segment_brightness", [101]),
        ("segment_brightness", [-1]),
        ("segment_brightness_observed", 1),
        ("segment_kelvin", [True]),
        ("segment_kelvin", [-1]),
        ("segment_kelvin", [999]),
        ("segment_kelvin", [10001]),
        ("segment_kelvin", [0, 4000]),
        ("segment_kelvin", {"0": 4000}),
        ("panel_enabled", 1),
        ("ring_enabled", "on"),
        ("source_0_enabled", 1),
        ("static_colour_observed", "true"),
        ("static_colour_observed", 1),
        ("brightness_pct_known", "false"),
        ("brightness_pct_known", 0),
    ],
)
def test_prior_state_rejects_invalid_body_and_segment_persistence(field, value):
    from custom_components.ha_govee_led_ble.effect_persistence_validation import EffectStorageError

    raw = PriorControlState("music", True, 50, (1, 2, 3), music_model="H617A", music_mode="separation").to_dict()
    raw.update(segment_colors=[[1, 2, 3]], segment_brightness=[50])
    raw[field] = value
    with pytest.raises(EffectStorageError):
        PriorControlState.from_dict(raw)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("music_separation_point", {"invalid": 1}),
        ("music_separation_point", 256),
        ("music_separation_gradient", 1),
        ("music_hopping_brightness", True),
        ("music_piano_key_count", -1),
        ("music_fountain_direction", ["clockwise"]),
        ("music_fountain_direction", "sideways"),
        ("music_daynight_segments", 256),
        ("music_daynight_speed", "10"),
        ("music_daynight_gradient", []),
    ],
)
def test_modern_music_mapping_discards_redundant_legacy_values(field, value):
    prior = PriorControlState("music", True, 50, (1, 2, 3), music_parameters={})
    raw = {**prior.to_dict(), field: value}
    restored = PriorControlState.from_dict(raw)
    assert restored == prior
    assert field not in restored.to_dict()


def test_prior_state_legacy_missing_fields_stay_unknown():
    prior = PriorControlState.from_dict(
        {"mode": "colour", "is_on": False, "brightness_pct": 37, "rgb_color": [1, 2, 3]}
    )
    assert prior.music_body is prior.segment_colors is prior.segment_brightness is None
    assert prior.panel_enabled is prior.ring_enabled is None
    assert not {"music_body", "segment_colors", "segment_brightness"} & prior.to_dict().keys()
    assert prior.brightness_pct_known is None and "brightness_pct_known" not in prior.to_dict()
    assert prior.video_sound_effects_softness is None
    assert prior.video_saturation_register is None
    assert "video_sound_effects_softness" not in prior.to_dict()
    assert "video_saturation_register" not in prior.to_dict()


@pytest.mark.parametrize("softness", [0, 100])
def test_prior_state_preserves_bounded_video_softness(softness):
    prior = PriorControlState(
        mode="video",
        is_on=True,
        brightness_pct=50,
        rgb_color=(1, 2, 3),
        video_sound_effects_softness=softness,
    )

    assert PriorControlState.from_dict(prior.to_dict()).video_sound_effects_softness == softness


@pytest.mark.parametrize("value", [0, 100])
def test_prior_state_preserves_observed_video_saturation_register(value):
    prior = PriorControlState(
        mode="video",
        is_on=True,
        brightness_pct=50,
        rgb_color=(1, 2, 3),
        video_saturation_register=value,
    )

    restored = PriorControlState.from_dict(prior.to_dict())

    assert restored.video_saturation_register == value
    assert restored.to_dict()["video_saturation_register"] == value


def test_prior_state_preserves_unknown_brightness_authority():
    prior = PriorControlState("colour", True, 100, (1, 2, 3), brightness_pct_known=False)
    restored = PriorControlState.from_dict(prior.to_dict())
    assert restored.brightness_pct_known is False
    assert restored.to_dict()["brightness_pct_known"] is False


def test_prior_state_preserves_rendered_levels_and_unknown_native_segment_intent():
    prior = PriorControlState(
        "colour",
        True,
        51,
        (1, 2, 3),
        segment_colors=((255, 32, 16), (217, 225, 255), (4, 5, 6)),
        segment_brightness=(20, 73, 41),
        segment_brightness_observed=True,
        segment_kelvin=(0, 9000, None),
        static_colour_observed=True,
    )

    restored = PriorControlState.from_dict(prior.to_dict())

    assert restored.segment_colors == prior.segment_colors
    assert restored.segment_brightness == prior.segment_brightness
    assert restored.segment_brightness_observed
    assert restored.segment_kelvin == (0, 9000, None)
    assert restored.static_colour_observed


def test_prior_state_round_trips_thirty_segments():
    prior = PriorControlState(
        "colour",
        True,
        50,
        (1, 2, 3),
        segment_colors=((1, 2, 3),) * 30,
        segment_brightness=(50,) * 30,
        panel_enabled=False,
        ring_enabled=True,
        source_0_enabled=False,
        source_1_enabled=True,
    )

    assert PriorControlState.from_dict(prior.to_dict()) == prior


def test_deployment_round_trip_preserves_prior_state_and_verification_confidence() -> None:
    prior_state = PriorControlState(
        mode="video",
        is_on=True,
        brightness_pct=72,
        rgb_color=(1, 2, 3),
        color_temp_kelvin=4000,
        segment_colors=((1, 2, 3),) * 14 + ((3, 2, 1),),
        segment_brightness=(30,) * 14 + (70,),
        effect="forest",
        scene_code=2163,
        diy_code=800,
        music_mode="separation",
        music_model="H617A",
        music_body=bytes.fromhex("3205ff7f00ff0000ffff000000ff00ff0001015e0000000000000000000000"),
        video_mode="game",
        music_sensitivity=50,
        music_calm=True,
        music_color=(4, 5, 6),
        music_separation_point=4,
        music_separation_gradient=False,
        music_hopping_brightness=40,
        music_piano_key_count=12,
        music_fountain_direction="two_way",
        music_daynight_segments=6,
        music_daynight_speed=30,
        music_daynight_gradient=True,
        video_full_screen=False,
        video_saturation=63,
        video_sound_effects=True,
        video_sound_effects_softness=27,
        white_balance_red=21,
        white_balance_blue=5,
        relative_brightness_left=20,
        relative_brightness_top=30,
        relative_brightness_right=40,
        relative_brightness_bottom=50,
        blank_screen=True,
        blank_screen_detection=2,
        blank_screen_low_brightness_duration_seconds=10,
        blank_screen_same_tone_duration_seconds=120,
    )
    record = replace(
        _deployment(DeploymentPhase.CONFIRMED),
        prior_state=prior_state,
        verification_confidence=ObservationConfidence.ACTIVATION_MATCH,
        target_mode="scene",
        target_effect="forest",
        evidence_codes=(
            "scene_payload_readback_unavailable",
            "layered_field_semantics_uncalibrated",
        ),
    )

    restored = DeploymentRecord.from_dict(record.to_dict())

    assert restored == record
    assert restored.to_public_dict()["verification_confidence"] == "activation_match"
    assert restored.to_public_dict()["target_mode"] == "scene"
    assert restored.to_public_dict()["target_effect"] == "forest"


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"scene_code": -1}, "prior scene code must be from 0 to 65535"),
        ({"music_separation_point": -1}, "prior separation point must be from 0 to 255"),
        ({"music_separation_gradient": 1}, "prior separation gradient must be a boolean"),
        ({"music_fountain_direction": "sideways"}, "prior fountain direction is invalid"),
        ({"white_balance_red": 256}, "prior white-balance red must be from 0 to 255"),
        ({"blank_screen": 1}, "prior blank-screen state must be a boolean or null"),
    ],
)
def test_invalid_profile_recovery_state_is_rejected(changes, message) -> None:
    state = PriorControlState(
        mode="colour",
        is_on=True,
        brightness_pct=72,
        rgb_color=(1, 2, 3),
    )

    with pytest.raises(EffectStorageError, match=message):
        replace(state, **changes)


def test_upload_only_deployment_round_trip_preserves_nullable_selector_and_completion_confidence() -> None:
    record = replace(
        _deployment(DeploymentPhase.APPLIED),
        diy_code=None,
        verification_confidence=ObservationConfidence.WRITE_COMPLETED,
    )

    restored = DeploymentRecord.from_dict(record.to_dict())

    assert restored == record
    assert restored.to_public_dict()["diy_code"] is None
    assert restored.to_public_dict()["verification_confidence"] == "write_completed"


@pytest.mark.parametrize(
    "changes",
    [
        {"config_entry_id": ""},
        {"diy_code": -1},
        {"target_mode": "invalid"},
        {"target_mode": "scene", "target_effect": None, "diy_code": None},
        {"compiler_version": 0},
        {"artifact_sha256": "short"},
        {"updated_at": ""},
        {"progress_current": 2, "progress_total": 1},
        {"item_id": None, "item_version": None},
        {"source_kind": "snapshot"},
        {"source_content_hash": "short"},
    ],
)
def test_invalid_deployments_are_rejected(changes) -> None:
    with pytest.raises(EffectStorageError):
        replace(_deployment(), **changes)


def test_observation_does_not_contain_authored_definition() -> None:
    deployment = _deployment(DeploymentPhase.CONFIRMED)
    state = ObservedDeviceState(
        config_entry_id="entry-a",
        mode="custom",
        observed_at="2026-08-11T00:00:00Z",
        confidence=ObservationConfidence.ACTIVATION_MATCH,
        diy_code=800,
        matched_operation_id=deployment.operation_id,
        active_effect=ActiveEffectHint.from_record(
            deployment,
            observable_signature="custom:800",
            confidence=ObservationConfidence.ACTIVATION_MATCH,
        ),
    )

    restored = ObservedDeviceState.from_dict(state.to_dict())
    document = restored.to_dict()

    assert restored == state
    assert "content" not in document
    assert isinstance(document["active_effect"], dict)
    assert "content" not in document["active_effect"]


async def test_device_cache_drops_session_confidence_after_reload(
    hass: HomeAssistant,
) -> None:
    cache = EffectDeviceCache(hass)
    await cache.async_load()
    deployment = _deployment(DeploymentPhase.CONFIRMED)
    state = ObservedDeviceState(
        config_entry_id="entry-a",
        mode="custom",
        observed_at="2026-08-11T00:00:00Z",
        confidence=ObservationConfidence.ACTIVATION_MATCH,
        diy_code=800,
        matched_operation_id=deployment.operation_id,
        active_effect=ActiveEffectHint.from_record(
            deployment,
            observable_signature="custom:800",
            confidence=ObservationConfidence.ACTIVATION_MATCH,
        ),
    )
    cache.set(state)
    assert cache.get("entry-a") == state

    await cache.async_flush()
    reloaded = EffectDeviceCache(hass)
    states = await reloaded.async_load()

    assert states[0].confidence is ObservationConfidence.UNKNOWN
    assert states[0].matched_operation_id is None
    assert states[0].active_effect is not None
    assert states[0].active_effect.confidence is ObservationConfidence.UNKNOWN
    assert states[0].active_effect.item_id == deployment.item_id


async def test_device_cache_drops_native_identity_after_reload(
    hass: HomeAssistant,
) -> None:
    cache = EffectDeviceCache(hass)
    await cache.async_load()
    cache.set(
        ObservedDeviceState(
            config_entry_id="entry-a",
            mode="video",
            observed_at="2026-08-11T00:00:00Z",
            native_mode="movie",
        )
    )
    await cache.async_flush()

    (restored,) = await EffectDeviceCache(hass).async_load()

    assert restored.mode == "video"
    assert restored.native_mode is None


async def test_legacy_device_cache_migrates_without_claiming_active_identity(
    hass: HomeAssistant,
) -> None:
    legacy_state = ObservedDeviceState(
        config_entry_id="entry-a",
        mode="custom",
        observed_at="2026-08-11T00:00:00Z",
        confidence=ObservationConfidence.ACTIVATION_MATCH,
        diy_code=800,
        matched_operation_id=uuid4(),
    ).to_dict()
    legacy_state.pop("active_effect")
    await Store[dict[str, Any]](
        hass,
        1,
        DEVICE_CACHE_STORE_KEY,
        private=True,
        atomic_writes=True,
        minor_version=2,
    ).async_save({"devices": {"entry-a": legacy_state}})

    (migrated,) = await EffectDeviceCache(hass).async_load()

    assert migrated.confidence is ObservationConfidence.UNKNOWN
    assert migrated.matched_operation_id is None
    assert migrated.active_effect is None


async def test_user_state_migration_removes_retired_special_diy_navigation(
    hass: HomeAssistant,
) -> None:
    await Store[dict[str, Any]](
        hass,
        USER_STATE_STORE_VERSION,
        USER_STATE_STORE_KEY,
        private=True,
        atomic_writes=True,
        minor_version=USER_STATE_STORE_MINOR_VERSION - 1,
    ).async_save(
        {
            "users": {
                "user-a": EffectUserState(
                    "user-a",
                    navigation={
                        "section": "custom",
                        "custom_category": "special-diy",
                        "auto_save": True,
                    },
                ).to_dict()
            }
        }
    )

    (migrated,) = await EffectUserStateRepository(hass).async_load()

    assert migrated.navigation == {
        "section": "custom",
        "auto_save": True,
    }


@pytest.mark.parametrize(
    "state",
    [
        lambda: EffectUserState("", ()),
        lambda: EffectUserState(
            "user",
            tuple((value, 0, 0) for value in range(MAX_RECENT_COLOURS + 1)),
        ),
        lambda: EffectUserState("user", ((1, 2, 3), (1, 2, 3))),
    ],
)
def test_invalid_personal_state_is_rejected(state) -> None:
    with pytest.raises(EffectStorageError):
        state()


async def test_recovery_stores_drop_only_malformed_records(
    hass: HomeAssistant,
) -> None:
    valid_deployment = _deployment(DeploymentPhase.CONFIRMED)
    deployment_store = Store[dict[str, Any]](
        hass,
        DEPLOYMENT_STORE_VERSION,
        DEPLOYMENT_STORE_KEY,
        private=True,
        atomic_writes=True,
        minor_version=DEPLOYMENT_STORE_MINOR_VERSION,
    )
    await deployment_store.async_save(
        {
            "version": 2,
            "records": {
                str(valid_deployment.operation_id): valid_deployment.to_dict(),
                str(uuid4()): {"phase": "broken"},
                str(uuid4()): {"ignored": "x" * (MAX_JSON_STRING_LENGTH + 1)},
            },
        }
    )
    deployments = EffectDeploymentRepository(hass)

    deployment_snapshot = await deployments.async_load()
    assert deployment_snapshot.records == (valid_deployment,)
    assert deployment_snapshot.version == 3

    valid_device = ObservedDeviceState(
        config_entry_id="entry-a",
        mode="diy",
        observed_at="2026-08-11T00:00:00Z",
    )
    device_store = Store[dict[str, Any]](
        hass,
        DEVICE_CACHE_STORE_VERSION,
        DEVICE_CACHE_STORE_KEY,
        private=True,
        atomic_writes=True,
        minor_version=DEVICE_CACHE_STORE_MINOR_VERSION,
    )
    await device_store.async_save(
        {
            "devices": {
                valid_device.config_entry_id: valid_device.to_dict(),
                "broken": {"mode": "diy"},
                "oversized": {"ignored": "x" * (MAX_JSON_STRING_LENGTH + 1)},
            }
        }
    )
    cache = EffectDeviceCache(hass)

    assert await cache.async_load() == (valid_device,)

    valid_user = EffectUserState("user-a", navigation={"section": "scenes"})
    user_store = Store[dict[str, Any]](
        hass,
        USER_STATE_STORE_VERSION,
        USER_STATE_STORE_KEY,
        private=True,
        atomic_writes=True,
        minor_version=USER_STATE_STORE_MINOR_VERSION,
    )
    await user_store.async_save(
        {
            "users": {
                valid_user.owner_id: valid_user.to_dict(),
                "broken": {"owner_id": ""},
                "oversized": {"ignored": "x" * (MAX_JSON_STRING_LENGTH + 1)},
            }
        }
    )
    user_state = EffectUserStateRepository(hass)

    assert await user_state.async_load() == (valid_user,)


@pytest.mark.parametrize(
    ("repository_type", "version", "key", "minor_version", "data"),
    [
        (
            EffectDeploymentRepository,
            DEPLOYMENT_STORE_VERSION,
            DEPLOYMENT_STORE_KEY,
            DEPLOYMENT_STORE_MINOR_VERSION,
            {"version": 0, "records": {}},
        ),
        (
            EffectDeviceCache,
            DEVICE_CACHE_STORE_VERSION,
            DEVICE_CACHE_STORE_KEY,
            DEVICE_CACHE_STORE_MINOR_VERSION,
            {"devices": {}},
        ),
        (
            EffectUserStateRepository,
            USER_STATE_STORE_VERSION,
            USER_STATE_STORE_KEY,
            USER_STATE_STORE_MINOR_VERSION,
            {"users": {}},
        ),
    ],
)
async def test_optional_stores_refuse_newer_minor_versions(
    hass: HomeAssistant,
    repository_type: type[Any],
    version: int,
    key: str,
    minor_version: int,
    data: dict[str, Any],
) -> None:
    store = Store[dict[str, Any]](
        hass,
        version,
        key,
        private=True,
        atomic_writes=True,
        minor_version=minor_version + 1,
    )
    await store.async_save(data)

    with pytest.raises(EffectStorageError, match="cannot migrate"):
        await repository_type(hass).async_load()


async def test_deployment_history_discards_oldest_terminal_record(
    hass: HomeAssistant,
) -> None:
    records: dict[str, Any] = {}
    for index in range(MAX_DEPLOYMENT_RECORDS):
        record = replace(
            _deployment(DeploymentPhase.CONFIRMED),
            updated_at=f"2026-08-11T{index // 60:02d}:{index % 60:02d}:00Z",
        )
        records[str(record.operation_id)] = record.to_dict()
    oldest_id = next(iter(records))
    store = Store[dict[str, Any]](
        hass,
        DEPLOYMENT_STORE_VERSION,
        DEPLOYMENT_STORE_KEY,
        private=True,
        atomic_writes=True,
        minor_version=DEPLOYMENT_STORE_MINOR_VERSION,
    )
    await store.async_save({"version": MAX_DEPLOYMENT_RECORDS, "records": records})
    repository = EffectDeploymentRepository(hass)
    snapshot = await repository.async_load()
    cached_records = {record.operation_id: record for record in snapshot.records}
    target = snapshot.records[-1]
    replacement = replace(
        target,
        phase=DeploymentPhase.APPLIED,
        updated_at="2026-08-11T23:59:59Z",
    )
    replaced = await repository.async_put(
        replacement,
        expected_version=snapshot.version,
    )
    assert all(
        repository.get(record.operation_id) is record
        for record in replaced.records
        if record.operation_id != replacement.operation_id
    )
    assert repository.get(target.operation_id) == replacement

    next_record = replace(
        _deployment(DeploymentPhase.PENDING),
        updated_at="2026-08-12T00:00:00Z",
    )
    updated = await repository.async_put(
        next_record,
        expected_version=replaced.version,
    )

    assert len(updated.records) == MAX_DEPLOYMENT_RECORDS
    assert all(str(record.operation_id) != oldest_id for record in updated.records)
    assert repository.get(next_record.operation_id) == next_record
    assert all(
        repository.get(operation_id) is record
        for operation_id, record in cached_records.items()
        if str(operation_id) != oldest_id and operation_id != target.operation_id
    )
    assert snapshot.records[-1] is target


async def test_deployment_record_tokens_reject_stale_progress_without_conflicting_with_other_devices():
    repository = EffectDeploymentRepository(InMemoryVersionedDocumentStore())
    await repository.async_load()
    initial = _deployment(DeploymentPhase.UPLOADING)
    await repository.async_put(initial, expected_version=0)
    other = replace(_deployment(DeploymentPhase.CONFIRMED), config_entry_id="entry-b")
    await repository.async_put(other, expected_version=1)
    next_record = replace(initial, progress_current=1, progress_total=2)
    await repository.async_put(next_record, expected_version=None, expected_record=initial, durable=False)
    before = repository.snapshot()
    with pytest.raises(EffectVersionConflictError):
        await repository.async_put(
            replace(initial, phase=DeploymentPhase.FAILED), expected_version=None, expected_record=initial
        )
    assert repository.snapshot() is before
    assert repository.get(other.operation_id) == other
    assert repository.get(initial.operation_id) == next_record


async def test_incremental_updates_keep_exact_full_document_metrics() -> None:
    records = {}
    for index in range(MAX_DEPLOYMENT_RECORDS):
        record = replace(
            _deployment(DeploymentPhase.CONFIRMED),
            updated_at=f"2026-08-11T{index // 60:02d}:{index % 60:02d}:00Z",
        )
        records[str(record.operation_id)] = record.to_dict()
    store = InMemoryVersionedDocumentStore({"version": 9, "records": records})
    repository = EffectDeploymentRepository(store)
    loaded = await repository.async_load()
    replacement = replace(
        loaded.records[0],
        phase=DeploymentPhase.APPLIED,
        selector_label="Vídeo \u20ac",
        updated_at="2026-08-12T00:00:00Z",
    )
    replaced = await repository.async_put(replacement, expected_version=loaded.version)
    assert store.data is not None
    metrics = validate_json_document_metrics(
        store.data,
        "deployment store",
        maximum_bytes=MAX_DEPLOYMENT_STORE_BYTES,
        error_type=EffectStorageError,
        maximum_nodes=MAX_STORE_JSON_NODES,
    )
    assert repository._encoded_size == metrics.encoded_size
    assert repository._encoded_nodes == metrics.node_count

    inserted = await repository.async_put(
        _deployment(DeploymentPhase.PENDING),
        expected_version=replaced.version,
    )
    assert store.data is not None
    metrics = validate_json_document_metrics(
        store.data,
        "deployment store",
        maximum_bytes=MAX_DEPLOYMENT_STORE_BYTES,
        error_type=EffectStorageError,
        maximum_nodes=MAX_STORE_JSON_NODES,
    )
    assert repository._encoded_size == metrics.encoded_size
    assert repository._encoded_nodes == metrics.node_count
    assert len(inserted.records) == MAX_DEPLOYMENT_RECORDS


@pytest.mark.parametrize("limit_kind", ["bytes", "nodes"])
@pytest.mark.parametrize("allowed", [False, True])
async def test_incremental_update_preserves_full_document_limits(
    monkeypatch,
    limit_kind: str,
    allowed: bool,
) -> None:
    from custom_components.ha_govee_led_ble import effect_deployments

    initial = _deployment(DeploymentPhase.CONFIRMED)
    store = InMemoryVersionedDocumentStore({"version": 9, "records": {str(initial.operation_id): initial.to_dict()}})
    repository = EffectDeploymentRepository(store)
    loaded = await repository.async_load()
    replacement = replace(
        loaded.records[0],
        phase=DeploymentPhase.APPLIED,
        selector_label="Vídeo \u20ac",
        prior_state=PriorControlState(
            mode="video",
            is_on=True,
            brightness_pct=60,
            rgb_color=(1, 2, 3),
            segment_colors=((1, 2, 3),) * 2,
            segment_brightness=(20, 80),
        ),
    )
    candidate = {
        "version": 10,
        "records": {str(replacement.operation_id): replacement.to_dict()},
    }
    metrics = validate_json_document_metrics(
        candidate,
        "deployment store",
        maximum_bytes=MAX_DEPLOYMENT_STORE_BYTES,
        error_type=EffectStorageError,
        maximum_nodes=MAX_STORE_JSON_NODES,
    )
    if limit_kind == "bytes":
        monkeypatch.setattr(
            effect_deployments,
            "MAX_DEPLOYMENT_STORE_BYTES",
            metrics.encoded_size - int(not allowed),
        )
    else:
        monkeypatch.setattr(
            effect_deployments,
            "MAX_STORE_JSON_NODES",
            metrics.node_count - int(not allowed),
        )

    if allowed:
        updated = await repository.async_put(replacement, expected_version=loaded.version)
        assert updated.records == (replacement,)
        assert store.save_count == 1
        assert repository._encoded_size == metrics.encoded_size
        assert repository._encoded_nodes == metrics.node_count
    else:
        with pytest.raises(EffectStorageError, match="must not exceed"):
            await repository.async_put(replacement, expected_version=loaded.version)
        assert repository.snapshot() is loaded
        assert store.save_count == 0


async def test_deployment_snapshot_and_lookup_cache_follow_document_mutations() -> None:
    import copy
    from unittest.mock import patch

    item = _item()
    prior_state = PriorControlState(
        mode="video",
        is_on=True,
        brightness_pct=65,
        rgb_color=(10, 20, 30),
        music_model="H617A",
        music_mode="rhythm",
        music_parameters={"sensitivity": 50},
        video_mode="movie",
        video_parameters={"picture_preset": "vivid"},
    )
    initial = replace(
        _deployment(DeploymentPhase.CONFIRMED),
        item_id=item.id,
        item_version=item.version,
        prior_state=prior_state,
    )
    store = InMemoryVersionedDocumentStore({"version": 1, "records": {str(initial.operation_id): initial.to_dict()}})
    repository = EffectDeploymentRepository(store)
    loaded = await repository.async_load()
    assert copy.deepcopy(loaded) == loaded
    cached_prior = repository.get(initial.operation_id).prior_state
    assert cached_prior is not None and cached_prior.video_parameters is not None
    with pytest.raises(TypeError):
        cached_prior.video_parameters["picture_preset"] = "other"  # type: ignore[index]
    cached_initial = repository.get(initial.operation_id)

    assert repository.snapshot() is loaded
    assert cached_initial == initial
    assert (await repository.async_detach_item(uuid4())).operation_ids == ()
    assert await repository.async_delete_device("other-entry") is loaded
    await repository.async_reconcile_library_hashes((item,))

    second = replace(_deployment(DeploymentPhase.APPLIED), config_entry_id="entry-b")
    with patch.object(store, "async_save", side_effect=OSError("save failed")), pytest.raises(OSError):
        await repository.async_put(second, expected_version=loaded.version, durable=True)
    assert repository.snapshot() is loaded
    assert repository.get_optional(second.operation_id) is None
    assert repository.get(initial.operation_id) is cached_initial

    after_put = await repository.async_put(second, expected_version=loaded.version, durable=False)
    assert repository.snapshot() is after_put
    assert repository.get(second.operation_id) == second
    assert repository.get(initial.operation_id) is cached_initial

    detachment = await repository.async_detach_item(item.id)
    assert detachment.operation_ids == (initial.operation_id,)
    assert repository.get(initial.operation_id).source_kind == "deleted_effect"

    reattached = await repository.async_reattach_item(detachment, item_id=item.id, item_version=item.version)
    assert repository.snapshot() is reattached
    assert repository.get(initial.operation_id).source_kind == "saved_effect"

    updated_item = replace(item, content=SingleEffect(0, 0, 75, ((0, 255, 0),)), content_hash="")
    stale = replace(repository.get(initial.operation_id), source_content_hash="0" * 64)
    await repository.async_put(stale, expected_version=reattached.version)
    await repository.async_reconcile_library_hashes((updated_item,))
    assert repository.get(initial.operation_id).source_content_hash == updated_item.content_hash

    after_delete = await repository.async_delete_device("entry-a")
    assert repository.snapshot() is after_delete
    assert repository.get_optional(initial.operation_id) is None
    assert repository.get(second.operation_id) == second


async def test_transient_progress_reuses_validated_records_and_persists_latest_snapshot() -> None:
    store = InMemoryVersionedDocumentStore()
    repository = EffectDeploymentRepository(store)
    await repository.async_load()
    active = replace(_deployment(DeploymentPhase.UPLOADING), progress_total=10)
    other = _deployment(DeploymentPhase.CONFIRMED)
    await repository.async_put(active, expected_version=0)
    initial = await repository.async_put(other, expected_version=1)
    cached_other = repository.get(other.operation_id)
    for progress in range(1, 11):
        current = replace(active, progress_current=progress)
        snapshot = await repository.async_put(current, expected_version=progress + 1, durable=False)
        assert repository.get(other.operation_id) is cached_other
        assert repository.get(active.operation_id) == current
    assert initial.records[0].progress_current == 0
    assert snapshot.version == 12 and store.save_count == 2
    final = replace(
        repository.get(active.operation_id),
        phase=DeploymentPhase.ACTIVATING,
    )
    durable = await repository.async_put(
        final,
        expected_version=snapshot.version,
        expected_record=repository.get(active.operation_id),
    )
    assert durable.version == 13 and store.save_count == 3
    await store.async_fire_delayed_save()
    assert store.data is not None
    assert store.data["records"][str(active.operation_id)]["progress_current"] == 10
    assert store.data["records"][str(active.operation_id)]["phase"] == DeploymentPhase.ACTIVATING
    assert store.data["version"] == durable.version


@pytest.mark.parametrize("extra_byte", [False, True])
async def test_transient_progress_preserves_document_byte_limit_at_version_digit_boundary(monkeypatch, extra_byte):
    import json

    record = replace(_deployment(DeploymentPhase.CONFIRMED), progress_total=10)
    data = {"version": 9, "records": {str(record.operation_id): record.to_dict()}}
    repository = EffectDeploymentRepository(InMemoryVersionedDocumentStore(data))
    initial = await repository.async_load()
    size = len(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode())
    monkeypatch.setattr(
        "custom_components.ha_govee_led_ble.effect_deployments.MAX_DEPLOYMENT_STORE_BYTES", size + int(extra_byte)
    )
    updated = replace(record, progress_current=1)
    if extra_byte:
        assert (await repository.async_put(updated, expected_version=9, durable=False)).version == 10
    else:
        with pytest.raises(EffectStorageError, match="bytes"):
            await repository.async_put(updated, expected_version=9, durable=False)
        assert repository.snapshot() is initial


async def test_device_default_repositories_cache_lookups_across_mutations(monkeypatch) -> None:
    import copy
    from unittest.mock import patch

    from custom_components.ha_govee_led_ble.const import MODEL_PROFILES
    from custom_components.ha_govee_led_ble.effect_domain import MusicProfile
    from custom_components.ha_govee_led_ble.effect_scene_defaults import (
        NativeSceneDefault,
        NativeSceneDefaultRepository,
    )
    from custom_components.ha_govee_led_ble.effect_template_defaults import (
        CatalogueTemplateDefault,
        CatalogueTemplateDefaultRepository,
    )

    templates = CatalogueTemplateDefaultRepository(InMemoryVersionedDocumentStore())
    scenes = NativeSceneDefaultRepository(InMemoryVersionedDocumentStore())
    await templates.async_load()
    await scenes.async_load()

    template_value = CatalogueTemplateDefault(
        config_entry_id="entry-a",
        model="H617A",
        template_id="template:music:rhythm",
        updated_at="2026-08-11T00:00:00Z",
        content=MusicProfile("H617A", "rhythm", 60),
    )
    other_template = replace(template_value, config_entry_id="entry-b")
    scene_value = NativeSceneDefault(
        config_entry_id="entry-a",
        scene_id=1,
        effect_id=2,
        updated_at="2026-08-11T00:00:00Z",
        canonical_body=b"\x01\x02",
    )
    await templates.async_set(template_value)
    await templates.async_set(other_template)
    await scenes.async_set(scene_value)
    assert templates.get("entry-a", "template:music:rhythm") == template_value
    assert scenes.get("entry-a", 1, 2) == scene_value
    assert copy.deepcopy(template_value) == template_value
    cached_music = templates.get("entry-a", "template:music:rhythm")
    assert cached_music is not None and isinstance(cached_music.content, MusicProfile)
    with pytest.raises(TypeError):
        cached_music.content.parameters["bad"] = 1  # type: ignore[index]

    with (
        patch.object(CatalogueTemplateDefault, "from_dict", wraps=CatalogueTemplateDefault.from_dict) as parse_template,
        patch.object(NativeSceneDefault, "from_dict", wraps=NativeSceneDefault.from_dict) as parse_scene,
    ):
        for _ in range(5):
            assert templates.get("entry-a", "template:music:rhythm") == template_value
            assert templates.get("entry-a", "template:music:missing") is None
            assert scenes.get("entry-a", 1, 2) == scene_value
            assert scenes.get("entry-a", 1, 3) is None
        assert parse_template.call_count == 0
        assert parse_scene.call_count == 0

    with patch.object(templates._store, "async_save", side_effect=OSError("disk full")), pytest.raises(OSError):
        await templates.async_delete("entry-a", "template:music:rhythm")
    assert templates.get("entry-a", "template:music:rhythm") == template_value

    replacement = replace(scene_value, scene_id=3, effect_id=4)
    await scenes.async_replace_identities("entry-a", ((1, 2),), replacement)
    assert scenes.get("entry-a", 1, 2) is None
    assert scenes.get("entry-a", 3, 4) == replacement
    await scenes.async_delete("entry-a", 3, 4)
    assert scenes.get("entry-a", 3, 4) is None

    monkeypatch.setitem(MODEL_PROFILES, "H617A", replace(MODEL_PROFILES["H617A"], music_sensitivity_min=80))
    with pytest.raises(EffectStorageError):
        templates.get("entry-a", "template:music:rhythm")
    await templates.async_delete("entry-b", "template:music:rhythm")
    assert templates.get("entry-b", "template:music:rhythm") is None
    await templates.async_delete_device("entry-a")
    assert templates.get("entry-a", "template:music:rhythm") is None
