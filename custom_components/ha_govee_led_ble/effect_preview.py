"""Ephemeral latest-only Effect Studio device previews."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Callable, Mapping, Set
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from enum import StrEnum
from hashlib import sha256
from typing import Any
from uuid import uuid4

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import Event, HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .ble_connection import CONNECTION_SETUP_TIMEOUT
from .const import DOMAIN, ModelProfile, ReadDomain, same_control_profile
from .control_arbiter import ControlIntent, PreviewAdmission, async_control_intent
from .coordinator_base import EffectRecoveryOutcome, RetainedSceneBody, async_prepare_effect_profile
from .coordinator_modes import ModeTransitionPurpose
from .coordinator_refresh import (
    RefreshRequest,
    blank_screen_policy_expectations,
    blank_screen_policy_fields,
    blank_screen_policy_from_state,
)
from .coordinator_status import ParsedMode
from .effect_active_workspace import ActiveEffectWorkspace, ActiveEffectWorkspaceRepository
from .effect_catalogue import requires_diy_destination_consent, validate_catalogue_template_identity
from .effect_compiler import (
    DIY_ACK_EVIDENCE,
    CompiledApplication,
    CompiledEffect,
    CompiledVideoProfile,
    bind_compiled_geometry,
    compile_application,
    require_native_scenes,
    validate_compiled_geometry,
)
from .effect_contracts import CapabilityWorkflow, require_effect_route
from .effect_deployments import ObservationConfidence, PriorControlState
from .effect_diagnostics import DiagnosticOutcome, DiagnosticStage, EffectDiagnosticHistory
from .effect_diy_destination import (
    DiyDestinationConsent,
    async_prepare_diy_destination_consent,
    requested_diy_destination,
    validate_diy_destination_consent,
)
from .effect_domain import (
    BuiltinScene,
    JsonValue,
    LayeredScene,
    LibraryItem,
    NativeEffect,
    PaletteScene,
    SourceKind,
    effect_content_hash,
    effect_content_to_dict,
)
from .effect_identity import EffectDeviceCache
from .effect_limits import MAX_PREVIEW_SEQUENCE
from .effect_runtime import (
    EffectRestorationError,
    EffectStateReadError,
    _active_workspace_content,
    active_workspace_matches,
    async_apply_compiled_profile,
    async_preflight_compiled_profile,
    async_prepare_effect_control_state,
    compiled_observation,
    observable_signature_for_compiled,
    resolve_diy_code,
)
from .effect_scene_defaults import NativeSceneDefaultRepository
from .effect_scenes import (
    ResolvedScene,
    async_delete_scene_defaults,
    async_store_scene_default,
    resolve_scene,
    resolve_scene_application_body,
    scene_default_for,
)
from .effect_template_defaults import CatalogueTemplateDefault, CatalogueTemplateDefaultRepository
from .generated_protocol_adapter import build_power
from .govee_encryption import GoveeCryptoError
from .layered_scene import CatalogueRef
from .native_profile_controls import (
    async_require_video_controls,
    async_require_video_saturation_route,
    inline_video_restore_controls,
)
from .native_scenes import build_native_scene_packets, encode_authored_scene_body, resolve_native_scene_body
from .palette_scene_decoder import decode_palette_scene
from .scenes import canonical_scene_key, scene_code_is_ambiguous, scene_selector_code
from .video_applicability import (
    VideoSaturationRoute,
    requested_video_controls,
    require_video_mode,
    validate_video_request,
    video_saturation_route,
)

PREVIEW_VERIFY_DELAY = 0.75
PREVIEW_VERIFY_TIMEOUT = 4.0
PREVIEW_CONNECT_TIMEOUT = 2 * CONNECTION_SETUP_TIMEOUT
PREVIEW_CHANNEL_IDLE_TIMEOUT = 300.0

_LOGGER = logging.getLogger(__name__)

_LIVE_VIDEO_CONTROL_FIELDS = {
    "capture_region": ("video_full_screen",),
    "sound_effects": ("video_sound_effects", "video_sound_effects_softness"),
    "white_balance": (
        "white_balance_scalar",
        "white_balance_flag",
        "white_balance_red",
        "white_balance_blue",
    ),
    "inline_relative_brightness": ("video_parameters",),
    "relative_brightness": (
        "relative_brightness_left",
        "relative_brightness_top",
        "relative_brightness_right",
        "relative_brightness_bottom",
        "relative_brightness_strip_left",
        "relative_brightness_strip_right",
    ),
    "whole_relative_brightness": ("whole_relative_brightness",),
    "video_sensitivity": ("video_sensitivity",),
    "hdmi_input": ("video_hdmi_input",),
    "hdmi_box_light": (
        "hdmi_box_light",
        "hdmi_box_brightness",
        "hdmi_box_automatic",
        "hdmi_box_effect",
    ),
    "color_calibration": ("video_color_calibration",),
    "color_calibration_red": ("video_color_calibration",),
    "blank_screen": ("blank_screen",),
    "black_border": ("black_border",),
    "hdr_contrast": ("hdr_enabled", "hdr_contrast"),
}


def _live_video_recovery_updates(
    previous: PriorControlState,
    fresh: PriorControlState,
    previous_controls: Set[str],
    new_controls: Set[str],
) -> dict[str, Any]:
    updates = {
        field: getattr(fresh, field)
        for control in new_controls
        for field in _LIVE_VIDEO_CONTROL_FIELDS.get(control, ())
    }
    if (
        "color_calibration_red" in new_controls
        and "color_calibration" in previous_controls
        and previous.video_color_calibration is not None
        and fresh.video_color_calibration is not None
    ):
        updates["video_color_calibration"] = (
            *previous.video_color_calibration[:3],
            fresh.video_color_calibration[-1],
        )
    return updates


class PreviewError(ValueError):
    """Base error for preview contract failures."""


class PreviewSessionNotFoundError(PreviewError):
    pass


class PreviewTargetUnavailableError(PreviewError):
    pass


class PreviewOwnershipError(PreviewError):
    pass


class PreviewSequenceError(PreviewError):
    pass


class PreviewShutdownError(RuntimeError):
    pass


class _PreviewSupersededError(RuntimeError):
    pass


class PreviewPhase(StrEnum):
    QUEUED = "queued"
    WRITING = "writing"
    WRITTEN = "written"
    CONFIRMED = "confirmed"
    UNCONFIRMED = "unconfirmed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class PreviewWriteDisposition(StrEnum):
    NOT_STARTED = "not_started"
    MAY_HAVE_STARTED = "may_have_started"
    COMPLETED = "completed"
    UNKNOWN = "unknown"


class PreviewHealthPhase(StrEnum):
    HEALTHY = "healthy"
    CHECKING = "checking"
    DEGRADED = "degraded"


class PreviewCancellationOutcome(StrEnum):
    RESTORED = "restored"
    NOT_WRITTEN = "not_written"
    SUPERSEDED = "superseded"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class PreviewCancellation:
    config_entry_id: str
    outcome: PreviewCancellationOutcome
    error_code: str | None = None
    error_message: str | None = None

    def to_dict(self) -> dict[str, str | None]:
        return {
            "config_entry_id": self.config_entry_id,
            "outcome": self.outcome.value,
            "error_code": self.error_code,
            "error_message": self.error_message,
        }


@dataclass(frozen=True, slots=True)
class PreviewStatus:
    session_id: str
    config_entry_id: str
    revision: int
    sequence: int
    phase: PreviewPhase
    content_kind: str
    confidence: ObservationConfidence
    error_code: str | None
    error_message: str | None = None
    write_disposition: PreviewWriteDisposition = PreviewWriteDisposition.UNKNOWN
    persist_default: bool = False
    scene_id: int | None = None
    effect_id: int | None = None
    default_action: str | None = None
    storage_only: bool = False

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "session_id": self.session_id,
            "config_entry_id": self.config_entry_id,
            "revision": self.revision,
            "sequence": self.sequence,
            "phase": self.phase.value,
            "content_kind": self.content_kind,
            "confidence": self.confidence.value,
            "error_code": self.error_code,
            "error_message": self.error_message,
            "write_disposition": self.write_disposition.value,
            "persist_default": self.persist_default,
            "scene_id": self.scene_id,
            "effect_id": self.effect_id,
            "default_action": self.default_action,
            "storage_only": self.storage_only,
        }


@dataclass(frozen=True, slots=True)
class PreviewHealthStatus:
    config_entry_id: str
    revision: int
    phase: PreviewHealthPhase
    incident_id: str | None
    error_code: str | None
    error_message: str | None
    write_disposition: PreviewWriteDisposition
    checked_at: str

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "config_entry_id": self.config_entry_id,
            "revision": self.revision,
            "phase": self.phase.value,
            "incident_id": self.incident_id,
            "error_code": self.error_code,
            "error_message": self.error_message,
            "write_disposition": self.write_disposition.value,
            "checked_at": self.checked_at,
        }


@dataclass(frozen=True, slots=True)
class PreviewAcceptance:
    accepted: bool
    session_id: str
    config_entry_id: str
    sequence: int
    reason: str | None = None

    def to_dict(self) -> dict[str, str | int | bool | None]:
        return {
            "accepted": self.accepted,
            "session_id": self.session_id,
            "config_entry_id": self.config_entry_id,
            "sequence": self.sequence,
            "reason": self.reason,
        }


@dataclass(slots=True)
class _PreparationAuthority:
    foreground_generation: int
    session_cancellation_generation: int
    device_cancellation_generation: int


@dataclass(slots=True)
class _PreviewSession:
    owner: object
    listeners: dict[object, Callable[[PreviewStatus], None]] = field(default_factory=dict)
    last_sequence: int = 0
    cancellation_generation: int = 0
    device_cancellation_generations: dict[str, int] = field(default_factory=dict)
    expiry_handle: asyncio.TimerHandle | None = None
    latest_status: PreviewStatus | None = None
    latest_sequence_statuses: dict[tuple[str, int], PreviewStatus] = field(default_factory=dict)
    latest_storage_statuses: dict[str, PreviewStatus] = field(default_factory=dict)
    last_request_key: tuple[str, str, bool] | None = None
    cancelled_sequences: dict[tuple[str, int], str] = field(default_factory=dict)
    preparation_authorities: dict[tuple[str, int], _PreparationAuthority] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class _PreviewRequest:
    session_id: str
    config_entry_id: str
    sequence: int
    updated_at: str
    fingerprint: str
    generation: int
    correlation_id: str
    persist_default: bool
    content_kind: str
    session_cancellation_generation: int = 0
    device_cancellation_generation: int = 0
    item: LibraryItem | None = None
    diy_code: int | None = None
    destination_consent: DiyDestinationConsent | None = None
    scene: ResolvedScene | None = None
    speed_index: int | None = None
    canonical_body: bytes | None = None
    authored_palette: bool = False
    default_action: str | None = None
    admission: PreviewAdmission | None = None
    compiled: CompiledApplication | None = None
    control_guard: Callable[[], None] | None = None
    default_guard: Callable[[], None] | None = None
    prepared_video: list[Any] = field(default_factory=list)
    recovery_revision_baseline: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class _HealthTarget:
    expectations: Mapping[str, Any]
    confirmed_confidence: ObservationConfidence


@dataclass(frozen=True, slots=True)
class _PreviewRecovery:
    session_id: str
    state: PriorControlState
    profile: ModelProfile
    profile_generation: int
    planned_release_generation: int
    recovery_invalidation_generation: int
    subscription: object | None
    workspace: ActiveEffectWorkspace | None
    retained_scene_body: RetainedSceneBody | None = None


@dataclass(slots=True)
class _DeviceWorker:
    pending: _PreviewRequest | None = None
    active: _PreviewRequest | None = None
    task: asyncio.Task[None] | None = None
    verification_task: asyncio.Task[None] | None = None
    verification_request: _PreviewRequest | None = None
    cancelled_generations: set[int] = field(default_factory=set)
    verification_tasks: set[asyncio.Task[None]] = field(default_factory=set)
    cancelled_verifications: set[int] = field(default_factory=set)
    latest_accepted_generation: int = 0
    recovery: _PreviewRecovery | None = None
    recovery_write_started: bool = False
    recovery_superseded: bool = False
    finalizing: bool = False
    finalization_task: asyncio.Task[PreviewCancellation] | None = None
    closing: bool = False
    recovery_connection_lease: tuple[Any, object] | None = None

    @property
    def tasks(self) -> tuple[asyncio.Task[Any], ...]:
        return tuple(
            task
            for task in (
                self.task,
                self.verification_task,
                *self.verification_tasks,
                self.finalization_task,
            )
            if task is not None
        )

    def track_verification(self, task: asyncio.Task[None]) -> None:
        if task in self.verification_tasks:
            return
        self.verification_tasks.add(task)
        task.add_done_callback(self.verification_tasks.discard)

    def cancel_verification(self) -> None:
        task = self.verification_task
        if task is None:
            return
        self.track_verification(task)
        if self.verification_request is not None:
            generation = self.verification_request.generation
            self.cancelled_verifications.add(generation)
            task.add_done_callback(lambda _: self.cancelled_verifications.discard(generation))
        task.cancel()
        self.verification_task = None
        self.verification_request = None


class _PreviewWriter:
    def __init__(
        self,
        manager: EffectPreviewManager,
        request: _PreviewRequest,
        coordinator: Any,
        health_target: _HealthTarget | None,
    ) -> None:
        self._manager = manager
        self._request = request
        self._coordinator = coordinator
        self._health_target = health_target
        self.started = False
        self.completed = False

    async def begin(self) -> None:
        if self._request.control_guard is not None:
            self._request.control_guard()
        if not self.started:
            await self._manager._async_begin_transmission(self._request, self._health_target)
            self.started = True

    async def __call__(
        self,
        packet: bytes,
        *,
        write_guard: Callable[[], None] | None = None,
        state_values: Mapping[str, Any] | None = None,
        expected_values: Mapping[str, Any] | None = None,
        on_write: Callable[[], None] | None = None,
        arm_packet_expectations: bool = True,
    ) -> None:
        if self._request.control_guard is not None:
            self._request.control_guard()
        await self.begin()
        if self._manager._stopping or self._manager._hass.is_stopping:
            raise PreviewShutdownError("Home Assistant is stopping")
        if (
            isinstance(self._request.compiled, CompiledVideoProfile)
            or write_guard is not None
            or state_values is not None
            or expected_values is not None
            or on_write is not None
        ):

            def check() -> None:
                if isinstance(self._request.compiled, CompiledVideoProfile):
                    validate_video_request(self._coordinator, _required_item(self._request).content)
                if write_guard is not None:
                    write_guard()

            await self._coordinator.async_preview_write(
                packet,
                before_write=check,
                state_values=state_values,
                expected_values=expected_values,
                arm_packet_expectations=arm_packet_expectations,
                **({"on_write": on_write} if on_write is not None else {}),
            )
        else:
            await self._coordinator.async_preview_write(packet)


class EffectPreviewManager:
    """Own connection-bound sessions and one latest-only worker per device."""

    def __init__(
        self,
        hass: HomeAssistant,
        device_cache: EffectDeviceCache,
        scene_defaults: NativeSceneDefaultRepository,
        template_defaults: CatalogueTemplateDefaultRepository,
        diagnostics: EffectDiagnosticHistory,
        *,
        active_workspaces: ActiveEffectWorkspaceRepository | None = None,
        verify_delay: float = PREVIEW_VERIFY_DELAY,
        verify_timeout: float = PREVIEW_VERIFY_TIMEOUT,
        connect_timeout: float = PREVIEW_CONNECT_TIMEOUT,
        channel_idle_timeout: float = PREVIEW_CHANNEL_IDLE_TIMEOUT,
    ) -> None:
        self._hass = hass
        self._device_cache = device_cache
        self._active_workspaces = active_workspaces
        self._scene_defaults = scene_defaults
        self._template_defaults = template_defaults
        self._diagnostics = diagnostics
        self._verify_delay = verify_delay
        self._verify_timeout = verify_timeout
        self._connect_timeout = connect_timeout
        self._channel_idle_timeout = channel_idle_timeout
        self._sessions: dict[str, _PreviewSession] = {}
        self._expired_sessions: dict[str, _PreviewSession] = {}
        self._devices: dict[str, _DeviceWorker] = {}
        self._device_status: dict[str, PreviewStatus] = {}
        self._health: dict[str, PreviewHealthStatus] = {}
        self._health_targets: dict[str, _HealthTarget] = {}
        self._health_listeners: dict[object, Callable[[PreviewHealthStatus], None]] = {}
        self._health_revision = 0
        self._blocked_devices: set[str] = set()
        self._generation = 0
        self._status_revision = 0
        self._lock = asyncio.Lock()
        self._stopping = False
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, self._async_handle_hass_stop)

    def open_session(
        self,
        *,
        owner: object,
    ) -> str:
        """Create a channel for direct manager callers and tests."""
        if self._stopping or self._hass.is_stopping:
            raise PreviewShutdownError("Home Assistant is stopping")
        session_id = str(uuid4())
        session = _PreviewSession(_owner_key(owner))
        self._sessions[session_id] = session
        self._schedule_session_expiry(session_id, session)
        return session_id

    def ensure_session(self, session_id: str, owner: object) -> _PreviewSession:
        """Create or attach a same-owner preview channel."""
        if self._stopping or self._hass.is_stopping:
            raise PreviewShutdownError("Home Assistant is stopping")
        owner_key = _owner_key(owner)
        session = self._sessions.get(session_id)
        if session is None:
            expired = self._expired_sessions.get(session_id)
            if expired is not None and expired.owner != owner_key:
                raise PreviewOwnershipError("preview channel belongs to another Home Assistant user")
            session = (
                _PreviewSession(owner_key)
                if expired is None
                else replace(
                    expired,
                    listeners={},
                    expiry_handle=None,
                    device_cancellation_generations=dict(expired.device_cancellation_generations),
                    latest_sequence_statuses=dict(expired.latest_sequence_statuses),
                    latest_storage_statuses=dict(expired.latest_storage_statuses),
                    cancelled_sequences=dict(expired.cancelled_sequences),
                    preparation_authorities=dict(expired.preparation_authorities),
                )
            )
            self._sessions[session_id] = session
            self._expired_sessions.pop(session_id, None)
        elif session.owner != owner_key:
            raise PreviewOwnershipError("preview channel belongs to another Home Assistant user")
        self._cancel_session_expiry(session)
        if not session.listeners:
            self._schedule_session_expiry(session_id, session)
        return session

    def subscribe(
        self,
        *,
        session_id: str,
        owner: object,
        subscription_id: object,
        listener: Callable[[PreviewStatus], None],
    ) -> Callable[[], None]:
        session = self.ensure_session(session_id, owner)
        self._cancel_session_expiry(session)
        session.listeners[subscription_id] = listener

        def unsubscribe() -> None:
            current = self._sessions.get(session_id)
            if (
                current is not None
                and current.owner == _owner_key(owner)
                and current.listeners.get(subscription_id) is listener
            ):
                current.listeners.pop(subscription_id, None)
                if not current.listeners:
                    self._schedule_session_expiry(session_id, current)

        return unsubscribe

    def subscribe_health(
        self,
        *,
        subscription_id: object,
        listener: Callable[[PreviewHealthStatus], None],
    ) -> Callable[[], None]:
        self._health_listeners[subscription_id] = listener

        def unsubscribe() -> None:
            self._health_listeners.pop(subscription_id, None)

        return unsubscribe

    def health(self, config_entry_id: str) -> PreviewHealthStatus:
        return self._health.get(config_entry_id) or PreviewHealthStatus(
            config_entry_id=config_entry_id,
            revision=0,
            phase=PreviewHealthPhase.HEALTHY,
            incident_id=None,
            error_code=None,
            error_message=None,
            write_disposition=PreviewWriteDisposition.NOT_STARTED,
            checked_at=datetime.now(UTC).isoformat(),
        )

    def require_owner(self, session_id: str, owner: object) -> None:
        session = self._sessions.get(session_id)
        if session is None:
            raise PreviewSessionNotFoundError("preview session was not found")
        if session.owner != _owner_key(owner):
            raise PreviewOwnershipError("preview channel belongs to another Home Assistant user")

    def latest_statuses(self, session_id: str, owner: object) -> tuple[PreviewStatus, ...]:
        self.require_owner(session_id, owner)
        session = self._sessions[session_id]
        statuses = set(self._device_status.values())
        statuses.update(session.latest_storage_statuses.values())
        return tuple(sorted(statuses, key=lambda status: status.revision))

    def _cancel_session_expiry(self, session: _PreviewSession) -> None:
        if session.expiry_handle is not None:
            session.expiry_handle.cancel()
            session.expiry_handle = None

    def _schedule_session_expiry(self, session_id: str, session: _PreviewSession) -> None:
        self._cancel_session_expiry(session)

        def expire() -> None:
            session.expiry_handle = None
            self._hass.async_create_task(
                self._async_expire_session(session_id, session.owner),
                name=f"{DOMAIN} expire preview channel",
            )

        session.expiry_handle = asyncio.get_running_loop().call_later(
            self._channel_idle_timeout,
            expire,
        )

    async def _async_expire_session(self, session_id: str, owner: object) -> None:
        async with self._lock:
            session = self._sessions.get(session_id)
            if session is None or session.owner != owner or session.listeners:
                return
            if any(
                request is not None and request.session_id == session_id
                for worker in self._devices.values()
                for request in (worker.pending, worker.active, worker.verification_request)
            ):
                self._schedule_session_expiry(session_id, session)
                return
        await self.async_close_session(
            session_id,
            owner,
            expected_idle_session=session,
        )
        if self._sessions.get(session_id) is None:
            self._expired_sessions[session_id] = replace(
                session,
                listeners={},
                expiry_handle=None,
                device_cancellation_generations=dict(session.device_cancellation_generations),
                latest_sequence_statuses=dict(session.latest_sequence_statuses),
                latest_storage_statuses=dict(session.latest_storage_statuses),
                cancelled_sequences=dict(session.cancelled_sequences),
                preparation_authorities=dict(session.preparation_authorities),
            )

    async def async_queue_snapshot(
        self,
        *,
        session_id: str,
        owner: object,
        config_entry_id: str,
        sequence: int,
        updated_at: str,
        item: LibraryItem,
        persist_default: bool = False,
        diy_code: int | None = None,
        destination_consent: DiyDestinationConsent | None = None,
        destination_consent_raw: Mapping[str, Any] | None = None,
        control_guard: Callable[[], None] | None = None,
        default_guard: Callable[[], None] | None = None,
    ) -> PreviewAcceptance:
        session = self.ensure_session(session_id, owner)
        if control_guard is not None:
            control_guard()
        if persist_default and default_guard is not None:
            default_guard()
        coordinator = self._loaded_coordinator(config_entry_id)
        session_cancellation_generation = session.cancellation_generation
        device_cancellation_generation = session.device_cancellation_generations.get(config_entry_id, 0)
        preparation_authority = _PreparationAuthority(
            coordinator._control_arbiter.foreground_generation,
            session_cancellation_generation,
            device_cancellation_generation,
        )
        preparation_rejected = self._register_preparation_authority(
            session_id,
            session,
            config_entry_id,
            sequence,
            preparation_authority,
        )
        if preparation_rejected is not None:
            return preparation_rejected
        if destination_consent is not None and destination_consent_raw is not None:
            raise PreviewError("DIY destination consent was supplied twice")
        if destination_consent_raw is not None:
            diy_code = requested_diy_destination(destination_consent_raw, diy_code)
        try:
            if destination_consent_raw is not None:
                destination_consent = await async_prepare_diy_destination_consent(
                    coordinator,
                    config_entry_id,
                    destination_consent_raw,
                )
            profile = await async_prepare_effect_profile(
                coordinator, intent=ControlIntent.PREVIEW, content=item.content
            )
            diy_code = resolve_diy_code(item, diy_code, model=coordinator.model, profile=profile)
            compiled = compile_application(item, coordinator.model, diy_code=diy_code, profile=profile)
            compiled = bind_compiled_geometry(compiled, coordinator)
        except GoveeCryptoError:
            raise
        except ValueError as exc:
            raise PreviewError(str(exc)) from exc
        if isinstance(compiled, CompiledVideoProfile):
            await async_require_video_controls(
                coordinator, requested_video_controls(compiled), intent=ControlIntent.PREVIEW
            )
            require_video_mode(coordinator.profile, coordinator)
        if (
            persist_default
            and item.origin.kind is SourceKind.CATALOGUE_TEMPLATE
            and not isinstance(item.content, PaletteScene | LayeredScene)
        ):
            if item.origin.source_id is None:
                raise PreviewError("catalogue-template preview requires a template ID")
            validate_catalogue_template_identity(
                coordinator.model,
                item.origin.source_id,
                item.content,
                profile=coordinator.profile,
            )
        try:
            validate_diy_destination_consent(
                coordinator,
                compiled,
                destination_consent,
                config_entry_id=config_entry_id,
            )
        except ValueError as exc:
            raise PreviewError(str(exc)) from exc
        fingerprint = _snapshot_fingerprint(coordinator.model, item, diy_code, destination_consent)
        request = _PreviewRequest(
            session_id=session_id,
            config_entry_id=config_entry_id,
            sequence=sequence,
            updated_at=updated_at,
            fingerprint=fingerprint,
            generation=0,
            correlation_id=str(uuid4()),
            persist_default=persist_default,
            content_kind=str(effect_content_to_dict(item.content)["kind"]),
            session_cancellation_generation=session_cancellation_generation,
            device_cancellation_generation=device_cancellation_generation,
            item=item,
            diy_code=diy_code,
            destination_consent=destination_consent,
            compiled=compiled,
            control_guard=control_guard,
            default_guard=default_guard,
            default_action=(
                _snapshot_default_action(item, coordinator.model, profile=coordinator.profile)
                if persist_default
                else None
            ),
        )
        return await self._async_accept(
            owner,
            request,
            preparation_generation=preparation_authority.foreground_generation,
            preparation_authority=preparation_authority,
        )

    async def async_queue_scene(
        self,
        *,
        session_id: str,
        owner: object,
        config_entry_id: str,
        sequence: int,
        updated_at: str,
        scene_id: int,
        effect_id: int,
        speed_index: int | None,
        persist_default: bool = False,
        control_guard: Callable[[], None] | None = None,
        default_guard: Callable[[], None] | None = None,
    ) -> PreviewAcceptance:
        session = self.ensure_session(session_id, owner)
        if control_guard is not None:
            control_guard()
        if persist_default and default_guard is not None:
            default_guard()
        coordinator = self._loaded_coordinator(config_entry_id)
        session_cancellation_generation = session.cancellation_generation
        device_cancellation_generation = session.device_cancellation_generations.get(config_entry_id, 0)
        preparation_authority = _PreparationAuthority(
            coordinator._control_arbiter.foreground_generation,
            session_cancellation_generation,
            device_cancellation_generation,
        )
        preparation_rejected = self._register_preparation_authority(
            session_id,
            session,
            config_entry_id,
            sequence,
            preparation_authority,
        )
        if preparation_rejected is not None:
            return preparation_rejected
        resolved = resolve_scene(coordinator.model, scene_id, effect_id)
        scene_default = scene_default_for(
            self._scene_defaults,
            config_entry_id,
            coordinator.model,
            resolved.key,
            resolved.entry,
        )
        try:
            authored_palette = scene_default is not None and resolved.entry.scene_type == 1
            template = CatalogueRef(coordinator.model, scene_id, effect_id)
            content = (
                decode_palette_scene(
                    template,
                    scene_default.canonical_body,
                    speed_index=scene_default.speed_index,
                )
                if authored_palette and scene_default is not None
                else BuiltinScene(template)
            )
            profile = await async_prepare_effect_profile(
                coordinator,
                intent=ControlIntent.PREVIEW,
                content=content,
            )
            canonical_body, resolved_speed = resolve_scene_application_body(
                resolved.entry,
                scene_default=scene_default,
                speed_index=speed_index,
                profile=profile,
            )
            require_native_scenes(coordinator.model, profile)
            if authored_palette:
                require_effect_route(coordinator.model, CapabilityWorkflow.EDITED_PALETTE_SCENES, profile=profile)
            build_native_scene_packets(
                coordinator.model,
                resolved.entry,
                speed_index=resolved_speed,
                canonical_body=canonical_body or None,
                profile=profile,
                authored_palette=authored_palette,
            )
        except ValueError as exc:
            raise PreviewError(str(exc)) from exc
        request = _PreviewRequest(
            session_id=session_id,
            config_entry_id=config_entry_id,
            sequence=sequence,
            updated_at=updated_at,
            fingerprint=(
                f"scene:{coordinator.model}:{scene_id}:{effect_id}:{resolved_speed}:"
                f"{authored_palette}:{sha256(canonical_body).hexdigest()}"
            ),
            generation=0,
            correlation_id=str(uuid4()),
            persist_default=persist_default,
            content_kind="scene_palette" if authored_palette else "scene_builtin",
            session_cancellation_generation=session_cancellation_generation,
            device_cancellation_generation=device_cancellation_generation,
            scene=resolved,
            speed_index=resolved_speed,
            canonical_body=canonical_body or None,
            authored_palette=authored_palette,
            default_action=(
                _scene_default_action(
                    coordinator.model,
                    resolved.entry,
                    canonical_body,
                    resolved_speed,
                )
                if persist_default
                else None
            ),
            control_guard=control_guard,
            default_guard=default_guard,
        )
        return await self._async_accept(
            owner,
            request,
            preparation_generation=preparation_authority.foreground_generation,
            preparation_authority=preparation_authority,
        )

    async def _async_accept(
        self,
        owner: object,
        request: _PreviewRequest,
        *,
        preparation_generation: int | None = None,
        preparation_authority: _PreparationAuthority | None = None,
    ) -> PreviewAcceptance:
        if not 1 <= request.sequence <= MAX_PREVIEW_SEQUENCE:
            raise PreviewSequenceError(f"preview sequence must be from 1 to {MAX_PREVIEW_SEQUENCE}")
        superseded: _PreviewRequest | None = None
        async with self._lock:
            session = self._session_owner_locked(request.session_id, owner)
            cancelled_reason = session.cancelled_sequences.get((request.config_entry_id, request.sequence))
            if cancelled_reason is not None:
                return PreviewAcceptance(
                    False,
                    request.session_id,
                    request.config_entry_id,
                    request.sequence,
                    reason=cancelled_reason,
                )
            if (
                request.session_cancellation_generation != session.cancellation_generation
                or request.device_cancellation_generation
                != session.device_cancellation_generations.get(request.config_entry_id, 0)
            ):
                raise PreviewError("Preview was cancelled during connection preparation")
            if (
                preparation_generation is not None
                and preparation_authority is None
                and preparation_generation
                != self._loaded_coordinator(request.config_entry_id)._control_arbiter.foreground_generation
                or preparation_authority is not None
                and (
                    preparation_authority.foreground_generation
                    != self._loaded_coordinator(request.config_entry_id)._control_arbiter.foreground_generation
                    or preparation_authority.session_cancellation_generation != session.cancellation_generation
                    or preparation_authority.device_cancellation_generation
                    != session.device_cancellation_generations.get(
                        request.config_entry_id,
                        0,
                    )
                )
            ):
                session.cancelled_sequences[(request.config_entry_id, request.sequence)] = "superseded_by_foreground"
                raise PreviewError("Preview was superseded during connection preparation")
            if self._stopping or self._hass.is_stopping:
                raise PreviewShutdownError("Home Assistant is stopping")
            if request.config_entry_id in self._blocked_devices:
                raise PreviewTargetUnavailableError("target config entry is unloading")
            existing_worker = self._devices.get(request.config_entry_id)
            if existing_worker is not None:
                if existing_worker.finalizing:
                    raise PreviewError("Live cancellation is still restoring the light")
            request_key = _preview_request_key(request)
            if request.sequence == session.last_sequence:
                if session.last_request_key != request_key:
                    raise PreviewSequenceError("preview sequence cannot identify different desired states")
                worker = self._devices.get(request.config_entry_id)
                recovery = None if worker is None else worker.recovery
                latest_device_status = self._device_status.get(request.config_entry_id)
                latest_request = (
                    next(
                        (
                            candidate
                            for candidate in (
                                None if worker is None else worker.pending,
                                None if worker is None else worker.active,
                                None if worker is None else worker.verification_request,
                            )
                            if candidate is not None and candidate.generation == worker.latest_accepted_generation
                        ),
                        None,
                    )
                    if worker is not None
                    else None
                )
                if (
                    latest_device_status is not None
                    and latest_device_status.session_id != request.session_id
                    or recovery is not None
                    and recovery.session_id != request.session_id
                    or latest_request is not None
                    and latest_request.session_id != request.session_id
                ):
                    return PreviewAcceptance(
                        False,
                        request.session_id,
                        request.config_entry_id,
                        request.sequence,
                        reason="superseded_by_newer_session",
                    )
                latest = session.latest_sequence_statuses.get((request.config_entry_id, request.sequence))
                if (
                    latest is not None
                    and latest.sequence == request.sequence
                    and latest.phase is PreviewPhase.CANCELLED
                ):
                    return PreviewAcceptance(
                        False,
                        request.session_id,
                        request.config_entry_id,
                        request.sequence,
                        reason=latest.error_code or "preview_cancelled",
                    )
                if (
                    latest is not None
                    and latest.sequence == request.sequence
                    and latest.phase
                    in {
                        PreviewPhase.UNCONFIRMED,
                        PreviewPhase.WRITTEN,
                        PreviewPhase.CONFIRMED,
                    }
                ):
                    return PreviewAcceptance(True, request.session_id, request.config_entry_id, request.sequence)
                if (
                    latest is None
                    or latest.sequence != request.sequence
                    or latest.phase in {PreviewPhase.QUEUED, PreviewPhase.WRITING}
                ) and self._sequence_is_live_locked(request.session_id, request.sequence):
                    return PreviewAcceptance(True, request.session_id, request.config_entry_id, request.sequence)
            if request.sequence < session.last_sequence:
                raise PreviewSequenceError("preview sequence must increase within the session")
            worker = self._devices.setdefault(request.config_entry_id, _DeviceWorker())
            self._generation += 1
            coordinator = self._loaded_coordinator(request.config_entry_id)
            admit_preview = getattr(coordinator, "admit_preview", None)
            request = replace(
                request,
                generation=self._generation,
                admission=admit_preview() if admit_preview is not None else None,
            )
            if worker.recovery is not None and worker.recovery.session_id != request.session_id:
                worker.recovery = replace(
                    worker.recovery,
                    session_id=request.session_id,
                )
            session.last_sequence = request.sequence
            session.last_request_key = request_key
            superseded = worker.pending
            worker.pending = request
            worker.latest_accepted_generation = request.generation
            worker.cancel_verification()
            if worker.task is None or worker.task.done():
                worker.closing = False
                worker.task = self._hass.async_create_task(
                    self._async_device_worker(request.config_entry_id),
                    name=f"{DOMAIN} preview {request.config_entry_id}",
                )
        if superseded is not None:
            self._publish(superseded, PreviewPhase.CANCELLED, error_code="superseded")
        current_health = self.health(request.config_entry_id)
        if current_health.phase is PreviewHealthPhase.DEGRADED:
            self._set_health(
                request.config_entry_id,
                PreviewHealthPhase.CHECKING,
                error_code=current_health.error_code,
                error_message=current_health.error_message,
                write_disposition=current_health.write_disposition,
                incident_id=current_health.incident_id,
            )
        self._publish(request, PreviewPhase.QUEUED)
        return PreviewAcceptance(True, request.session_id, request.config_entry_id, request.sequence)

    def _sequence_is_live_locked(self, session_id: str, sequence: int) -> bool:
        return any(
            request is not None and request.session_id == session_id and request.sequence == sequence
            for worker in self._devices.values()
            for request in (worker.pending, worker.active, worker.verification_request)
        )

    def _register_preparation_authority(
        self,
        session_id: str,
        session: _PreviewSession,
        config_entry_id: str,
        sequence: int,
        authority: _PreparationAuthority,
    ) -> PreviewAcceptance | None:
        key = (config_entry_id, sequence)
        cancelled_reason = session.cancelled_sequences.get(key)
        if cancelled_reason is not None:
            return PreviewAcceptance(
                False,
                session_id,
                config_entry_id,
                sequence,
                reason=cancelled_reason,
            )
        original = session.preparation_authorities.setdefault(
            key,
            authority,
        )
        if original == authority:
            return None
        reason = (
            "superseded_by_foreground"
            if original.foreground_generation != authority.foreground_generation
            else "session_cancelled"
        )
        session.cancelled_sequences[key] = reason
        return PreviewAcceptance(
            False,
            session_id,
            config_entry_id,
            sequence,
            reason=reason,
        )

    async def async_cancel(
        self,
        *,
        session_id: str,
        owner: object,
        config_entry_id: str | None = None,
    ) -> tuple[PreviewCancellation, ...]:
        self.require_owner(session_id, owner)
        cancelled: list[_PreviewRequest] = []
        finalizing: dict[str, asyncio.Task[PreviewCancellation]] = {}
        async with self._lock:
            session = self._session_owner_locked(session_id, owner)
            if config_entry_id is None:
                session.cancellation_generation += 1
            else:
                session.device_cancellation_generations[config_entry_id] = (
                    session.device_cancellation_generations.get(config_entry_id, 0) + 1
                )
            for device_id, worker in self._devices.items():
                if config_entry_id is not None and device_id != config_entry_id:
                    continue
                owned = worker.recovery is not None and worker.recovery.session_id == session_id
                latest_status = self._device_status.get(device_id)
                if latest_status is not None and latest_status.session_id == session_id:
                    session.cancelled_sequences.setdefault(
                        (device_id, latest_status.sequence),
                        "session_cancelled",
                    )
                if worker.pending is not None and worker.pending.session_id == session_id:
                    cancelled.append(worker.pending)
                    session.cancelled_sequences[(worker.pending.config_entry_id, worker.pending.sequence)] = (
                        "session_cancelled"
                    )
                    worker.pending = None
                if worker.active is not None and worker.active.session_id == session_id:
                    cancelled.append(worker.active)
                    session.cancelled_sequences[(worker.active.config_entry_id, worker.active.sequence)] = (
                        "session_cancelled"
                    )
                    worker.cancelled_generations.add(worker.active.generation)
                if (
                    worker.verification_request is not None
                    and worker.verification_request.session_id == session_id
                    and worker.verification_task is not None
                ):
                    verification = worker.verification_request
                    session.cancelled_sequences[(verification.config_entry_id, verification.sequence)] = (
                        "session_cancelled"
                    )
                    worker.cancel_verification()
                if owned:
                    worker.finalizing = True
                    preceding_tasks = tuple(
                        task
                        for task in worker.tasks
                        if task is not worker.finalization_task and task is not asyncio.current_task()
                    )
                    finalization = worker.finalization_task
                    if finalization is None or finalization.done():
                        finalization = self._hass.async_create_task(
                            self._async_finalize_after_tasks(
                                device_id,
                                session_id,
                                preceding_tasks,
                            ),
                            name=f"{DOMAIN} preview restore {device_id}",
                        )
                        worker.finalization_task = finalization
                    finalizing[device_id] = finalization
        for request in cancelled:
            self._publish(request, PreviewPhase.CANCELLED, error_code="session_cancelled")
            self._degrade_checking_health(request.config_entry_id)
        if finalizing:
            expected_statuses = {
                config_entry_id: self._device_status.get(config_entry_id) for config_entry_id in finalizing
            }
            outcomes = tuple(await asyncio.gather(*finalizing.values()))
            for outcome in outcomes:
                expected = expected_statuses[outcome.config_entry_id]
                self._replace_device_status(
                    outcome.config_entry_id,
                    session_id=session_id,
                    phase=PreviewPhase.FAILED
                    if outcome.outcome is PreviewCancellationOutcome.FAILED
                    else PreviewPhase.CANCELLED,
                    error_code=outcome.error_code or "session_cancelled",
                    error_message=outcome.error_message,
                    expected=expected,
                )
            return outcomes
        return ()

    async def _async_finalize_after_tasks(
        self,
        config_entry_id: str,
        session_id: str,
        tasks: tuple[asyncio.Task[Any], ...],
    ) -> PreviewCancellation:
        current_task = asyncio.current_task()
        try:
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)
            return await self._async_finalize_cancelled_device(config_entry_id, session_id)
        finally:
            async with self._lock:
                worker = self._devices.get(config_entry_id)
                if worker is not None and worker.finalization_task is current_task:
                    worker.finalization_task = None

    async def async_supersede_device(
        self,
        config_entry_id: str,
        *,
        reason: str = "superseded_by_foreground",
    ) -> None:
        """Cancel queued preview state before an external foreground operation."""
        entry = self._hass.config_entries.async_get_entry(config_entry_id)
        coordinator = None if entry is None else entry.runtime_data
        invalidate = getattr(coordinator, "invalidate_previews", None)
        if invalidate is not None:
            invalidate()

        cancelled: dict[int, _PreviewRequest] = {}
        verification_tasks: tuple[asyncio.Task[None], ...] = ()
        status_update: PreviewStatus | None = None
        async with self._lock:
            worker = self._devices.get(config_entry_id)
            self._health_targets.pop(config_entry_id, None)
            if worker is not None:
                terminal_requests = {
                    request.generation: request
                    for request in (
                        worker.pending,
                        worker.active,
                        worker.verification_request,
                    )
                    if request is not None
                }
                for terminal_request in terminal_requests.values():
                    session = self._sessions.get(terminal_request.session_id)
                    if session is not None:
                        session.cancelled_sequences[(terminal_request.config_entry_id, terminal_request.sequence)] = (
                            reason
                        )
                for cancellable_request in (worker.pending, worker.verification_request):
                    if cancellable_request is not None:
                        cancelled[cancellable_request.generation] = cancellable_request
                if worker.active is not None:
                    worker.cancelled_generations.add(worker.active.generation)
                if worker.recovery is not None:
                    worker.recovery_superseded = True
                    worker.recovery = None
                    worker.recovery_write_started = False
                    self._release_recovery_connection_lease(worker)
                worker.pending = None
                worker.cancel_verification()
                verification_tasks = tuple(worker.verification_tasks)
            latest = self._device_status.get(config_entry_id)
            if latest is not None and latest.phase is not PreviewPhase.CANCELLED:
                session = self._sessions.get(latest.session_id)
                if session is not None:
                    session.cancelled_sequences[(latest.config_entry_id, latest.sequence)] = reason
                self._status_revision += 1
                status_update = replace(
                    latest,
                    revision=self._status_revision,
                    phase=PreviewPhase.CANCELLED,
                    error_code=reason,
                    error_message=None,
                )
                self._device_status[config_entry_id] = status_update
                status_session = self._sessions.get(status_update.session_id)
                if status_session is not None:
                    status_session.latest_status = status_update
                    status_session.latest_sequence_statuses[(status_update.config_entry_id, status_update.sequence)] = (
                        status_update
                    )
        for request in cancelled.values():
            self._publish(request, PreviewPhase.CANCELLED, error_code=reason)
        if status_update is not None:
            self._broadcast_status(status_update)
        if verification_tasks:
            await asyncio.gather(*verification_tasks, return_exceptions=True)

    async def _async_finalize_cancelled_device(
        self,
        config_entry_id: str,
        session_id: str,
    ) -> PreviewCancellation:
        async with self._lock:
            worker = self._devices.get(config_entry_id)
            if worker is None:
                return PreviewCancellation(config_entry_id, PreviewCancellationOutcome.NOT_WRITTEN)
            recovery = worker.recovery
            superseded = worker.recovery_superseded
            write_started = worker.recovery_write_started
        if superseded or not write_started:
            outcome = PreviewCancellationOutcome.SUPERSEDED if superseded else PreviewCancellationOutcome.NOT_WRITTEN
            async with self._lock:
                worker = self._devices.get(config_entry_id)
                if worker is not None:
                    worker.finalizing = False
                    if worker.recovery is not None and worker.recovery.session_id == session_id:
                        worker.recovery = None
                        self._release_recovery_connection_lease(worker)
                    worker.recovery_write_started = False
                    worker.recovery_superseded = False
            return PreviewCancellation(config_entry_id, outcome)
        if recovery is None or recovery.session_id != session_id:
            return await self._async_cancel_finalization_failed(
                config_entry_id,
                "recovery_context_unavailable",
                "The Live recovery target is unavailable after cancellation.",
            )
        try:
            coordinator = self._loaded_coordinator(config_entry_id)
            if recovery.profile_generation != coordinator._profile_generation or not same_control_profile(
                recovery.profile, coordinator.profile
            ):
                raise EffectRestorationError("Live recovery authority changed after preview")
            await coordinator.async_preview_preflight(timeout=self._connect_timeout)
            requalified = await self._async_requalify_recovery(coordinator, recovery)
            if requalified is not recovery:
                async with self._lock:
                    worker = self._devices.get(config_entry_id)
                    if worker is None or worker.recovery is not recovery or worker.recovery_superseded:
                        raise _PreviewSupersededError
                    worker.recovery = requalified
                recovery = requalified
            async with async_control_intent(coordinator, ControlIntent.USER):
                async with self._lock:
                    worker = self._devices.get(config_entry_id)
                    if worker is None or worker.recovery is not recovery or worker.recovery_superseded:
                        raise _PreviewSupersededError
                outcome_method = getattr(coordinator, "async_restore_effect_control_state_outcome", None)
                if callable(outcome_method) and not hasattr(
                    coordinator.async_restore_effect_control_state, "mock_calls"
                ):
                    recovery_outcome = await outcome_method(
                        recovery.state,
                        overwritten_diy_code=None,
                        retained_scene_body=recovery.retained_scene_body,
                        require_complete_scene_body=True,
                    )
                else:
                    restored = await coordinator.async_restore_effect_control_state(
                        recovery.state,
                        overwritten_diy_code=None,
                        require_complete_scene_body=True,
                        **(
                            {"retained_scene_body": recovery.retained_scene_body}
                            if recovery.retained_scene_body is not None
                            else {}
                        ),
                    )
                    recovery_outcome = EffectRecoveryOutcome.VERIFIED if restored else EffectRecoveryOutcome.FAILED
                if recovery_outcome is EffectRecoveryOutcome.FAILED:
                    raise EffectRestorationError("Live could not restore the complete original state")
        except _PreviewSupersededError:
            async with self._lock:
                worker = self._devices.get(config_entry_id)
                if worker is not None:
                    worker.finalizing = False
                    if worker.recovery is recovery:
                        worker.recovery = None
                        self._release_recovery_connection_lease(worker)
                    worker.recovery_write_started = False
                    worker.recovery_superseded = False
            return PreviewCancellation(config_entry_id, PreviewCancellationOutcome.SUPERSEDED)
        except Exception as exc:
            return await self._async_cancel_finalization_failed(
                config_entry_id,
                "recovery_failed",
                "Live cancellation could not restore the light's original appearance.",
                exc=exc,
            )
        async with self._lock:
            worker = self._devices.get(config_entry_id)
            still_owned = worker is not None and worker.recovery is recovery and not worker.recovery_superseded
            if worker is not None:
                worker.finalizing = False
                if worker.recovery is recovery:
                    worker.recovery = None
                    self._release_recovery_connection_lease(worker)
                worker.recovery_write_started = False
                worker.recovery_superseded = False
            self._health_targets.pop(config_entry_id, None)
        if not still_owned:
            return PreviewCancellation(config_entry_id, PreviewCancellationOutcome.SUPERSEDED)
        if self._active_workspaces is not None:
            if recovery.workspace is None or recovery_outcome is EffectRecoveryOutcome.DELIVERED_SELECTOR_CONFIRMED:
                self._active_workspaces.clear(config_entry_id)
            else:
                self._active_workspaces.set(recovery.workspace)
        if recovery_outcome is EffectRecoveryOutcome.DELIVERED_SELECTOR_CONFIRMED:
            self._diagnostics.record_evidence_gap(
                "preview_recovery_body_unverified",
                config_entry_id=config_entry_id,
                details={"scene_code": recovery.retained_scene_body.selector}
                if recovery.retained_scene_body is not None
                else None,
            )
        coordinator.async_update_listeners()
        self._set_health(
            config_entry_id,
            PreviewHealthPhase.HEALTHY,
            write_disposition=PreviewWriteDisposition.COMPLETED,
        )
        return PreviewCancellation(config_entry_id, PreviewCancellationOutcome.RESTORED)

    async def _async_cancel_finalization_failed(
        self,
        config_entry_id: str,
        error_code: str,
        error_message: str,
        *,
        exc: Exception | None = None,
    ) -> PreviewCancellation:
        if exc is not None:
            entry = self._hass.config_entries.async_get_entry(config_entry_id)
            runtime = None if entry is None else getattr(entry, "runtime_data", None)
            _LOGGER.debug(
                "Effect Studio Live recovery failed: operation=cancel model=%s code=%s",
                getattr(runtime, "model", "unavailable"),
                error_code,
                exc_info=(type(exc), exc, exc.__traceback__),
            )
        async with self._lock:
            worker = self._devices.get(config_entry_id)
            if worker is not None:
                worker.finalizing = False
                self._release_recovery_connection_lease(worker)
                worker.recovery = None
                worker.recovery_write_started = False
                worker.recovery_superseded = False
            self._health_targets.pop(config_entry_id, None)
        self._set_health(
            config_entry_id,
            PreviewHealthPhase.DEGRADED,
            error_code=error_code,
            error_message=error_message,
            write_disposition=PreviewWriteDisposition.COMPLETED,
        )
        return PreviewCancellation(
            config_entry_id,
            PreviewCancellationOutcome.FAILED,
            error_code=error_code,
            error_message=error_message,
        )

    async def async_close_session(
        self,
        session_id: str,
        owner: object,
        *,
        expected_idle_session: _PreviewSession | None = None,
    ) -> tuple[PreviewCancellation, ...]:
        self.require_owner(session_id, owner)
        outcomes = await self.async_cancel(session_id=session_id, owner=owner)
        async with self._lock:
            session = self._sessions.get(session_id)
            if session is not None and session.owner == _owner_key(owner):
                if expected_idle_session is not None and (session is not expected_idle_session or session.listeners):
                    return outcomes
                self._cancel_session_expiry(session)
                self._sessions.pop(session_id, None)
        return outcomes

    async def async_unload_device(self, config_entry_id: str) -> None:
        cancelled: list[_PreviewRequest] = []
        async with self._lock:
            self._blocked_devices.add(config_entry_id)
            worker = self._devices.get(config_entry_id)
            if worker is None:
                self._device_status.pop(config_entry_id, None)
                self._health.pop(config_entry_id, None)
                self._health_targets.pop(config_entry_id, None)
                return
            worker.closing = True
            if worker.pending is not None:
                cancelled.append(worker.pending)
                worker.pending = None
            if worker.active is not None:
                cancelled.append(worker.active)
                worker.cancelled_generations.add(worker.active.generation)
            worker.cancel_verification()
            tasks = worker.tasks
        for request in cancelled:
            self._publish(request, PreviewPhase.CANCELLED, error_code="device_unloaded")
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        async with self._lock:
            if worker is not None:
                self._release_recovery_connection_lease(worker)
            self._devices.pop(config_entry_id, None)
            self._device_status.pop(config_entry_id, None)
            self._health.pop(config_entry_id, None)
            self._health_targets.pop(config_entry_id, None)

    async def async_load_device(self, config_entry_id: str) -> None:
        async with self._lock:
            self._blocked_devices.discard(config_entry_id)

    async def async_shutdown(self) -> None:
        async with self._lock:
            if self._stopping:
                tasks = [task for worker in self._devices.values() for task in worker.tasks]
            else:
                self._stopping = True
                tasks = []
                for worker in self._devices.values():
                    worker.closing = True
                    if worker.pending is not None:
                        self._publish(worker.pending, PreviewPhase.FAILED, error_code="shutdown_incomplete")
                        worker.pending = None
                    worker.cancel_verification()
                    tasks.extend(worker.tasks)
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        async with self._lock:
            for worker in self._devices.values():
                self._release_recovery_connection_lease(worker)
            self._devices.clear()
            for session in self._sessions.values():
                self._cancel_session_expiry(session)
            self._sessions.clear()
            self._health.clear()
            self._health_targets.clear()

    async def async_wait_idle(self, config_entry_id: str) -> None:
        while True:
            async with self._lock:
                worker = self._devices.get(config_entry_id)
                tasks = [] if worker is None else [task for task in worker.tasks if not task.done()]
            if not tasks:
                return
            await asyncio.gather(*tasks, return_exceptions=True)

    async def _async_device_worker(self, config_entry_id: str) -> None:
        current_task = asyncio.current_task()
        try:
            while True:
                async with self._lock:
                    worker = self._devices.get(config_entry_id)
                    if worker is None or worker.closing:
                        return
                    request = worker.pending
                    if request is None:
                        return
                    worker.pending = None
                    worker.active = request
                try:
                    await self._async_execute_request(request)
                finally:
                    async with self._lock:
                        worker = self._devices.get(config_entry_id)
                        if worker is not None and worker.active is request:
                            worker.active = None
                            worker.cancelled_generations.discard(request.generation)
        finally:
            async with self._lock:
                worker = self._devices.get(config_entry_id)
                if worker is not None and worker.task is current_task:
                    worker.task = None
                    if worker.pending is not None and not worker.closing:
                        worker.task = self._hass.async_create_task(
                            self._async_device_worker(config_entry_id),
                            name=f"{DOMAIN} preview {config_entry_id}",
                        )

    async def _async_execute_request(self, request: _PreviewRequest) -> None:
        if not await self._async_request_is_current(request):
            self._publish(
                request,
                PreviewPhase.CANCELLED,
                error_code="superseded",
            )
            return
        try:
            coordinator = self._loaded_coordinator(request.config_entry_id)
            compiled = request.compiled
            if isinstance(compiled, CompiledVideoProfile):
                await async_require_video_controls(
                    coordinator, requested_video_controls(compiled), intent=ControlIntent.PREVIEW
                )
                require_video_mode(coordinator.profile, coordinator)
        except Exception as exc:
            self._diagnostics.record(
                DiagnosticStage.COMPILATION,
                DiagnosticOutcome.FAILED,
                "preview_compilation_failed",
                correlation_id=request.correlation_id,
                config_entry_id=request.config_entry_id,
                details={"error_type": type(exc).__name__, "sequence": request.sequence},
            )
            self._publish(
                request,
                PreviewPhase.FAILED,
                error_code="compilation_failed",
                error_message="The effect could not be prepared. Review its settings before trying again.",
                write_disposition=PreviewWriteDisposition.NOT_STARTED,
            )
            self._degrade_checking_health(request.config_entry_id)
            return

        expectations = _verification_expectations(coordinator, request, compiled)
        if not await self._async_request_is_current(request):
            self._publish(
                request,
                PreviewPhase.CANCELLED,
                error_code="superseded",
            )
            return
        health_target = (
            _HealthTarget(
                expectations=dict(expectations),
                confirmed_confidence=_confirmed_confidence(request, compiled, coordinator),
            )
            if expectations is not None
            else None
        )
        writer: _PreviewWriter | None = None
        workspace: ActiveEffectWorkspace | None = None
        try:
            if request.item is not None and self._active_workspaces is not None:
                assert compiled is not None
                signature = observable_signature_for_compiled(compiled)
                if signature is not None:
                    workspace = ActiveEffectWorkspace(
                        config_entry_id=request.config_entry_id,
                        model=coordinator.model,
                        selector_label=request.item.name,
                        content=_active_workspace_content(
                            request.item.content,
                            compiled,
                            profile=coordinator.effect_authorization_profile,
                        ),
                        origin=request.item.origin,
                        observable_signature=signature,
                        updated_at=request.updated_at,
                        generation=self._active_workspaces.next_generation(),
                    )
                    self._active_workspaces.validate(workspace)
        except Exception:
            self._publish(
                request,
                PreviewPhase.FAILED,
                error_code="storage_failed",
                error_message="The Live workspace could not be prepared. The light was not changed.",
                write_disposition=PreviewWriteDisposition.NOT_STARTED,
            )
            self._degrade_checking_health(request.config_entry_id)
            return
        try:
            if request.control_guard is not None:
                request.control_guard()
            await coordinator.async_preview_preflight(timeout=self._connect_timeout)
            authorization = coordinator._authorization_profile()
            if bool(getattr(coordinator, "identity_gated_controls", False)) and (
                authorization.basic_controls_only or authorization.command_operations == frozenset()
            ):
                raise HomeAssistantError(translation_domain=DOMAIN, translation_key="identity_not_ready")
            async with (
                async_control_intent(coordinator, ControlIntent.PREVIEW),
                coordinator.async_mode_transition(purpose=ModeTransitionPurpose.PREVIEW) as transition,
            ):
                if request.control_guard is not None:
                    request.control_guard()
                await self._async_prepare_execution(request, coordinator, compiled)
                await self._async_prepare_recovery(request, coordinator, compiled)
                writer = _PreviewWriter(self, request, coordinator, health_target)
                await self._async_transmit_request(request, coordinator, compiled, writer)
                if not transition.current():
                    raise _PreviewSupersededError
            writer.completed = True
            if not await self._async_request_is_current(request):
                raise _PreviewSupersededError
            if self._stopping or self._hass.is_stopping:
                raise PreviewShutdownError("Home Assistant is stopping")
        except _PreviewSupersededError:
            self._health_targets.pop(request.config_entry_id, None)
            self._publish(
                request,
                PreviewPhase.CANCELLED,
                error_code="superseded",
                write_disposition=_writer_disposition(writer),
            )
            return
        except PreviewShutdownError:
            disposition = _writer_disposition(writer)
            self._publish(
                request,
                PreviewPhase.FAILED,
                error_code="shutdown_incomplete",
                error_message="Home Assistant stopped before the Live change completed.",
                write_disposition=disposition,
            )
            self._set_health(
                request.config_entry_id,
                PreviewHealthPhase.DEGRADED,
                error_code="shutdown_incomplete",
                error_message="Home Assistant stopped before the Live change completed.",
                write_disposition=disposition,
            )
            return
        except Exception as exc:
            identity_error = isinstance(exc, HomeAssistantError) and exc.translation_key == "identity_not_ready"
            preparation_error = identity_error or isinstance(exc, EffectStateReadError | EffectRestorationError)
            error_code = (
                "identity_not_ready"
                if identity_error
                else "state_unavailable"
                if isinstance(exc, EffectStateReadError)
                else "state_not_restorable"
                if isinstance(exc, EffectRestorationError)
                else "transport_failed"
            )
            self._diagnostics.record(
                DiagnosticStage.RECOVERY if preparation_error else DiagnosticStage.PACKET_PROGRESS,
                DiagnosticOutcome.FAILED,
                f"preview_{error_code}",
                correlation_id=request.correlation_id,
                config_entry_id=request.config_entry_id,
                details={"error_type": type(exc).__name__, "sequence": request.sequence},
            )
            started = writer is not None and writer.started
            message = (
                str(exc)
                if preparation_error
                else "The connection stopped while writing. The light may have changed."
                if started
                else "The light could not be reached before the Live change started."
            )
            disposition = PreviewWriteDisposition.MAY_HAVE_STARTED if started else PreviewWriteDisposition.NOT_STARTED
            self._publish(
                request,
                PreviewPhase.FAILED,
                error_code=error_code,
                error_message=message,
                write_disposition=disposition,
            )
            self._set_health(
                request.config_entry_id,
                PreviewHealthPhase.DEGRADED,
                error_code=error_code,
                error_message=message,
                write_disposition=disposition,
            )
            return

        self._invalidate_observed_match(request)
        coordinator.async_update_listeners()

        try:
            if workspace is not None and self._active_workspaces is not None:
                self._active_workspaces.set(workspace)
            if request.persist_default:
                if request.default_guard is not None:
                    request.default_guard()
                await self._async_persist_built_in_default(request)
        except Exception as exc:
            self._diagnostics.record(
                DiagnosticStage.API_SERVICE,
                DiagnosticOutcome.FAILED,
                "preview_storage_failed",
                correlation_id=request.correlation_id,
                config_entry_id=request.config_entry_id,
                details={"error_type": type(exc).__name__, "sequence": request.sequence},
            )
            self._publish(
                request,
                PreviewPhase.FAILED,
                error_code="storage_failed",
                error_message="The light changed, but its workspace or built-in default could not be saved.",
                write_disposition=PreviewWriteDisposition.COMPLETED,
                storage_only=not await self._async_request_is_current(request),
            )
            self._degrade_checking_health(request.config_entry_id)
            return

        if await self._async_request_is_current(request):
            self._publish(
                request,
                PreviewPhase.WRITTEN,
                confidence=ObservationConfidence.WRITE_COMPLETED,
                write_disposition=PreviewWriteDisposition.COMPLETED,
            )
        elif request.persist_default:
            self._publish(
                request,
                PreviewPhase.WRITTEN,
                confidence=ObservationConfidence.WRITE_COMPLETED,
                write_disposition=PreviewWriteDisposition.COMPLETED,
                storage_only=True,
            )
        async with self._lock:
            worker = self._devices.get(request.config_entry_id)
            if (
                worker is None
                or worker.closing
                or request.generation != worker.latest_accepted_generation
                or request.generation in worker.cancelled_generations
            ):
                return
            if expectations is not None:
                health_target = self._health_targets.get(request.config_entry_id)
                verification_expectations = health_target.expectations if health_target is not None else expectations
                worker.verification_task = self._hass.async_create_task(
                    self._async_verify(
                        request,
                        coordinator,
                        verification_expectations,
                        _confirmed_confidence(request, compiled, coordinator),
                    ),
                    name=f"{DOMAIN} preview verify {request.config_entry_id}",
                )
                worker.track_verification(worker.verification_task)
                worker.verification_request = request
        if expectations is None:
            self._mark_write_unverified(request)

    async def _async_prepare_execution(
        self,
        request: _PreviewRequest,
        coordinator: Any,
        compiled: CompiledApplication | None,
    ) -> None:
        request.recovery_revision_baseline.clear()
        request.recovery_revision_baseline.update(getattr(coordinator, "_field_revisions", {}))
        inline_brightness = (
            isinstance(compiled, CompiledVideoProfile)
            and compiled.relative_brightness_inline
            and compiled.relative_brightness is not None
        )
        inline_revision = coordinator._field_revisions.get("video_parameters", 0) if inline_brightness else 0
        if inline_brightness and coordinator._field_revisions.get("video_parameters", 0) <= inline_revision:
            await coordinator.refresh_state()
            if coordinator._field_revisions.get("video_parameters", 0) <= inline_revision and (
                not await coordinator.async_read_video_setting("video_parameters")
            ):
                raise PreviewError("Fresh video brightness observations are required before Preview")
        if compiled is not None:
            validate_compiled_geometry(compiled, coordinator.effect_authorization_profile, coordinator)
        if isinstance(compiled, CompiledEffect):
            validate_diy_destination_consent(
                coordinator,
                compiled,
                request.destination_consent,
                config_entry_id=request.config_entry_id,
            )
        if isinstance(compiled, CompiledVideoProfile) and coordinator.profile.setting_grammar_has(
            "deferred_scalar_readback"
        ):
            request.prepared_video[:] = [await async_preflight_compiled_profile(coordinator, compiled)]

    @staticmethod
    def _live_video_restore_controls(
        request: _PreviewRequest,
        compiled: CompiledApplication | None,
    ) -> frozenset[str]:
        if not isinstance(compiled, CompiledVideoProfile):
            return frozenset()
        controls = set(requested_video_controls(compiled))
        if compiled.blank_screen_policy is not None or request.prepared_video and compiled.blank_screen is not None:
            controls.add("blank_screen_policy")
        if compiled.color_calibration is not None and len(compiled.color_calibration) == 4:
            controls.add("color_calibration_red")
        return frozenset(controls)

    @staticmethod
    def _live_video_recovery_controls(
        coordinator: Any,
        state: PriorControlState,
        controls: frozenset[str],
    ) -> frozenset[str]:
        if state.mode == "video":
            return controls
        persistent = set(controls)
        persistent.discard("capture_region")
        persistent.discard("sound_effects")
        persistent.discard("inline_relative_brightness")
        if video_saturation_route(coordinator.profile, coordinator) is not VideoSaturationRoute.REGISTER:
            persistent.discard("saturation")
        return frozenset(persistent)

    async def _async_capture_live_video_recovery(
        self,
        request: _PreviewRequest,
        coordinator: Any,
        controls: frozenset[str],
        *,
        capture_inline_saturation_byte: bool = False,
    ) -> PriorControlState:
        if not controls and not capture_inline_saturation_byte:
            state = coordinator.capture_effect_control_state()
            if not isinstance(state, PriorControlState):
                raise TypeError("coordinator returned an invalid prior control state")
            return state
        profile = coordinator.profile
        route = video_saturation_route(profile, coordinator)
        mode_fields: set[str] = set()
        display_settings: set[str] = set()
        direct_reads: set[str] = set()
        refresh_relative_brightness = False
        if "capture_region" in controls:
            mode_fields.add("video_full_screen")
        if "sound_effects" in controls:
            mode_fields.update(("video_sound_effects", "video_sound_effects_softness"))
        if capture_inline_saturation_byte:
            mode_fields.add("video_mode_saturation_byte")
        if "saturation" in controls:
            if route is VideoSaturationRoute.REGISTER:
                display_settings.add("saturation")
            elif route is VideoSaturationRoute.MODE:
                mode_fields.add("video_saturation")
            else:
                raise PreviewError("Video saturation identity is not confirmed before Live write")
        display_by_control = {
            "white_balance": "white_balance",
            "video_sensitivity": "video_sensitivity",
            "hdmi_input": "hdmi_input",
            "hdmi_box_light": "hdmi_box_light",
            "color_calibration": "color_calibration",
            "color_calibration_red": "color_calibration",
            "blank_screen": "blank_screen",
            "blank_screen_policy": "blank_screen",
            "black_border": "black_border",
            "hdr_contrast": "hdr_contrast",
        }
        display_settings.update(display_by_control[control] for control in controls if control in display_by_control)
        if "relative_brightness" in controls:
            refresh_relative_brightness = True
        if "inline_relative_brightness" in controls:
            direct_reads.add("video_parameters")
        if "whole_relative_brightness" in controls:
            direct_reads.add("whole_relative_brightness")
        expected_fields = set(mode_fields)
        for control in controls:
            expected_fields.update(_LIVE_VIDEO_CONTROL_FIELDS.get(control, ()))
        if "white_balance" in controls:
            expected_fields.difference_update(_LIVE_VIDEO_CONTROL_FIELDS["white_balance"])
            expected_fields.update(
                ("white_balance_scalar",)
                if profile.video_white_balance_representation == "scalar"
                else ("white_balance_flag", "white_balance_red", "white_balance_blue")
            )
        if "relative_brightness" in controls:
            expected_fields.difference_update(_LIVE_VIDEO_CONTROL_FIELDS["relative_brightness"])
            expected_fields.update(f"relative_brightness_{zone}" for zone in profile.video_brightness_zones)
        if "blank_screen_policy" in controls:
            expected_fields.update(blank_screen_policy_fields(profile))
        if "saturation" in controls:
            expected_fields.add("video_saturation")
        baselines = {field: request.recovery_revision_baseline.get(field, 0) for field in expected_fields}
        pending_mode = {
            field for field in mode_fields if coordinator._field_revisions.get(field, 0) <= baselines[field]
        }
        pending_display = display_settings and any(
            field in expected_fields and coordinator._field_revisions.get(field, 0) <= baselines[field]
            for field in expected_fields
            if field not in mode_fields
        )
        pending_relative = refresh_relative_brightness and any(
            coordinator._field_revisions.get(field, 0) <= baselines[field]
            for field in expected_fields
            if field.startswith("relative_brightness_")
        )
        if pending_mode or pending_display or pending_relative:
            refreshed = await coordinator.refresh_state(
                RefreshRequest(
                    display_settings=frozenset(display_settings),
                    refresh_relative_brightness=refresh_relative_brightness,
                    query_native_settings=frozenset({"mode"}) if mode_fields else True,
                    query_segments=False,
                    required_domains=frozenset({ReadDomain.COLOUR_MODE}) if mode_fields else None,
                )
            )
            if refreshed is not True:
                raise EffectStateReadError("Fresh Live recovery observations could not be acquired")
        for setting in direct_reads:
            fields = ("video_parameters",) if setting == "video_parameters" else ("whole_relative_brightness",)
            if fields and all(coordinator._field_revisions.get(field, 0) > baselines[field] for field in fields):
                continue
            if not await coordinator.async_read_video_setting(setting):
                raise EffectStateReadError("Fresh Live recovery observations could not be acquired")
        if any(coordinator._field_revisions.get(field, 0) <= revision for field, revision in baselines.items()):
            missing = tuple(
                field for field, revision in baselines.items() if coordinator._field_revisions.get(field, 0) <= revision
            )
            raise EffectStateReadError(f"Fresh Live recovery observations did not qualify {missing}")
        state = coordinator.capture_effect_control_state()
        if not isinstance(state, PriorControlState):
            raise TypeError("coordinator returned an invalid prior control state")
        return state

    async def _async_prepare_recovery(
        self,
        request: _PreviewRequest,
        coordinator: Any,
        compiled: CompiledApplication | None,
    ) -> None:
        async with self._lock:
            worker = self._devices.get(request.config_entry_id)
            existing = None if worker is None else worker.recovery
        if existing is not None:
            if existing.profile_generation != coordinator._profile_generation or not same_control_profile(
                existing.profile, coordinator.profile
            ):
                raise _PreviewSupersededError
            requalified = await self._async_requalify_recovery(coordinator, existing)
            if (
                requalified.state.mode == "video"
                and not isinstance(compiled, CompiledVideoProfile)
                and coordinator.profile.supports_video_saturation_register
                and video_saturation_route(coordinator.profile, coordinator) is VideoSaturationRoute.UNKNOWN
            ):
                try:
                    await async_require_video_saturation_route(coordinator)
                except ValueError as exc:
                    raise EffectRestorationError("The current appearance cannot be safely restored after Live") from exc
            touched = (
                self._live_video_recovery_controls(
                    coordinator,
                    requalified.state,
                    self._live_video_restore_controls(request, compiled),
                )
                if isinstance(compiled, CompiledVideoProfile)
                else inline_video_restore_controls(coordinator.profile, coordinator)
                if requalified.state.mode == "video"
                else frozenset()
            )
            previous_controls = set(requalified.state.video_restore_controls or ())
            new_controls = touched - previous_controls
            need_inline_saturation = (
                requalified.state.mode == "video"
                and coordinator.profile.supports_video_saturation
                and video_saturation_route(coordinator.profile, coordinator) is VideoSaturationRoute.REGISTER
                and requalified.state.video_mode_saturation_byte is None
            )
            if new_controls or need_inline_saturation:
                fresh = await self._async_capture_live_video_recovery(
                    request,
                    coordinator,
                    frozenset(new_controls),
                    capture_inline_saturation_byte=need_inline_saturation,
                )
                updates = _live_video_recovery_updates(
                    requalified.state,
                    fresh,
                    previous_controls,
                    new_controls,
                )
                if "saturation" in new_controls:
                    updates["video_saturation"] = fresh.video_saturation
                if "blank_screen_policy" in new_controls:
                    updates.update(
                        {field: getattr(fresh, field) for field in blank_screen_policy_fields(coordinator.profile)}
                    )
                if need_inline_saturation and fresh.video_mode_saturation_byte is not None:
                    updates["video_mode_saturation_byte"] = fresh.video_mode_saturation_byte
                requalified = replace(
                    requalified,
                    state=replace(
                        requalified.state,
                        **updates,
                        video_saturation_register=(
                            coordinator.video_saturation
                            if request.prepared_video
                            and request.prepared_video[0].saturation_packet is not None
                            and "saturation" in new_controls
                            else requalified.state.video_saturation_register
                        ),
                        video_restore_controls=tuple(sorted(previous_controls | new_controls)),
                    ),
                )
            if requalified is not existing:
                async with self._lock:
                    worker = self._devices.get(request.config_entry_id)
                    if worker is None or worker.recovery is not existing:
                        raise _PreviewSupersededError
                    worker.recovery = requalified
            if requalified.session_id != request.session_id:
                raise _PreviewSupersededError
            self._validate_preview_recovery_target(
                requalified.state,
                compiled,
                target_selector=(
                    scene_selector_code(
                        coordinator.model,
                        request.scene.entry,
                        profile=coordinator.profile,
                        authored=request.authored_palette,
                    )
                    if request.scene is not None
                    else compiled.diy_code
                    if isinstance(compiled, CompiledEffect)
                    else None
                ),
            )
            return

        async with async_control_intent(coordinator, ControlIntent.PREVIEW):
            await async_prepare_effect_control_state(coordinator, require_restorable_static=True)
            if not await self._async_request_is_current(request):
                raise _PreviewSupersededError
            state = coordinator.capture_effect_control_state()
            if not isinstance(state, PriorControlState):
                raise TypeError("coordinator returned an invalid prior control state")
            transition = coordinator._mode_transition
            if (
                state.mode == "colour"
                and transition is not None
                and transition.purpose is ModeTransitionPurpose.PREVIEW
                and transition.snapshot is not None
            ):
                state = replace(
                    transition.snapshot,
                    blank_screen=state.blank_screen,
                    blank_screen_detection=state.blank_screen_detection,
                    blank_screen_low_brightness_duration_seconds=state.blank_screen_low_brightness_duration_seconds,
                    blank_screen_same_tone_duration_seconds=state.blank_screen_same_tone_duration_seconds,
                    blank_screen_duration_seconds=state.blank_screen_duration_seconds,
                )
            if (
                state.mode == "video"
                and not isinstance(compiled, CompiledVideoProfile)
                and coordinator.profile.supports_video_saturation_register
                and video_saturation_route(coordinator.profile, coordinator) is VideoSaturationRoute.UNKNOWN
            ):
                try:
                    await async_require_video_saturation_route(coordinator)
                except ValueError as exc:
                    raise EffectRestorationError("The current appearance cannot be safely restored after Live") from exc
            if isinstance(compiled, CompiledVideoProfile) or state.mode == "video":
                touched = (
                    self._live_video_recovery_controls(
                        coordinator,
                        state,
                        self._live_video_restore_controls(request, compiled),
                    )
                    if isinstance(compiled, CompiledVideoProfile)
                    else inline_video_restore_controls(coordinator.profile, coordinator)
                )
                capture_inline_saturation = (
                    state.mode == "video"
                    and coordinator.profile.supports_video_saturation
                    and video_saturation_route(coordinator.profile, coordinator) is VideoSaturationRoute.REGISTER
                )
                fresh = await self._async_capture_live_video_recovery(
                    request,
                    coordinator,
                    touched,
                    capture_inline_saturation_byte=capture_inline_saturation,
                )
                updates = _live_video_recovery_updates(state, fresh, set(), set(touched))
                if "saturation" in touched:
                    updates["video_saturation"] = fresh.video_saturation
                if "blank_screen_policy" in touched:
                    updates.update(
                        {field: getattr(fresh, field) for field in blank_screen_policy_fields(coordinator.profile)}
                    )
                if capture_inline_saturation and fresh.video_mode_saturation_byte is not None:
                    updates["video_mode_saturation_byte"] = fresh.video_mode_saturation_byte
                state = replace(
                    state,
                    **updates,
                    video_saturation_register=(
                        coordinator.video_saturation
                        if request.prepared_video
                        and request.prepared_video[0].saturation_packet is not None
                        and "saturation" in touched
                        else state.video_saturation_register
                    ),
                    video_restore_controls=tuple(sorted(touched)),
                )
            else:
                state = replace(state, video_restore_controls=())
            available = getattr(coordinator, "preview_recovery_target_available", None)
            if available is None or not available(state):
                raise EffectRestorationError("The current appearance cannot be safely restored after Live")
            self._validate_preview_recovery_target(
                state,
                compiled,
                target_selector=(
                    scene_selector_code(
                        coordinator.model,
                        request.scene.entry,
                        profile=coordinator.profile,
                        authored=request.authored_palette,
                    )
                    if request.scene is not None
                    else compiled.diy_code
                    if isinstance(compiled, CompiledEffect)
                    else None
                ),
            )
            profile = coordinator.profile
            profile_generation = coordinator._profile_generation
            planned_release_generation = coordinator._planned_release_generation
            recovery_invalidation_generation = coordinator._recovery_invalidation_generation
            subscription = coordinator._notification_token
            workspace = self._active_workspaces.get(request.config_entry_id) if self._active_workspaces else None
            retained_scene_body = getattr(coordinator, "scene_body", None) if state.mode == "scene" else None
        recovery = _PreviewRecovery(
            session_id=request.session_id,
            state=state,
            profile=profile,
            profile_generation=profile_generation,
            planned_release_generation=planned_release_generation,
            recovery_invalidation_generation=recovery_invalidation_generation,
            subscription=subscription,
            workspace=workspace,
            retained_scene_body=retained_scene_body,
        )
        async with self._lock:
            worker = self._devices.get(request.config_entry_id)
            if (
                worker is None
                or worker.finalizing
                or request.generation != worker.latest_accepted_generation
                or request.generation in worker.cancelled_generations
                or (request.admission is not None and not request.admission.is_current)
            ):
                raise _PreviewSupersededError
            if worker.recovery is not None:
                if worker.recovery != recovery:
                    raise _PreviewSupersededError
                self._acquire_recovery_connection_lease(worker, coordinator, worker.recovery)
                return
            self._acquire_recovery_connection_lease(worker, coordinator, recovery)
            worker.recovery = recovery
            worker.recovery_write_started = False
            worker.recovery_superseded = False

    @staticmethod
    def _acquire_recovery_connection_lease(
        worker: _DeviceWorker,
        coordinator: Any,
        recovery: _PreviewRecovery,
    ) -> None:
        if (
            recovery.retained_scene_body is None
            or recovery.subscription is None
            or worker.recovery_connection_lease is not None
        ):
            return
        owner = object()
        coordinator._acquire_connection_lease(owner)
        worker.recovery_connection_lease = (coordinator, owner)

    @staticmethod
    def _release_recovery_connection_lease(worker: _DeviceWorker) -> None:
        lease = worker.recovery_connection_lease
        if lease is None:
            return
        coordinator, owner = lease
        worker.recovery_connection_lease = None
        coordinator._release_connection_lease(owner)

    async def _async_requalify_recovery(
        self,
        coordinator: Any,
        recovery: _PreviewRecovery,
    ) -> _PreviewRecovery:
        if recovery.subscription is coordinator._notification_token:
            return recovery
        if recovery.retained_scene_body is not None:
            raise EffectRestorationError("The retained scene body cannot be rebound across a disconnect")
        if (
            recovery.profile_generation != coordinator._profile_generation
            or not same_control_profile(recovery.profile, coordinator.profile)
            or recovery.recovery_invalidation_generation != coordinator._recovery_invalidation_generation
            or recovery.planned_release_generation >= coordinator._planned_release_generation
        ):
            raise EffectRestorationError("Live recovery authority is no longer available")
        if recovery.profile_generation != coordinator._profile_generation or not same_control_profile(
            recovery.profile, coordinator.profile
        ):
            raise EffectRestorationError("Live recovery profile changed during qualification")
        return replace(
            recovery,
            planned_release_generation=coordinator._planned_release_generation,
            recovery_invalidation_generation=coordinator._recovery_invalidation_generation,
            subscription=coordinator._notification_token,
        )

    @staticmethod
    def _validate_preview_recovery_target(
        state: PriorControlState,
        compiled: CompiledApplication | None,
        *,
        target_selector: int | None = None,
    ) -> None:
        if target_selector is None and isinstance(compiled, CompiledEffect):
            target_selector = compiled.diy_code
        if (
            isinstance(compiled, CompiledEffect)
            and compiled.diy_code is not None
            and state.mode == "custom"
            and state.diy_code == compiled.diy_code
        ):
            raise EffectRestorationError("Live would overwrite the only recoverable resident custom effect")
        if state.mode == "scene" and target_selector is not None and state.scene_code == target_selector:
            raise EffectRestorationError("Live would overwrite the only recoverable resident scene selector")

    async def _async_transmit_request(
        self,
        request: _PreviewRequest,
        coordinator: Any,
        compiled: CompiledApplication | None,
        writer: _PreviewWriter,
    ) -> None:
        if request.scene is not None:
            if request.authored_palette:
                await coordinator.async_apply_native_scene(
                    request.scene.key,
                    scene_entry=request.scene.entry,
                    speed_index=request.speed_index,
                    canonical_body=request.canonical_body,
                    before_write=writer.begin,
                    verify=False,
                    intent=ControlIntent.PREVIEW,
                    authored_palette=True,
                    on_write=lambda: self._supersede_active_origin(request),
                )
            else:
                await coordinator.async_apply_native_scene(
                    request.scene.key,
                    scene_entry=request.scene.entry,
                    speed_index=request.speed_index,
                    canonical_body=request.canonical_body,
                    before_write=writer.begin,
                    verify=False,
                    intent=ControlIntent.PREVIEW,
                )
            return
        assert compiled is not None
        if not isinstance(compiled, CompiledEffect):
            async with async_control_intent(coordinator, ControlIntent.PREVIEW):
                await async_apply_compiled_profile(
                    coordinator,
                    compiled,
                    writer=writer,
                    verify=False,
                    on_write=lambda: self._supersede_active_origin(request),
                    intent=ControlIntent.PREVIEW,
                    defer_confirmation=(
                        isinstance(compiled, CompiledVideoProfile)
                        and compiled_observation(compiled, profile=coordinator.profile)[1]
                        is ObservationConfidence.SETTINGS_MATCH
                    ),
                    prepared_video=request.prepared_video[0] if request.prepared_video else None,
                )
            return
        final_activation = (
            compiled.activation_packet
            if compiled.upload_transport == "a1_02" or requires_diy_destination_consent(compiled.model)
            else None
        )
        packets = list(compiled.upload_packets if final_activation is not None else compiled.packets)
        power_required = not coordinator.is_on
        if power_required:
            packets.insert(0, build_power(True, coordinator.model))

        async def before_final() -> None:
            if request.control_guard is not None:
                request.control_guard()
            if not await self._async_request_is_current(request):
                raise _PreviewSupersededError
            validate_compiled_geometry(compiled, coordinator.effect_authorization_profile, coordinator)
            validate_diy_destination_consent(
                coordinator,
                compiled,
                request.destination_consent,
                config_entry_id=request.config_entry_id,
            )

        write_options: dict[str, Any] = (
            {
                "require_upload_ack": True,
                "upload_ack_index": len(compiled.upload_packets) - 1 + int(power_required),
                "writer": writer,
            }
            if DIY_ACK_EVIDENCE in compiled.evidence_codes
            else {}
        )
        if final_activation is not None:
            write_options.update(final_packet=final_activation, before_final=before_final)

        def validate_effect_write() -> None:
            validate_compiled_geometry(compiled, coordinator.effect_authorization_profile, coordinator)
            validate_diy_destination_consent(
                coordinator,
                compiled,
                request.destination_consent,
                config_entry_id=request.config_entry_id,
            )

        await coordinator.async_write_effect_sequence(
            packets,
            intent=ControlIntent.PREVIEW,
            before_write=writer.begin,
            write_guard=validate_effect_write,
            **write_options,
        )
        if power_required:
            coordinator.is_on = True
        _install_effect_state(coordinator, compiled)

    def _degrade_checking_health(self, config_entry_id: str) -> None:
        current_health = self.health(config_entry_id)
        if current_health.phase is PreviewHealthPhase.CHECKING and current_health.incident_id is not None:
            self._set_health(
                config_entry_id,
                PreviewHealthPhase.DEGRADED,
                error_code=current_health.error_code,
                error_message=current_health.error_message,
                write_disposition=current_health.write_disposition,
                incident_id=current_health.incident_id,
            )

    def _mark_write_unverified(self, request: _PreviewRequest) -> None:
        self._diagnostics.record_evidence_gap(
            "preview_write_unverified",
            correlation_id=request.correlation_id,
            config_entry_id=request.config_entry_id,
            details={"sequence": request.sequence},
        )
        self._degrade_checking_health(request.config_entry_id)

    async def _async_persist_built_in_default(self, request: _PreviewRequest) -> None:
        if (
            request.scene is None
            and request.item is not None
            and request.item.origin.kind is SourceKind.CATALOGUE_TEMPLATE
            and not isinstance(request.item.content, PaletteScene | LayeredScene)
        ):
            item = request.item
            template_id = item.origin.source_id
            if template_id is None:
                raise PreviewError("catalogue-template preview requires a template ID")
            template = validate_catalogue_template_identity(
                self._loaded_coordinator(request.config_entry_id).model,
                template_id,
                item.content,
                profile=self._loaded_coordinator(request.config_entry_id).profile,
            )
            if effect_content_hash(item.content) == effect_content_hash(template.content):
                await self._template_defaults.async_delete(request.config_entry_id, template_id)
                return
            await self._template_defaults.async_set(
                CatalogueTemplateDefault(
                    config_entry_id=request.config_entry_id,
                    model=self._loaded_coordinator(request.config_entry_id).model,
                    template_id=template_id,
                    updated_at=request.updated_at,
                    content=item.content,
                )
            )
            return
        if request.scene is not None:
            if request.scene.entry.scene_type == 0 or request.canonical_body is None:
                return
            scene = request.scene
            canonical_body = request.canonical_body
            speed_index = request.speed_index
        else:
            item = _required_item(request)
            if not isinstance(item.content, PaletteScene | LayeredScene | NativeEffect):
                return
            scene_template = item.content.template
            if scene_template is None:
                return
            scene = resolve_scene(
                scene_template.sku,
                scene_template.scene_id,
                scene_template.effect_id,
            )
            canonical_body, speed_index = encode_authored_scene_body(
                item.content,
                scene.entry,
            )
        model = self._loaded_coordinator(request.config_entry_id).model
        catalogue_body, catalogue_speed = resolve_native_scene_body(scene.entry, target=model)
        if canonical_body == catalogue_body and speed_index == catalogue_speed:
            await async_delete_scene_defaults(
                self._scene_defaults,
                request.config_entry_id,
                self._loaded_coordinator(request.config_entry_id).model,
                scene,
            )
            return
        await async_store_scene_default(
            self._scene_defaults,
            request.config_entry_id,
            self._loaded_coordinator(request.config_entry_id).model,
            scene,
            updated_at=request.updated_at,
            canonical_body=canonical_body,
            speed_index=speed_index,
            profile=self._loaded_coordinator(request.config_entry_id).profile,
        )

    async def _async_begin_transmission(self, request: _PreviewRequest, health_target: _HealthTarget | None) -> None:
        compiled = request.compiled
        if health_target is not None and isinstance(compiled, CompiledVideoProfile):
            policy = compiled.blank_screen_policy
            if policy is None and request.prepared_video and request.prepared_video[0].blank_screen is not None:
                policy = request.prepared_video[0].blank_screen.policy
            if compiled.blank_screen is not None and policy is not None:
                health_target = replace(
                    health_target,
                    expectations={
                        **health_target.expectations,
                        **blank_screen_policy_expectations(policy),
                    },
                )
        async with self._lock:
            if self._stopping or self._hass.is_stopping:
                raise PreviewShutdownError("Home Assistant is stopping")
            worker = self._devices.get(request.config_entry_id)
            if (
                worker is None
                or worker.closing
                or request.generation != worker.latest_accepted_generation
                or request.generation in worker.cancelled_generations
                or (request.admission is not None and not request.admission.is_current)
            ):
                raise _PreviewSupersededError
            if (
                health_target is not None
                and isinstance(compiled, CompiledVideoProfile)
                and compiled.blank_screen is not None
                and worker.recovery is not None
                and worker.recovery.session_id == request.session_id
            ):
                expectations = dict(health_target.expectations)
                if not expectations.keys() & set(blank_screen_policy_fields(worker.recovery.profile)):
                    coordinator = self._loaded_coordinator(request.config_entry_id)
                    policy = blank_screen_policy_from_state(worker.recovery.profile, coordinator)
                    if policy is not None:
                        expectations.update(blank_screen_policy_expectations(policy))
                        health_target = replace(health_target, expectations=expectations)
            if health_target is None:
                self._health_targets.pop(request.config_entry_id, None)
            else:
                self._health_targets[request.config_entry_id] = health_target
            if worker.recovery is not None and worker.recovery.session_id == request.session_id:
                worker.recovery_write_started = True
        self._publish(request, PreviewPhase.WRITING)

    async def _async_verify(
        self,
        request: _PreviewRequest,
        coordinator: Any,
        expectations: Mapping[str, Any],
        confirmed_confidence: ObservationConfidence,
    ) -> None:
        result: bool | None = None
        try:
            await asyncio.sleep(self._verify_delay)
            if not await self._async_verification_is_current(request):
                return
            if not await self._async_verification_is_current(request):
                return
            async with self._lock:
                worker = self._devices.get(request.config_entry_id)
                if worker is None:
                    return
            result = await self._async_observe(
                coordinator,
                expectations,
            )
        except TimeoutError:
            result = None
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self._diagnostics.record(
                DiagnosticStage.VERIFICATION,
                DiagnosticOutcome.FAILED,
                "preview_verification_failed",
                correlation_id=request.correlation_id,
                config_entry_id=request.config_entry_id,
                details={"error_type": type(exc).__name__, "sequence": request.sequence},
            )
            result = None
        finally:
            async with self._lock:
                worker = self._devices.get(request.config_entry_id)
                if worker is not None:
                    if worker.verification_task is asyncio.current_task():
                        worker.verification_task = None
                        worker.verification_request = None
        if not await self._async_verification_is_current(request):
            return
        if result is True:
            phase = PreviewPhase.CONFIRMED
            confidence = confirmed_confidence
            error_code = None
            error_message = None
            self._set_health(
                request.config_entry_id,
                PreviewHealthPhase.HEALTHY,
                write_disposition=PreviewWriteDisposition.COMPLETED,
            )
            self._diagnostics.record(
                DiagnosticStage.VERIFICATION,
                DiagnosticOutcome.SUCCEEDED,
                "preview_health_confirmed",
                correlation_id=request.correlation_id,
                config_entry_id=request.config_entry_id,
                details={"sequence": request.sequence},
            )
            if self._active_workspaces is not None:
                workspace = self._active_workspaces.get(request.config_entry_id)
                if (
                    workspace is not None
                    and request.item is not None
                    and workspace.updated_at == request.updated_at
                    and workspace.selector_label == request.item.name
                    and active_workspace_matches(coordinator, workspace)
                ):
                    self._active_workspaces.update_confidence(
                        request.config_entry_id,
                        workspace.generation,
                        confidence,
                    )
        elif result is False:
            phase = PreviewPhase.UNCONFIRMED
            confidence = ObservationConfidence.UNKNOWN
            error_code = "device_state_mismatch"
            error_message = "The light accepted the write, but its reported state did not match the requested change."
            self._set_health(
                request.config_entry_id,
                PreviewHealthPhase.DEGRADED,
                error_code=error_code,
                error_message=error_message,
                write_disposition=PreviewWriteDisposition.COMPLETED,
            )
            self._diagnostics.record(
                DiagnosticStage.VERIFICATION,
                DiagnosticOutcome.FAILED,
                "preview_health_mismatch",
                correlation_id=request.correlation_id,
                config_entry_id=request.config_entry_id,
                details={"sequence": request.sequence},
            )
        else:
            self._mark_write_unverified(request)
            return
        self._publish(
            request,
            phase,
            confidence=confidence,
            error_code=error_code,
            error_message=error_message,
            write_disposition=PreviewWriteDisposition.COMPLETED,
        )

    async def _async_verification_is_current(self, request: _PreviewRequest) -> bool:
        async with self._lock:
            worker = self._devices.get(request.config_entry_id)
            return (
                worker is not None
                and not worker.closing
                and request.generation == worker.latest_accepted_generation
                and request.generation not in worker.cancelled_generations
                and request.generation not in worker.cancelled_verifications
                and (request.admission is None or request.admission.is_current)
            )

    async def _async_request_is_current(
        self,
        request: _PreviewRequest,
        *,
        require_latest: bool = True,
    ) -> bool:
        async with self._lock:
            worker = self._devices.get(request.config_entry_id)
            return (
                worker is not None
                and request.generation not in worker.cancelled_generations
                and (not require_latest or request.generation == worker.latest_accepted_generation)
                and (request.admission is None or request.admission.is_current)
            )

    def _invalidate_observed_match(self, request: _PreviewRequest) -> None:
        self._device_cache.clear_active_effect(request.config_entry_id)

    def _supersede_active_origin(self, request: _PreviewRequest) -> None:
        self._invalidate_observed_match(request)
        if self._active_workspaces is not None:
            self._active_workspaces.clear(request.config_entry_id)

    def _loaded_coordinator(self, config_entry_id: str) -> Any:
        entry = self._hass.config_entries.async_get_entry(config_entry_id)
        if (
            entry is None
            or entry.domain != DOMAIN
            or entry.state is not ConfigEntryState.LOADED
            or config_entry_id in self._blocked_devices
        ):
            raise PreviewTargetUnavailableError("target config entry is not loaded")
        return entry.runtime_data

    def _session_owner_locked(self, session_id: str, owner: object) -> _PreviewSession:
        session = self._sessions.get(session_id)
        if session is None:
            raise PreviewSessionNotFoundError("preview session was not found")
        if session.owner != _owner_key(owner):
            raise PreviewOwnershipError("preview channel belongs to another Home Assistant user")
        return session

    def _publish(
        self,
        request: _PreviewRequest,
        phase: PreviewPhase,
        *,
        confidence: ObservationConfidence = ObservationConfidence.UNKNOWN,
        error_code: str | None = None,
        error_message: str | None = None,
        write_disposition: PreviewWriteDisposition = PreviewWriteDisposition.UNKNOWN,
        storage_only: bool = False,
    ) -> None:
        if phase is PreviewPhase.FAILED and _LOGGER.isEnabledFor(logging.DEBUG):
            entry = self._hass.config_entries.async_get_entry(request.config_entry_id)
            model = (
                entry.runtime_data.model
                if entry is not None and entry.domain == DOMAIN and entry.state is ConfigEntryState.LOADED
                else "unavailable"
            )
            _LOGGER.debug(
                "Effect Studio preview failed: operation=preview model=%s code=%s write_disposition=%s",
                model,
                error_code,
                write_disposition.value,
            )
        worker = self._devices.get(request.config_entry_id)
        if worker is not None and request.generation != worker.latest_accepted_generation and not storage_only:
            return
        if (
            worker is not None
            and request.generation in worker.cancelled_generations
            and phase is not PreviewPhase.CANCELLED
            and not storage_only
        ):
            return
        session = self._sessions.get(request.session_id)
        self._status_revision += 1
        status = PreviewStatus(
            request.session_id,
            request.config_entry_id,
            self._status_revision,
            request.sequence,
            phase,
            request.content_kind,
            confidence,
            error_code,
            error_message,
            write_disposition,
            request.persist_default,
            *_preview_scene_identity(request),
            request.default_action,
            storage_only,
        )
        if session is not None:
            session.latest_status = status
            session.latest_sequence_statuses[(request.config_entry_id, request.sequence)] = status
            if request.persist_default and (
                phase is PreviewPhase.WRITTEN or (phase is PreviewPhase.FAILED and error_code == "storage_failed")
            ):
                storage_status = replace(status, storage_only=True)
                if not storage_only:
                    self._status_revision += 1
                    storage_status = replace(
                        storage_status,
                        revision=self._status_revision,
                    )
                session.latest_storage_statuses[request.config_entry_id] = storage_status
        if not storage_only:
            self._device_status[request.config_entry_id] = status
        self._broadcast_status(status)

    def _broadcast_status(self, status: PreviewStatus) -> None:
        for subscriber in tuple(self._sessions.values()):
            for listener in tuple(subscriber.listeners.values()):
                try:
                    listener(status)
                except Exception:
                    _LOGGER.debug("Preview status listener failed", exc_info=True)

    def _replace_device_status(
        self,
        config_entry_id: str,
        *,
        session_id: str,
        phase: PreviewPhase,
        error_code: str | None,
        error_message: str | None = None,
        expected: PreviewStatus | None,
    ) -> None:
        latest = self._device_status.get(config_entry_id)
        if latest is None or expected is None or latest != expected:
            return
        self._status_revision += 1
        status = replace(
            latest,
            session_id=session_id,
            revision=self._status_revision,
            phase=phase,
            error_code=error_code,
            error_message=error_message,
        )
        self._device_status[config_entry_id] = status
        session = self._sessions.get(session_id)
        if session is not None:
            session.latest_status = status
            session.latest_sequence_statuses[(status.config_entry_id, status.sequence)] = status
        self._broadcast_status(status)

    def _set_health(
        self,
        config_entry_id: str,
        phase: PreviewHealthPhase,
        *,
        error_code: str | None = None,
        error_message: str | None = None,
        write_disposition: PreviewWriteDisposition = PreviewWriteDisposition.UNKNOWN,
        incident_id: str | None = None,
    ) -> PreviewHealthStatus:
        current = self._health.get(config_entry_id)
        self._health_revision += 1
        if phase is PreviewHealthPhase.HEALTHY:
            incident_id = None
            error_code = None
            error_message = None
        elif incident_id is None:
            incident_id = (
                current.incident_id if current is not None and current.incident_id is not None else str(uuid4())
            )
        health = PreviewHealthStatus(
            config_entry_id=config_entry_id,
            revision=self._health_revision,
            phase=phase,
            incident_id=incident_id,
            error_code=error_code,
            error_message=error_message,
            write_disposition=write_disposition,
            checked_at=datetime.now(UTC).isoformat(),
        )
        self._health[config_entry_id] = health
        for listener in tuple(self._health_listeners.values()):
            try:
                listener(health)
            except Exception:
                _LOGGER.debug("Preview health listener failed", exc_info=True)
        return health

    async def async_check_health(self, config_entry_id: str) -> PreviewHealthStatus:
        target = self._health_targets.get(config_entry_id)
        if target is None:
            raise PreviewError("no Live verification target is available for this device")
        current = self.health(config_entry_id)
        async with self._lock:
            worker = self._devices.get(config_entry_id)
            if worker is not None and (worker.pending is not None or worker.active is not None):
                raise PreviewError("a Live change is still in progress")
            generation = worker.latest_accepted_generation if worker is not None else 0
        self._set_health(
            config_entry_id,
            PreviewHealthPhase.CHECKING,
            error_code=current.error_code,
            error_message=current.error_message,
            write_disposition=current.write_disposition,
            incident_id=current.incident_id,
        )
        coordinator = self._loaded_coordinator(config_entry_id)
        result = await self._async_observe(
            coordinator,
            target.expectations,
        )
        if not await self._async_health_check_is_current(
            config_entry_id,
            generation,
        ):
            return self.health(config_entry_id)
        if result is True:
            self._diagnostics.record(
                DiagnosticStage.VERIFICATION,
                DiagnosticOutcome.SUCCEEDED,
                "preview_health_confirmed",
                config_entry_id=config_entry_id,
                details={"attempts": 1, "reconnected": False},
            )
            return self._set_health(
                config_entry_id,
                PreviewHealthPhase.HEALTHY,
                write_disposition=PreviewWriteDisposition.COMPLETED,
            )
        if result is None:
            self._diagnostics.record_evidence_gap(
                "preview_health_unverified",
                config_entry_id=config_entry_id,
                details={"attempts": 1, "result": "silent"},
            )
            return self._set_health(
                config_entry_id,
                current.phase,
                error_code=current.error_code,
                error_message=current.error_message,
                write_disposition=current.write_disposition,
                incident_id=current.incident_id,
            )
        error_code = "device_state_mismatch"
        error_message = "The light replied, but its state did not match the latest Live change."
        self._diagnostics.record(
            DiagnosticStage.VERIFICATION,
            DiagnosticOutcome.FAILED,
            "preview_health_unconfirmed",
            config_entry_id=config_entry_id,
            details={
                "attempts": 1,
                "reconnected": False,
                "result": "mismatch",
            },
        )
        return self._set_health(
            config_entry_id,
            PreviewHealthPhase.DEGRADED,
            error_code=error_code,
            error_message=error_message,
            write_disposition=PreviewWriteDisposition.COMPLETED,
            incident_id=current.incident_id,
        )

    async def _async_observe(
        self,
        coordinator: Any,
        expectations: Mapping[str, Any],
    ) -> bool | None:
        result = await coordinator.async_observe_effect(
            expectations,
            timeout=self._verify_timeout,
        )
        return result if result is None or isinstance(result, bool) else None

    async def _async_health_check_is_current(
        self,
        config_entry_id: str,
        generation: int,
    ) -> bool:
        async with self._lock:
            worker = self._devices.get(config_entry_id)
            return worker is None or (
                worker.latest_accepted_generation == generation and worker.pending is None and worker.active is None
            )

    async def _async_handle_hass_stop(self, _event: Event) -> None:
        await self.async_shutdown()


def _owner_key(owner: object) -> object:
    user_id = getattr(getattr(owner, "user", None), "id", None)
    return ("user", user_id) if isinstance(user_id, str) else owner


def _preview_request_key(request: _PreviewRequest) -> tuple[str, str, bool]:
    return (
        request.config_entry_id,
        request.fingerprint,
        request.persist_default,
    )


def _snapshot_fingerprint(
    model: str,
    item: LibraryItem,
    diy_code: int | None,
    destination_consent: DiyDestinationConsent | None = None,
) -> str:
    encoded = json.dumps(
        {
            "model": model,
            "content": effect_content_to_dict(item.content),
            "diy_code": diy_code,
            "destination_consent": (
                None
                if destination_consent is None
                else {
                    "destination": destination_consent.destination,
                    "route": destination_consent.route,
                    "authority": destination_consent.authority,
                    "overwrite_confirmed": True,
                }
            ),
        },
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode()
    return sha256(encoded).hexdigest()


def _required_item(request: _PreviewRequest) -> LibraryItem:
    if request.item is None:
        raise RuntimeError("snapshot preview request has no effect content")
    return request.item


def _preview_scene_identity(
    request: _PreviewRequest,
) -> tuple[int | None, int | None]:
    if request.scene is not None:
        return request.scene.entry.scene_id, request.scene.entry.effect_id
    if (
        request.item is not None
        and isinstance(request.item.content, PaletteScene | LayeredScene)
        or request.item is not None
        and isinstance(request.item.content, NativeEffect)
        and request.item.content.template is not None
        and request.item.origin.kind is not SourceKind.CATALOGUE_TEMPLATE
    ):
        template = request.item.content.template
        assert template is not None
        return template.scene_id, template.effect_id
    return None, None


def _scene_default_action(
    model: str,
    scene: Any,
    canonical_body: bytes,
    speed_index: int | None,
) -> str | None:
    if scene.scene_type == 0 or not canonical_body:
        return None
    catalogue_body, catalogue_speed = resolve_native_scene_body(scene, target=model)
    return "reset" if canonical_body == catalogue_body and speed_index == catalogue_speed else "set"


def _snapshot_default_action(item: LibraryItem, model: str, *, profile: ModelProfile | None = None) -> str | None:
    if isinstance(item.content, PaletteScene | LayeredScene) or (
        isinstance(item.content, NativeEffect)
        and item.content.template is not None
        and item.origin.kind is not SourceKind.CATALOGUE_TEMPLATE
    ):
        scene_template = item.content.template
        assert scene_template is not None
        scene = resolve_scene(
            scene_template.sku,
            scene_template.scene_id,
            scene_template.effect_id,
        )
        canonical_body, speed_index = encode_authored_scene_body(
            item.content,
            scene.entry,
        )
        return _scene_default_action(
            model,
            scene.entry,
            canonical_body,
            speed_index,
        )
    if item.origin.kind is not SourceKind.CATALOGUE_TEMPLATE or item.origin.source_id is None:
        return None
    template = validate_catalogue_template_identity(
        model,
        item.origin.source_id,
        item.content,
        profile=profile,
    )
    return "reset" if effect_content_hash(item.content) == effect_content_hash(template.content) else "set"


def _writer_disposition(writer: _PreviewWriter | None) -> PreviewWriteDisposition:
    if writer is not None and writer.completed:
        return PreviewWriteDisposition.COMPLETED
    if writer is not None and writer.started:
        return PreviewWriteDisposition.MAY_HAVE_STARTED
    return PreviewWriteDisposition.NOT_STARTED


def _install_effect_state(coordinator: Any, compiled: CompiledEffect) -> None:
    if compiled.activation_packet is None:
        return
    if compiled.selector_kind == "scene":
        coordinator.color_mode = ParsedMode.SCENE
        coordinator.effect = compiled.expected_effect
        coordinator._scene_code = compiled.diy_code
        coordinator.diy_code = None
    else:
        coordinator.color_mode = ParsedMode.DIY
        coordinator._scene_code = None
        coordinator.effect = None
        coordinator.diy_code = compiled.diy_code
    coordinator.music_mode = coordinator.video_mode = "off"


def _verification_expectations(
    coordinator: Any,
    request: _PreviewRequest,
    compiled: CompiledApplication | None,
) -> dict[str, Any] | None:
    if not coordinator.profile.can_read(ReadDomain.POWER) or not coordinator.profile.supports_color_mode_readback:
        return None
    if request.scene is not None:
        scene_code = scene_selector_code(
            coordinator.model,
            request.scene.entry,
            profile=coordinator.profile,
            authored=request.authored_palette,
        )
        scene_expectations: dict[str, Any] = {
            "is_on": True,
            "scene_code": scene_code,
        }
        if not request.authored_palette and scene_code_is_ambiguous(
            coordinator.model, scene_code, profile=coordinator.profile
        ):
            scene_expectations["effect"] = canonical_scene_key(coordinator.model, request.scene.key)
        return scene_expectations
    return None if compiled is None else compiled_observation(compiled, profile=coordinator.profile)[0]


def _confirmed_confidence(
    request: _PreviewRequest,
    compiled: CompiledApplication | None,
    coordinator: Any,
) -> ObservationConfidence:
    if request.scene is not None:
        return ObservationConfidence.ACTIVATION_MATCH
    return (
        ObservationConfidence.UNKNOWN
        if compiled is None
        else compiled_observation(compiled, profile=coordinator.profile)[1]
    )
