"""Coordinator-owned Effect Studio deployment transactions."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping, Sequence
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass, replace
from functools import partial
from typing import Any, cast
from uuid import UUID, uuid4

from homeassistant.exceptions import HomeAssistantError

from .const import ModelProfile, ReadDomain, get_profile
from .control_arbiter import ControlIntent, async_control_intent
from .coordinator import GoveeBLECoordinator
from .coordinator_base import RetainedSceneBody, SceneRouteSignature, async_prepare_effect_profile
from .coordinator_modes import ModeTransitionPurpose, SceneVerificationEvidence, scene_verification_retry_packets
from .coordinator_recovery import video_restore_target_available
from .coordinator_refresh import (
    STATIC_RECOVERY_SETTINGS,
    BlankScreenPolicy,
    RefreshRequest,
    blank_screen_policy_expectations,
    blank_screen_policy_fields,
    blank_screen_policy_from_state,
)
from .coordinator_segments import SegmentPaintRequest
from .coordinator_status import ParsedMode
from .coordinator_upload import UploadAckTimeoutError, UploadCancelledError, UploadOutcome
from .effect_active_workspace import (
    ActiveEffectWorkspace,
    ActiveEffectWorkspaceRepository,
)
from .effect_catalogue import requires_diy_destination_consent
from .effect_compiler import (
    DIY_ACK_EVIDENCE,
    ActivationMode,
    CompiledApplication,
    CompiledEffect,
    CompiledMusicProfile,
    CompiledStaticRgb,
    CompiledVideoProfile,
    bind_compiled_geometry,
    compile_application,
    pending_music_geometry,
    validate_compiled_geometry,
)
from .effect_compiler import resolve_diy_code as resolve_diy_code
from .effect_deployments import (
    DeploymentPhase,
    DeploymentRecord,
    EffectDeploymentRepository,
    ObservationConfidence,
    PriorControlState,
)
from .effect_diy_destination import DiyDestinationConsent, validate_diy_destination_consent
from .effect_domain import (
    BuiltinScene,
    EffectContent,
    LayeredEffect,
    LayeredScene,
    LibraryItem,
    MusicProfile,
    NativeEffect,
    PaletteDiyEffect,
    PaletteScene,
    RetainedSceneEffect,
)
from .effect_identity import (
    ActiveEffectHint,
    EffectDeviceCache,
    ObservedDeviceState,
    legacy_deployment_effect_signature,
)
from .effect_protocol_decoder import decode_effect_frames
from .generated_protocol_adapter import (
    build_black_border,
    build_blank_screen,
    build_hdmi_box_light,
    build_hdmi_input,
    build_hdr_contrast,
    build_power,
    build_relative_brightness,
    build_video_color_calibration,
    build_video_sensitivity,
    build_white_balance,
    build_whole_relative_brightness,
    require_profile_packet,
    upload_ack_mode,
    upload_ack_subtype,
    video_parameters_from_brightness,
)
from .music_commands import (
    MusicGeometryNotReadyError,
    music_body_parameters,
    music_body_style,
    prepare_music_profile_writes,
)
from .music_protocol import music_code_for
from .music_semantics import capture_music_parameters, music_variant
from .native_profile_controls import (
    ProfileWriter,
    _send_video_setting,
    apply_active_video_mode,
    apply_black_border,
    apply_blank_screen,
    apply_hdmi_box_light,
    apply_hdmi_input,
    apply_hdr_contrast,
    apply_relative_brightness,
    apply_video_color_calibration,
    apply_video_sensitivity,
    apply_white_balance,
    apply_whole_relative_brightness,
    async_prepare_video_mode,
    async_prepare_video_rollback_state,
    async_require_video_controls,
    async_require_video_saturation_route,
    confirmed_non_video_entry,
    inline_video_restore_controls,
)
from .scenes import canonical_scene_key, resolve_scene_identity, scene_code_is_ambiguous, scene_selector_code
from .video_applicability import (
    VideoSaturationRoute,
    requested_video_controls,
    require_video_controls,
    require_video_mode,
    video_saturation_route,
)

ACTIVATION_ATTEMPTS = 2
VERIFICATION_ATTEMPTS = 2

_LOGGER = logging.getLogger(__name__)


def _clear_active_origin_with_guard(
    clear: Callable[[], None],
    write_guard: Callable[[], None] | None,
) -> None:
    if write_guard is not None:
        write_guard()
    clear()


type _PriorEffectOrigin = tuple[ObservedDeviceState | None, ActiveEffectWorkspace | None]


def _clear_retained_scene_body(coordinator: GoveeBLECoordinator) -> None:
    clear = getattr(coordinator, "_clear_retained_scene_body", None)
    if clear is not None:
        clear()
    else:
        coordinator._retained_scene_body = None


@dataclass(frozen=True, slots=True)
class _PreparedBlankScreenPolicy:
    policy: BlankScreenPolicy
    notification_revision: int
    client: object
    subscription: object
    profile_generation: int
    authorization_generation: int

    @classmethod
    def capture(
        cls,
        coordinator: GoveeBLECoordinator,
        policy: BlankScreenPolicy,
    ) -> _PreparedBlankScreenPolicy:
        if coordinator._blank_screen_policy_revision != coordinator._blank_screen_notification_revision:
            raise ValueError("The current blank-screen policy was invalidated; refresh and retry")
        return cls(
            policy,
            coordinator._blank_screen_notification_revision,
            coordinator._client,
            coordinator._notification_token,
            coordinator._profile_generation,
            coordinator._authorization_generation,
        )

    def require_current(self, coordinator: GoveeBLECoordinator) -> None:
        if (
            coordinator._client is not self.client
            or coordinator._notification_token is not self.subscription
            or coordinator._profile_generation != self.profile_generation
            or coordinator._authorization_generation != self.authorization_generation
            or coordinator._blank_screen_notification_revision != self.notification_revision
            or coordinator._blank_screen_policy_revision != self.notification_revision
            or blank_screen_policy_from_state(coordinator.profile, coordinator) != self.policy
        ):
            raise ValueError("Blank-screen policy changed after preparation; refresh and retry")


@dataclass(frozen=True, slots=True)
class _PreparedVideoState:
    mode_packet: bytes
    mode_values: dict[str, Any]
    mode_controls: frozenset[str]
    mode_guard: Callable[[], None]
    saturation_packet: bytes | None
    blank_screen: _PreparedBlankScreenPolicy | None

    def require_current(self, coordinator: GoveeBLECoordinator) -> None:
        self.mode_guard()
        if self.blank_screen is not None:
            self.blank_screen.require_current(coordinator)


class EffectStateReadError(RuntimeError):
    """Required independent observations could not be acquired."""


class EffectRestorationError(RuntimeError):
    """The observed state cannot be restored without losing its semantics."""


@dataclass(slots=True)
class _DeploymentTransaction:
    repository: EffectDeploymentRepository
    current: DeploymentRecord
    upload_count: int
    persisted: bool = False

    async def store(self, record: DeploymentRecord, *, durable: bool = True) -> None:
        await self.repository.async_put(
            record,
            expected_version=None,
            durable=durable,
            expected_record=self.current if self.persisted else None,
        )
        self.current = record
        self.persisted = True

    async def attempt_started(self, attempt: int) -> None:
        if attempt != 1:
            await self.store(
                replace(
                    self.current,
                    phase=DeploymentPhase.UPLOADING if self.upload_count else DeploymentPhase.ACTIVATING,
                    progress_current=0,
                ),
                durable=False,
            )

    async def sequence_progress(self, index: int) -> None:
        await self.store(
            replace(
                self.current,
                phase=DeploymentPhase.ACTIVATING if index >= self.upload_count else DeploymentPhase.UPLOADING,
                progress_current=index,
            ),
            durable=False,
        )

    async def profile_progress(self, index: int) -> None:
        await self.store(replace(self.current, progress_current=index), durable=False)


async def async_preflight_compiled_profile(
    coordinator: GoveeBLECoordinator,
    compiled: CompiledVideoProfile,
    *,
    prepared_blank_screen: _PreparedBlankScreenPolicy | None = None,
) -> _PreparedVideoState:
    profile = coordinator.profile
    prepare_complete_state = profile.setting_grammar_has("deferred_scalar_readback")
    await async_require_video_controls(coordinator, requested_video_controls(compiled))
    saturation_route = await async_require_video_saturation_route(coordinator)
    require_video_mode(coordinator.profile, coordinator)
    omitted_mode_fields = tuple(
        "video_mode_saturation_byte"
        if field == "saturation"
        and profile.supports_video_saturation_register
        and saturation_route is VideoSaturationRoute.REGISTER
        else f"video_{field}"
        for field, supported in (
            ("full_screen", profile.supports_video_capture_region),
            ("saturation", profile.supports_video_saturation),
            ("sound_effects", profile.supports_video_sound_effects),
            ("sound_effects_softness", profile.supports_video_sound_effects),
        )
        if supported
        and (
            getattr(compiled, field) is None
            or field == "saturation"
            and profile.supports_video_saturation_register
            and saturation_route is VideoSaturationRoute.REGISTER
        )
    )
    if omitted_mode_fields:
        baselines = {field: coordinator._field_revisions.get(field, 0) for field in omitted_mode_fields}
        refresh = (
            coordinator.refresh_state(
                RefreshRequest(
                    refresh_all=True,
                    query_native_settings=False,
                    query_segments=False,
                    required_domains=profile.read_domains & {ReadDomain.COLOUR_MODE, ReadDomain.MODE},
                )
            )
            if profile.supports_video_saturation_register
            else coordinator.refresh_state()
        )
        refreshed = await refresh
        missing = tuple(
            field for field, baseline in baselines.items() if coordinator._field_revisions.get(field, 0) <= baseline
        )
        entry_byte_covers_missing = (
            len(missing) == 1 and missing[0] == "video_mode_saturation_byte" and confirmed_non_video_entry(coordinator)
        )
        if not refreshed or missing and not entry_byte_covers_missing:
            raise ValueError(f"Cannot preserve omitted video settings without fresh readback: {missing}")
        await async_require_video_controls(coordinator, requested_video_controls(compiled))
    refresh_display_settings = frozenset(
        setting
        for setting, requested in (
            ("white_balance", compiled.white_balance_wire is not None),
            ("video_sensitivity", compiled.video_sensitivity is not None),
            ("hdmi_input", compiled.hdmi_input is not None),
            ("hdmi_box_light", compiled.hdmi_box_light is not None),
            ("color_calibration", compiled.color_calibration is not None),
            (
                "saturation",
                compiled.saturation is not None
                and video_saturation_route(profile, coordinator) is VideoSaturationRoute.REGISTER,
            ),
            ("blank_screen", compiled.blank_screen is not None),
            ("black_border", compiled.black_border is not None),
            ("hdr_contrast", compiled.hdr is not None),
        )
        if requested
    )
    refresh_relative_brightness = compiled.relative_brightness is not None and not compiled.relative_brightness_inline
    if (
        prepare_complete_state
        and (refresh_display_settings or refresh_relative_brightness)
        and not await coordinator.refresh_state(
            RefreshRequest(
                display_settings=refresh_display_settings,
                refresh_relative_brightness=refresh_relative_brightness,
            )
        )
    ):
        raise ValueError("Could not read the current video settings before applying the profile")
    if (
        compiled.blank_screen is not None
        and compiled.blank_screen_policy is None
        and prepared_blank_screen is None
        and not prepare_complete_state
    ):
        policy_fields = blank_screen_policy_fields(profile)
        baselines = {field: coordinator._field_revisions.get(field, 0) for field in policy_fields}
        if not await coordinator.refresh_state(RefreshRequest(display_settings=frozenset({"blank_screen"}))) or any(
            coordinator._field_revisions.get(field, 0) <= revision for field, revision in baselines.items()
        ):
            raise ValueError("Blank-screen policy state has not been read freshly; refresh the device first")
    required: list[object | None] = []
    if compiled.black_border is not None:
        required.append(coordinator.black_border)
    if compiled.video_sensitivity is not None:
        required.append(coordinator.video_sensitivity)
    if compiled.hdmi_input is not None:
        required.append(coordinator.video_hdmi_input)
    if compiled.hdmi_box_light is not None:
        required.extend(
            (
                getattr(coordinator, "hdmi_box_light", None),
                getattr(coordinator, "hdmi_box_brightness", None),
                getattr(coordinator, "hdmi_box_automatic", None),
                getattr(coordinator, "hdmi_box_effect", None),
            )
        )
    if compiled.color_calibration is not None:
        required.append(coordinator.video_color_calibration)
        if len(compiled.color_calibration) == 4 and (
            coordinator.video_color_calibration is None or len(coordinator.video_color_calibration) != 4
        ):
            raise ValueError("Fresh four-channel colour calibration is required before applying red")
    if compiled.relative_brightness is not None and not compiled.relative_brightness_inline:
        required.extend(getattr(coordinator, f"relative_brightness_{zone}") for zone in profile.video_brightness_zones)
    if compiled.relative_brightness_inline:
        required.append(getattr(coordinator, "video_parameters", None))
    if (
        compiled.saturation is not None
        and video_saturation_route(profile, coordinator) is VideoSaturationRoute.REGISTER
    ):
        required.append(coordinator.video_saturation)
    if compiled.blank_screen is not None:
        required.extend(
            (
                coordinator.blank_screen,
                *(getattr(coordinator, field) for field in blank_screen_policy_fields(profile)),
            )
        )
    # Validate every packet before changing state or sending the first command.
    mode_values = {
        field: getattr(compiled, field)
        for field in ("full_screen", "saturation", "sound_effects", "sound_effects_softness")
        if getattr(compiled, field) is not None
    }
    (
        prepared_mode,
        prepared_values,
        prepared_controls,
        prepared_guard,
        saturation_packet,
    ) = await async_prepare_video_mode(
        coordinator,
        mode=compiled.mode,
        requested_values=mode_values,
        relative_brightness=compiled.relative_brightness,
    )
    require_profile_packet(prepared_mode, profile)
    if compiled.white_balance_wire is not None:
        require_profile_packet(
            build_white_balance(
                compiled.white_balance_wire[0],
                compiled.white_balance_wire[1] if len(compiled.white_balance_wire) == 2 else None,
                coordinator.model,
            ),
            profile,
        )
    if compiled.video_sensitivity is not None:
        require_profile_packet(
            build_video_sensitivity(compiled.video_sensitivity, coordinator.model, profile=profile), profile
        )
    if compiled.hdmi_input is not None:
        require_profile_packet(build_hdmi_input(compiled.hdmi_input, coordinator.model, profile=profile), profile)
    if compiled.hdmi_box_light is not None:
        require_profile_packet(
            build_hdmi_box_light(*compiled.hdmi_box_light, coordinator.model, profile=profile), profile
        )
    if compiled.color_calibration is not None:
        require_profile_packet(
            build_video_color_calibration(compiled.color_calibration, coordinator.model, profile=profile), profile
        )
    if compiled.relative_brightness is not None and not compiled.relative_brightness_inline:
        values = compiled.relative_brightness
        require_profile_packet(
            build_relative_brightness(
                values[0],
                values[1],
                values[2],
                values[3],
                coordinator.model,
                values[4] if len(values) == 6 else None,
                values[5] if len(values) == 6 else None,
            ),
            profile,
        )
    if compiled.blank_screen is not None:
        policy = (
            compiled.blank_screen_policy
            if compiled.blank_screen_policy is not None
            else blank_screen_policy_from_state(profile, coordinator)
        )
        if policy is None:
            raise ValueError("Blank-screen policy state has not been read; refresh the device first")
        packet = (
            build_blank_screen(compiled.blank_screen, coordinator.model, duration_seconds=policy)
            if isinstance(policy, int)
            else build_blank_screen(compiled.blank_screen, coordinator.model, *policy)
        )
        require_profile_packet(packet, profile)
    if compiled.black_border is not None:
        require_profile_packet(build_black_border(compiled.black_border, coordinator.model), profile)
    if compiled.hdr is not None:
        require_profile_packet(build_hdr_contrast(*compiled.hdr, coordinator.model), profile)
    if compiled.whole_relative_brightness is not None:
        require_profile_packet(
            build_whole_relative_brightness(compiled.whole_relative_brightness, coordinator.model, profile=profile),
            profile,
        )
    if prepare_complete_state and any(value is None for value in required):
        raise ValueError("The current video settings are incomplete")
    prepared_blank_screen = (
        prepared_blank_screen
        if prepared_blank_screen is not None
        else _PreparedBlankScreenPolicy.capture(
            coordinator,
            cast(
                BlankScreenPolicy,
                blank_screen_policy_from_state(profile, coordinator),
            ),
        )
        if compiled.blank_screen is not None and compiled.blank_screen_policy is None
        else None
    )
    return _PreparedVideoState(
        prepared_mode,
        prepared_values,
        prepared_controls,
        prepared_guard,
        saturation_packet,
        prepared_blank_screen,
    )


async def async_apply_compiled_profile(
    coordinator: GoveeBLECoordinator,
    compiled: CompiledMusicProfile | CompiledVideoProfile | CompiledStaticRgb,
    *,
    writer: ProfileWriter | None = None,
    verify: bool = True,
    progress: Callable[[int], Awaitable[None]] | None = None,
    on_write: Callable[[], None] | None = None,
    intent: ControlIntent = ControlIntent.APPLY,
    defer_confirmation: bool = False,
    on_blank_screen_write: Callable[[BlankScreenPolicy], None] | None = None,
    prepared_blank_screen: _PreparedBlankScreenPolicy | None = None,
    prepared_video: _PreparedVideoState | None = None,
) -> None:
    if isinstance(compiled, CompiledStaticRgb):
        if coordinator.model != compiled.model:
            raise ValueError("Static RGB target does not match coordinator")
        await coordinator.async_paint_segments(
            SegmentPaintRequest(
                compiled.groups,
                writer=writer,
                intent=intent,
                write_guard=lambda: validate_compiled_geometry(
                    compiled, coordinator.effect_authorization_profile, coordinator
                ),
                on_write=on_write,
            )
        )
        if progress is not None:
            await progress(1)
        return
    if isinstance(compiled, CompiledMusicProfile):
        if coordinator.model != compiled.model:
            raise ValueError("music profile target does not match coordinator")
        validate_compiled_geometry(compiled, coordinator.profile, coordinator)
        writes = prepare_music_profile_writes(
            compiled.model,
            compiled.mode,
            compiled.sensitivity,
            compiled.colour,
            compiled.calm,
            compiled.parameters,
            profile=coordinator.profile,
            palette=compiled.palette,
            original_body=compiled.music_body,
        )
        if tuple(packet for packet, _ in writes) != compiled.packets:
            raise ValueError("Music request changed since compilation; refresh and retry")

        await coordinator.async_write_music_sequence(
            writes,
            mode_code=music_code_for(compiled.model, compiled.mode, profile=coordinator.profile),
            physical_ic_count=compiled.physical_ic_count,
            intent=intent,
            writer=writer,
            on_write=on_write,
        )
        if progress is not None:
            await progress(1)
            if len(writes) > 2:
                await progress(2)
        return

    prepared_video = prepared_video or await async_preflight_compiled_profile(
        coordinator, compiled, prepared_blank_screen=prepared_blank_screen
    )
    prepared_video.require_current(coordinator)
    prepared_blank_screen = prepared_video.blank_screen
    profile = coordinator.profile
    underlying_writer = writer
    requested_controls = requested_video_controls(compiled)

    async def guarded_writer(
        packet: bytes,
        *,
        write_guard: Callable[[], None] | None = None,
        state_values: Mapping[str, Any] | None = None,
        expected_values: Mapping[str, Any] | None = None,
        on_write: Callable[[], None] | None = None,
        arm_packet_expectations: bool = True,
    ) -> None:
        expected_state = getattr(coordinator, "_expected_state", None)
        if defer_confirmation and state_values is not None and expected_state is not None:
            for field in state_values:
                expected_state.pop(field, None)
            if "blank_screen" in state_values:
                for field in blank_screen_policy_fields(coordinator.profile):
                    expected_state.pop(field, None)
        await _send_video_setting(
            coordinator,
            packet,
            requested_controls,
            writer=underlying_writer,
            write_guard=write_guard,
            state_values=state_values,
            expected_values=expected_values,
            on_write=on_write,
            arm_packet_expectations=(
                arm_packet_expectations
                and (
                    not defer_confirmation
                    or packet[1] != 0xA9
                    or not profile.setting_grammar_has("deferred_scalar_readback")
                )
            ),
        )

    writer = guarded_writer
    mode_values = {
        field: getattr(compiled, field)
        for field in ("full_screen", "saturation", "sound_effects", "sound_effects_softness")
        if getattr(compiled, field) is not None
    }
    active_intent = coordinator._control_arbiter.current_task_intent or intent
    async with (
        async_control_intent(coordinator, active_intent),
        coordinator.async_mode_transition(purpose=ModeTransitionPurpose.SELECTION),
    ):
        prepared_options: dict[str, Any] = (
            {"prepared": prepared_video} if profile.setting_grammar_has("deferred_scalar_readback") else {}
        )
        await apply_active_video_mode(
            coordinator,
            mode=compiled.mode,
            requested_values=mode_values,
            relative_brightness=compiled.relative_brightness,
            writer=writer,
            verify=verify,
            on_write=on_write,
            write_guard=(
                (lambda: prepared_blank_screen.require_current(coordinator))
                if prepared_blank_screen is not None
                else None
            ),
            **prepared_options,
        )
        completed = 1
        if progress is not None:
            await progress(completed)

        if compiled.white_balance_wire is not None:
            await apply_white_balance(
                coordinator,
                compiled.white_balance_wire,
                writer=writer,
                verify=verify and not defer_confirmation,
            )
            completed += 1
            if progress is not None:
                await progress(completed)

        if compiled.video_sensitivity is not None:
            await apply_video_sensitivity(
                coordinator,
                compiled.video_sensitivity,
                writer=writer,
                verify=verify and not defer_confirmation,
            )
            completed += 1
            if progress is not None:
                await progress(completed)

        if compiled.hdmi_input is not None:
            await apply_hdmi_input(
                coordinator, compiled.hdmi_input, writer=writer, verify=verify and not defer_confirmation
            )
            completed += 1
            if progress is not None:
                await progress(completed)

        if compiled.hdmi_box_light is not None:
            await apply_hdmi_box_light(
                coordinator, compiled.hdmi_box_light, writer=writer, verify=verify and not defer_confirmation
            )
            completed += 1
            if progress is not None:
                await progress(completed)

        if compiled.color_calibration is not None:
            await apply_video_color_calibration(
                coordinator,
                compiled.color_calibration,
                writer=writer,
                verify=verify and not defer_confirmation,
            )
            completed += 1
            if progress is not None:
                await progress(completed)

        if compiled.relative_brightness is not None and not compiled.relative_brightness_inline:
            await apply_relative_brightness(
                coordinator,
                compiled.relative_brightness,
                writer=writer,
                verify=verify and not defer_confirmation,
            )
            completed += 1
            if progress is not None:
                await progress(completed)

        if compiled.whole_relative_brightness is not None:
            await apply_whole_relative_brightness(
                coordinator,
                compiled.whole_relative_brightness,
                writer=writer,
                verify=verify and not defer_confirmation,
            )
            completed += 1
            if progress is not None:
                await progress(completed)

        if compiled.blank_screen is not None:
            policy_options: dict[str, Any] = {}
            policy = compiled.blank_screen_policy
            if (
                policy is None
                and prepared_blank_screen is not None
                and profile.setting_grammar_has("deferred_scalar_readback")
            ):
                policy = prepared_blank_screen.policy
            if policy is not None:
                policy_options["policy"] = policy
                policy_options["write_guard"] = (
                    (lambda: prepared_blank_screen.require_current(coordinator))
                    if prepared_blank_screen is not None
                    else None
                )
            if on_blank_screen_write is not None:
                policy_options["on_write"] = on_blank_screen_write
            await apply_blank_screen(
                coordinator,
                compiled.blank_screen,
                writer=writer,
                verify=verify and not defer_confirmation,
                **policy_options,
            )
            completed += 1
            if progress is not None:
                await progress(completed)

        if compiled.black_border is not None:
            await apply_black_border(
                coordinator, compiled.black_border, writer=writer, verify=verify and not defer_confirmation
            )
            completed += 1
            if progress is not None:
                await progress(completed)
        if compiled.hdr is not None:
            await apply_hdr_contrast(
                coordinator, *compiled.hdr, writer=writer, verify=verify and not defer_confirmation
            )
            completed += 1
            if progress is not None:
                await progress(completed)


async def async_prepare_application(
    coordinator: GoveeBLECoordinator,
    item: LibraryItem,
    *,
    diy_code: int | None = None,
    destination_consent: DiyDestinationConsent | None = None,
    intent: ControlIntent = ControlIntent.APPLY,
    qualify_music_geometry: bool = True,
) -> CompiledApplication:
    profile = await async_prepare_effect_profile(coordinator, intent=intent, content=item.content)
    if (
        qualify_music_geometry
        and profile.physical_ic_count is None
        and pending_music_geometry(item, coordinator.model, coordinator.profile)
    ):
        async with async_control_intent(coordinator, intent):
            try:
                async with coordinator.async_mask_transaction():
                    profile = coordinator.effect_authorization_profile
            except ValueError as error:
                raise MusicGeometryNotReadyError from error
    resolved = resolve_diy_code(item, diy_code, model=coordinator.model, profile=profile)
    compiled = compile_application(item, coordinator.model, diy_code=resolved, profile=profile)
    compiled = bind_compiled_geometry(compiled, coordinator)
    if isinstance(compiled, CompiledEffect) and DIY_ACK_EVIDENCE in compiled.evidence_codes:
        index = len(compiled.upload_packets) - 1
        upload_ack_subtype(compiled.upload_packets, index, coordinator.model, profile=profile)
        upload_ack_mode(compiled.upload_packets, index, coordinator.model, profile=profile)
    if isinstance(compiled, CompiledVideoProfile):
        await async_require_video_controls(coordinator, requested_video_controls(compiled), intent=intent)
        require_video_mode(coordinator.profile, coordinator)
    validate_diy_destination_consent(coordinator, compiled, destination_consent)
    return compiled


@dataclass(frozen=True, slots=True)
class _LibraryApplicationResult:
    record: DeploymentRecord
    workspace: ActiveEffectWorkspace | None
    still_active: bool


class EffectDeploymentEngine:
    """Apply immutable definitions through one coordinator transaction."""

    def __init__(
        self,
        deployments: EffectDeploymentRepository,
        device_cache: EffectDeviceCache | None = None,
        active_workspaces: ActiveEffectWorkspaceRepository | None = None,
    ) -> None:
        self._deployments = deployments
        self._device_cache = device_cache
        self._active_workspaces = active_workspaces
        self._operation_locks_guard = asyncio.Lock()
        self._operation_locks: dict[UUID, asyncio.Lock] = {}
        self._operation_lock_users: dict[UUID, int] = {}

    def clear_active_origin(self, config_entry_id: str) -> None:
        if self._device_cache is not None:
            self._device_cache.clear_active_effect(config_entry_id)
        if self._active_workspaces is not None:
            self._active_workspaces.clear(config_entry_id)

    async def _apply_library_item(
        self,
        coordinator: GoveeBLECoordinator,
        item: LibraryItem,
        *,
        config_entry_id: str,
        updated_at: str,
        diy_code: int | None,
        operation_id: UUID | None,
        source_kind: str,
        compiled: CompiledApplication | None,
        destination_consent: DiyDestinationConsent | None = None,
        write_guard: Callable[[], None] | None = None,
        purpose: ModeTransitionPurpose = ModeTransitionPurpose.SELECTION,
        prepared_video: _PreparedVideoState | None = None,
    ) -> _LibraryApplicationResult:
        if compiled is None:
            compiled = await async_prepare_application(
                coordinator,
                item,
                diy_code=diy_code,
                destination_consent=destination_consent,
                qualify_music_geometry=purpose is not ModeTransitionPurpose.PREVIEW,
            )
        if (compiled.item_id, compiled.item_version, compiled.model) != (str(item.id), item.version, coordinator.model):
            raise ValueError("Prepared application does not match its item and device")
        if diy_code is not None and compiled.diy_code != diy_code:
            raise ValueError("Prepared application does not match its requested selector")
        validate_diy_destination_consent(
            coordinator,
            compiled,
            destination_consent,
            config_entry_id=config_entry_id,
        )
        validate_compiled_geometry(compiled, coordinator.effect_authorization_profile, coordinator)
        record = self._new_record(
            compiled,
            config_entry_id=config_entry_id,
            updated_at=updated_at,
            operation_id=operation_id,
            source_item=item,
            source_kind=source_kind,
        )
        workspace = None
        if source_kind == "snapshot" and self._active_workspaces is not None:
            signature = observable_signature_for_compiled(compiled)
            if signature is not None:
                workspace = ActiveEffectWorkspace(
                    config_entry_id=config_entry_id,
                    model=coordinator.model,
                    selector_label=item.name,
                    content=_active_workspace_content(
                        item.content,
                        compiled,
                        profile=coordinator.effect_authorization_profile,
                    ),
                    origin=item.origin,
                    observable_signature=signature,
                    updated_at=updated_at,
                    generation=self._active_workspaces.next_generation(),
                )
                self._active_workspaces.validate(workspace)
        result, still_active = await self._async_apply(
            coordinator,
            compiled,
            record,
            purpose=purpose,
            write_guard=write_guard,
            destination_consent=destination_consent,
            prepared_video=prepared_video,
        )
        return _LibraryApplicationResult(result, workspace, still_active)

    async def async_apply_saved(
        self,
        coordinator: GoveeBLECoordinator,
        item: LibraryItem,
        *,
        config_entry_id: str,
        updated_at: str,
        diy_code: int | None = None,
        operation_id: UUID | None = None,
        compiled: CompiledApplication | None = None,
        destination_consent: DiyDestinationConsent | None = None,
        write_guard: Callable[[], None] | None = None,
        live: bool = False,
        prepared_video: _PreparedVideoState | None = None,
    ) -> DeploymentRecord:
        applied = await self._apply_library_item(
            coordinator,
            item,
            config_entry_id=config_entry_id,
            updated_at=updated_at,
            diy_code=diy_code,
            operation_id=operation_id,
            source_kind="saved_effect",
            compiled=compiled,
            write_guard=write_guard,
            destination_consent=destination_consent,
            purpose=ModeTransitionPurpose.PREVIEW if live else ModeTransitionPurpose.SELECTION,
            prepared_video=prepared_video,
        )
        result = applied.record
        write_only_completed = (
            not coordinator.profile.supports_color_mode_readback
            and result.phase is DeploymentPhase.UNCERTAIN
            and result.error_code == "device_state_unconfirmed"
        )
        if result.phase in {DeploymentPhase.CONFIRMED, DeploymentPhase.APPLIED} or write_only_completed:
            if self._active_workspaces is not None and (applied.still_active or write_only_completed):
                self._active_workspaces.clear(config_entry_id)
            if write_only_completed:
                self._reconcile_observation(
                    coordinator,
                    config_entry_id=config_entry_id,
                    observed_at=updated_at,
                    refreshed=False,
                    matched_record=result,
                )
            self._publish_coordinator_state(coordinator)
        return result

    async def async_apply_snapshot(
        self,
        coordinator: GoveeBLECoordinator,
        item: LibraryItem,
        *,
        config_entry_id: str,
        updated_at: str,
        diy_code: int | None = None,
        operation_id: UUID | None = None,
        compiled: CompiledApplication | None = None,
        destination_consent: DiyDestinationConsent | None = None,
        write_guard: Callable[[], None] | None = None,
    ) -> DeploymentRecord:
        applied = await self._apply_library_item(
            coordinator,
            item,
            config_entry_id=config_entry_id,
            updated_at=updated_at,
            diy_code=diy_code,
            operation_id=operation_id,
            source_kind="snapshot",
            compiled=compiled,
            write_guard=write_guard,
            destination_consent=destination_consent,
        )
        result, workspace = applied.record, applied.workspace
        write_only_completed = (
            not coordinator.profile.supports_color_mode_readback
            and result.phase is DeploymentPhase.UNCERTAIN
            and result.error_code == "device_state_unconfirmed"
        )
        write_only_completed |= (
            result.phase is DeploymentPhase.APPLIED
            and result.verification_confidence is ObservationConfidence.WRITE_COMPLETED
            and applied.still_active
        )
        if (result.phase is DeploymentPhase.CONFIRMED and applied.still_active) or write_only_completed:
            if self._active_workspaces is not None and workspace is not None:
                try:
                    self._active_workspaces.set(
                        replace(
                            workspace,
                            confidence=(
                                ObservationConfidence.WRITE_COMPLETED
                                if write_only_completed
                                else result.verification_confidence
                            ),
                        )
                    )
                except Exception:
                    completed = result
                    result = replace(result, error_code="workspace_storage_failed")
                    await self._deployments.async_put(result, expected_version=None, expected_record=completed)
            if write_only_completed:
                self._reconcile_observation(
                    coordinator,
                    config_entry_id=config_entry_id,
                    observed_at=updated_at,
                    refreshed=False,
                )
            self._publish_coordinator_state(coordinator)
        return result

    async def async_reconcile(
        self,
        coordinator: GoveeBLECoordinator,
        *,
        config_entry_id: str,
        observed_at: str,
    ) -> ObservedDeviceState:
        async with async_control_intent(
            coordinator,
            ControlIntent.BACKGROUND,
        ):
            refreshed = await self._async_refresh_for_reconciliation(coordinator)
            return self.reconcile_current(
                coordinator,
                config_entry_id=config_entry_id,
                observed_at=observed_at,
                refreshed=refreshed,
            )

    def reconcile_current(
        self,
        coordinator: GoveeBLECoordinator,
        *,
        config_entry_id: str,
        observed_at: str,
        refreshed: bool,
        matched_record: DeploymentRecord | None = None,
    ) -> ObservedDeviceState:
        return self._reconcile_observation(
            coordinator,
            config_entry_id=config_entry_id,
            observed_at=observed_at,
            refreshed=refreshed,
            matched_record=matched_record,
        )

    def _new_record(
        self,
        compiled: CompiledApplication,
        *,
        config_entry_id: str,
        updated_at: str,
        operation_id: UUID | None,
        source_item: LibraryItem,
        source_kind: str,
    ) -> DeploymentRecord:
        if isinstance(compiled, CompiledEffect):
            target_mode = compiled.activation_mode.value
            target_effect = compiled.expected_effect
            evidence_codes = compiled.evidence_codes
        elif isinstance(compiled, CompiledStaticRgb):
            target_mode, target_effect, evidence_codes = "colour", None, ()
        else:
            target_mode = "music" if isinstance(compiled, CompiledMusicProfile) else "video"
            target_effect = None
            evidence_codes = ()
        return DeploymentRecord(
            operation_id=operation_id or uuid4(),
            config_entry_id=config_entry_id,
            diy_code=compiled.diy_code,
            content_kind=compiled.content_kind,
            phase=DeploymentPhase.COMPILING,
            compiler_version=compiled.compiler_version,
            artifact_sha256=compiled.artifact_sha256,
            updated_at=updated_at,
            target_mode=target_mode,
            target_effect=target_effect,
            target_model=compiled.model,
            observable_signature=observable_signature_for_compiled(compiled),
            evidence_codes=evidence_codes,
            source_kind=source_kind,
            selector_label=source_item.name,
            source_origin_kind=source_item.origin.kind.value,
            source_origin_id=source_item.origin.source_id,
            source_content_hash=source_item.content_hash,
            item_id=source_item.id if source_kind == "saved_effect" else None,
            item_version=source_item.version if source_kind == "saved_effect" else None,
            progress_total=compiled.progress_total,
        )

    async def _async_apply(
        self,
        coordinator: GoveeBLECoordinator,
        compiled: CompiledApplication,
        record: DeploymentRecord,
        *,
        purpose: ModeTransitionPurpose = ModeTransitionPurpose.SELECTION,
        write_guard: Callable[[], None] | None = None,
        destination_consent: DiyDestinationConsent | None = None,
        prepared_video: _PreparedVideoState | None = None,
    ) -> tuple[DeploymentRecord, bool]:
        async with self._operation_lock(record.operation_id):
            return await self._async_apply_serialised(
                coordinator,
                compiled,
                record,
                purpose=purpose,
                write_guard=write_guard,
                destination_consent=destination_consent,
                prepared_video=prepared_video,
            )

    async def _async_apply_serialised(
        self,
        coordinator: GoveeBLECoordinator,
        compiled: CompiledApplication,
        record: DeploymentRecord,
        *,
        purpose: ModeTransitionPurpose = ModeTransitionPurpose.SELECTION,
        write_guard: Callable[[], None] | None = None,
        destination_consent: DiyDestinationConsent | None = None,
        prepared_video: _PreparedVideoState | None = None,
    ) -> tuple[DeploymentRecord, bool]:
        if existing := self._deployments.get_optional(record.operation_id):
            if (
                existing.config_entry_id == record.config_entry_id
                and existing.artifact_sha256 == record.artifact_sha256
                and existing.phase in {DeploymentPhase.CONFIRMED, DeploymentPhase.APPLIED}
            ):
                return existing, _activation_matches(coordinator, existing)
            raise RuntimeError(
                f"deployment operation {record.operation_id} already exists in phase {existing.phase.value}"
            )
        validate_diy_destination_consent(
            coordinator,
            compiled,
            destination_consent,
            config_entry_id=record.config_entry_id,
        )
        transaction = _DeploymentTransaction(
            self._deployments, record, len(compiled.upload_packets) if isinstance(compiled, CompiledEffect) else 0
        )
        if isinstance(compiled, CompiledStaticRgb):
            if write_guard is not None:
                write_guard()
            async with (
                async_control_intent(coordinator, ControlIntent.APPLY),
                coordinator.async_mode_transition(),
            ):
                await transaction.store(record)
                try:

                    def clear_static_origin() -> None:
                        _clear_retained_scene_body(coordinator)
                        self.clear_active_origin(record.config_entry_id)

                    await async_apply_compiled_profile(
                        coordinator,
                        compiled,
                        on_write=clear_static_origin,
                    )
                except BaseException:
                    try:
                        await transaction.store(
                            replace(transaction.current, phase=DeploymentPhase.FAILED, error_code="static_apply_failed")
                        )
                    except Exception as error:
                        _LOGGER.warning(
                            "Static RGB failure persistence failed for %s (%s)", coordinator.model, type(error).__name__
                        )
                    raise
                static_confirmed = static_rgb_matches(coordinator, compiled) is True
                result = replace(
                    transaction.current,
                    phase=DeploymentPhase.CONFIRMED if static_confirmed else DeploymentPhase.APPLIED,
                    progress_current=compiled.progress_total,
                    verification_confidence=(
                        ObservationConfidence.SETTINGS_MATCH
                        if static_confirmed
                        else ObservationConfidence.WRITE_COMPLETED
                    ),
                )
                await transaction.store(result)
                still_active = static_rgb_matches(coordinator, compiled) is True
                self._reconcile_observation(
                    coordinator,
                    config_entry_id=record.config_entry_id,
                    observed_at=record.updated_at,
                    refreshed=still_active,
                )
                return result, still_active
        lock_acquired = False
        prior_origin: _PriorEffectOrigin | None = None
        try:
            async with AsyncExitStack() as ownership:
                await ownership.enter_async_context(async_control_intent(coordinator, ControlIntent.APPLY))
                if coordinator.profile.configured_string_counts and hasattr(coordinator, "_reserve_geometry_read"):
                    ownership.enter_context(coordinator._reserve_geometry_read())
                    await ownership.enter_async_context(coordinator.async_mask_transaction())
                transition = await ownership.enter_async_context(
                    coordinator.async_mode_transition(
                        purpose=ModeTransitionPurpose.PREVIEW if purpose is ModeTransitionPurpose.PREVIEW else None
                    )
                )
                lock_acquired = True
                # APPLY excludes other control owners; queries never increment this counter.
                write_baseline = getattr(coordinator, "control_write_attempts", None)

                def writes_attempted() -> bool | None:
                    if type(write_baseline) is not int:
                        return None
                    return coordinator.control_write_attempts != write_baseline

                try:
                    # Admit APPLY before persistence yields, so later previews remain newer.
                    await transaction.store(record)
                    if isinstance(compiled, CompiledVideoProfile):
                        require_video_mode(coordinator.profile, coordinator)
                        require_video_controls(coordinator.profile, coordinator, requested_video_controls(compiled))
                        if prepared_video is None and coordinator.profile.setting_grammar_has(
                            "deferred_scalar_readback"
                        ):
                            prepared_video = await async_preflight_compiled_profile(coordinator, compiled)
                    refreshed, prepared_blank_screen = await self._async_prepare_prior_state(
                        coordinator, compiled, prepared_video=prepared_video
                    )
                    if isinstance(compiled, CompiledVideoProfile) and prepared_video is not None:
                        assert prepared_video is not None
                        prepared_blank_screen = prepared_video.blank_screen
                    validate_diy_destination_consent(
                        coordinator,
                        compiled,
                        destination_consent,
                        config_entry_id=record.config_entry_id,
                    )
                    validate_compiled_geometry(compiled, coordinator.effect_authorization_profile, coordinator)
                    retained_scene_candidate: RetainedSceneBody | None = None
                    if isinstance(compiled, CompiledEffect):
                        profile = coordinator.profile
                        shared_selectors = {
                            selector
                            for _name, _subtype, selector in (
                                *profile.shared_scene_carriers,
                                *profile.workshop_carriers,
                            )
                        }
                        if (
                            compiled.content_kind == "scene_builtin"
                            and compiled.upload_packets
                            and compiled.scene_entry is not None
                            and compiled.diy_code is not None
                            and compiled.expected_effect is not None
                            and not scene_code_is_ambiguous(compiled.model, compiled.diy_code, profile=profile)
                            and compiled.diy_code not in shared_selectors
                            and coordinator._notification_token is not None
                        ):
                            from .native_scenes import resolve_native_scene_body

                            canonical_body, resolved_speed = resolve_native_scene_body(
                                compiled.scene_entry,
                                speed_index=compiled.scene_speed_index,
                                target=compiled.model,
                            )
                            route_signature: SceneRouteSignature = (
                                profile.command_grammar,
                                profile.effect_grammar,
                                profile.selector_only_scene_bits,
                                None,
                            )
                            retained_scene_candidate = RetainedSceneBody(
                                selector=compiled.diy_code,
                                scene_key=compiled.expected_effect,
                                scene_id=compiled.scene_entry.scene_id,
                                effect_id=compiled.scene_entry.effect_id,
                                canonical_body=canonical_body,
                                speed_index=resolved_speed,
                                authored_palette=False,
                                packets=compiled.packets,
                                subscription=coordinator._notification_token,
                                profile_generation=coordinator._profile_generation,
                                route_signature=route_signature,
                                physical_ic_count=profile.physical_ic_count,
                                rgbic_scene_v0=profile.rgbic_scene_v0,
                            )
                    await coordinator.async_admit_effect_selection()
                    self._reconcile_observation(
                        coordinator,
                        config_entry_id=record.config_entry_id,
                        observed_at=record.updated_at,
                        refreshed=refreshed,
                    )
                    prior_origin = (
                        self._device_cache.get(record.config_entry_id) if self._device_cache is not None else None,
                        self._active_workspaces.get(record.config_entry_id)
                        if self._active_workspaces is not None
                        else None,
                    )
                    prior_state = self._capture_prior_state(
                        coordinator,
                        config_entry_id=transaction.current.config_entry_id,
                    )
                    if isinstance(compiled, CompiledVideoProfile):
                        prior_state = replace(
                            prior_state,
                            video_saturation_register=(
                                coordinator.video_saturation
                                if prepared_video is not None and prepared_video.saturation_packet is not None
                                else prior_state.video_saturation_register
                            ),
                            video_restore_controls=tuple(
                                sorted(
                                    requested_video_controls(compiled)
                                    | ({"blank_screen_policy"} if compiled.blank_screen_policy is not None else set())
                                    | (
                                        {"color_calibration_red"}
                                        if compiled.color_calibration is not None
                                        and len(compiled.color_calibration) == 4
                                        else set()
                                    )
                                )
                            ),
                        )
                    else:
                        if prior_state.mode == "video":
                            try:
                                await async_prepare_video_rollback_state(coordinator)
                            except ValueError as exc:
                                raise EffectRestorationError(str(exc)) from exc
                            prior_state = self._capture_prior_state(
                                coordinator,
                                config_entry_id=transaction.current.config_entry_id,
                            )
                        prior_state = replace(
                            prior_state,
                            video_restore_controls=(
                                tuple(sorted(inline_video_restore_controls(coordinator.profile, coordinator)))
                                if prior_state.mode == "video"
                                else ()
                            ),
                        )
                    if not video_restore_target_available(coordinator.profile, prior_state):
                        raise EffectRestorationError("Video recovery target has an invalid retained softness")
                    await transaction.store(replace(transaction.current, prior_state=prior_state))
                    await transaction.store(replace(transaction.current, phase=DeploymentPhase.UPLOADING))
                    written_blank_screen_policy: BlankScreenPolicy | None = None
                    if isinstance(compiled, CompiledEffect):
                        if compiled.activation_packet is None:
                            raise RuntimeError("compiled activation verification has no activation packet")

                        def validate_effect_write() -> None:
                            if write_guard is not None:
                                write_guard()
                            validate_compiled_geometry(compiled, coordinator.effect_authorization_profile, coordinator)
                            validate_diy_destination_consent(coordinator, compiled, destination_consent)

                        if not coordinator.is_on:
                            await coordinator.send_command(
                                build_power(True, coordinator.model),
                                write_guard=validate_effect_write,
                            )
                            coordinator.is_on = True
                        upload_count = len(compiled.upload_packets)

                        if upload_count == 0:
                            await transaction.store(replace(transaction.current, phase=DeploymentPhase.ACTIVATING))
                        ack_options: dict[str, Any] = {}
                        if DIY_ACK_EVIDENCE in compiled.evidence_codes:
                            ack_options = {"require_upload_ack": True, "upload_ack_index": upload_count - 1}
                        a1_activation = compiled.activation_packet if compiled.upload_transport == "a1_02" else None
                        if a1_activation is not None:

                            async def before_final() -> None:
                                validate_effect_write()

                            ack_options.update(final_packet=a1_activation, before_final=before_final)

                        def upload_started(index: int) -> None:
                            if index != 0 or not compiled.upload_packets:
                                return
                            if self._active_workspaces is not None:
                                workspace = self._active_workspaces.get(record.config_entry_id)
                                if (
                                    workspace is not None
                                    and workspace.observable_signature == record.observable_signature
                                ):
                                    self.clear_active_origin(record.config_entry_id)

                        def effect_packet_guard(index: int) -> None:
                            if index == 0:
                                _clear_retained_scene_body(coordinator)

                        await coordinator.async_write_effect_sequence(
                            compiled.upload_packets if a1_activation is not None else compiled.packets,
                            intent=ControlIntent.APPLY,
                            attempt_started=transaction.attempt_started,
                            progress=transaction.sequence_progress,
                            write_guard=validate_effect_write,
                            packet_write_guard=effect_packet_guard,
                            packet_on_write=upload_started,
                            **ack_options,
                        )
                        if compiled_observation(compiled, profile=coordinator.profile)[0] is None:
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
                    else:
                        defer_profile_confirmation = (
                            isinstance(compiled, CompiledVideoProfile)
                            and compiled_observation(compiled, profile=coordinator.profile)[1]
                            is ObservationConfidence.SETTINGS_MATCH
                        )
                        written_blank_screen_policy = await self._async_apply_profile(
                            coordinator,
                            compiled,
                            transaction,
                            write_guard=write_guard,
                            defer_confirmation=defer_profile_confirmation,
                            bind_blank_screen_policy=defer_profile_confirmation,
                            prepared_blank_screen=prepared_blank_screen,
                            prepared_video=prepared_video,
                        )

                    transition.require_current()
                    confirmed = None
                    confidence = ObservationConfidence.WRITE_COMPLETED
                    if compiled_observation(compiled, profile=coordinator.profile)[0] is not None:
                        await transaction.store(replace(transaction.current, phase=DeploymentPhase.VERIFYING))
                        confirmed, confidence = await self._async_verify(
                            coordinator,
                            compiled,
                            transaction,
                            transition.current,
                            written_blank_screen_policy=written_blank_screen_policy,
                            prepared_blank_screen=prepared_blank_screen,
                            prepared_video=prepared_video,
                            write_guard=(
                                validate_effect_write if isinstance(compiled, CompiledEffect) else write_guard
                            ),
                        )
                        if confirmed is False or not transition.current():
                            final = await self._async_finish_failure(
                                coordinator,
                                transaction.current,
                                error_code="device_state_unconfirmed",
                                writes_attempted=writes_attempted(),
                                prior_origin=prior_origin,
                            )
                            return final, False
                        if confirmed is None:
                            uncertain = replace(
                                transaction.current,
                                phase=DeploymentPhase.UNCERTAIN,
                                error_code="device_state_unconfirmed",
                                verification_confidence=ObservationConfidence.UNKNOWN,
                            )
                            await transaction.store(uncertain)
                            self._reconcile_observation(
                                coordinator,
                                config_entry_id=record.config_entry_id,
                                observed_at=record.updated_at,
                                refreshed=False,
                            )
                            self._publish_coordinator_state(coordinator)
                            return uncertain, False
                    if retained_scene_candidate is not None:
                        coordinator._retained_scene_body = retained_scene_candidate
                    completed = replace(
                        transaction.current,
                        phase=DeploymentPhase.CONFIRMED if confirmed else DeploymentPhase.APPLIED,
                        error_code=None,
                        verification_confidence=confidence if confirmed else ObservationConfidence.WRITE_COMPLETED,
                    )
                    await transaction.store(completed)
                    still_active = transition.current()
                    self._reconcile_observation(
                        coordinator,
                        config_entry_id=record.config_entry_id,
                        observed_at=record.updated_at,
                        refreshed=confirmed is True and still_active,
                        matched_record=completed,
                        match_current=still_active,
                    )
                    return completed, still_active
                except asyncio.CancelledError as error:
                    await self._async_finish_failure_while_locked_best_effort(
                        coordinator,
                        transaction.current,
                        error_code=(
                            error.outcome if isinstance(error, UploadCancelledError) else "operation_cancelled"
                        ),
                        writes_attempted=writes_attempted(),
                        prior_origin=prior_origin,
                    )
                    raise
                except Exception as error:
                    await self._async_finish_failure_while_locked_best_effort(
                        coordinator,
                        transaction.current,
                        error_code=(
                            error.outcome
                            if isinstance(error, UploadAckTimeoutError) and error.before_activation
                            else "deployment_failed"
                        ),
                        writes_attempted=writes_attempted(),
                        prior_origin=prior_origin,
                    )
                    raise
        except asyncio.CancelledError:
            if not lock_acquired:
                await self._async_finish_failure_best_effort(
                    coordinator,
                    transaction.current,
                    error_code="operation_cancelled",
                )
            raise
        except Exception:
            if not lock_acquired:
                await self._async_finish_failure_best_effort(
                    coordinator,
                    transaction.current,
                    error_code="deployment_failed",
                )
            raise

    @asynccontextmanager
    async def _operation_lock(self, operation_id: UUID) -> AsyncIterator[None]:
        async with self._operation_locks_guard:
            lock = self._operation_locks.setdefault(operation_id, asyncio.Lock())
            self._operation_lock_users[operation_id] = self._operation_lock_users.get(operation_id, 0) + 1
        try:
            async with lock:
                yield
        finally:
            async with self._operation_locks_guard:
                remaining = self._operation_lock_users[operation_id] - 1
                if remaining:
                    self._operation_lock_users[operation_id] = remaining
                else:
                    self._operation_lock_users.pop(operation_id, None)
                    self._operation_locks.pop(operation_id, None)

    async def _async_activate(
        self,
        coordinator: GoveeBLECoordinator,
        compiled: CompiledEffect,
        write_guard: Callable[[], None] | None = None,
    ) -> None:
        for attempt in range(ACTIVATION_ATTEMPTS):
            try:
                if write_guard is not None:
                    write_guard()
                assert compiled.activation_packet is not None

                def activation_guard() -> None:
                    validate_compiled_geometry(compiled, coordinator.effect_authorization_profile, coordinator)
                    if write_guard is not None:
                        write_guard()

                await coordinator.send_command(
                    compiled.activation_packet,
                    write_guard=activation_guard,
                )
                return
            except Exception:
                if attempt + 1 == ACTIVATION_ATTEMPTS:
                    raise

    async def _async_apply_profile(
        self,
        coordinator: GoveeBLECoordinator,
        compiled: CompiledMusicProfile | CompiledVideoProfile,
        transaction: _DeploymentTransaction,
        *,
        verify: bool = True,
        write_guard: Callable[[], None] | None = None,
        defer_confirmation: bool = False,
        bind_blank_screen_policy: bool = False,
        prepared_blank_screen: _PreparedBlankScreenPolicy | None = None,
        prepared_video: _PreparedVideoState | None = None,
    ) -> BlankScreenPolicy | None:
        written_policy: BlankScreenPolicy | None = None
        if write_guard is not None:
            write_guard()

        def capture_blank_screen_policy(policy: BlankScreenPolicy) -> None:
            nonlocal written_policy
            written_policy = policy

        def clear_profile_origin() -> None:
            _clear_retained_scene_body(coordinator)
            _clear_active_origin_with_guard(
                partial(self.clear_active_origin, transaction.current.config_entry_id),
                write_guard,
            )

        await async_apply_compiled_profile(
            coordinator,
            compiled,
            progress=transaction.profile_progress,
            on_write=clear_profile_origin,
            verify=verify,
            defer_confirmation=defer_confirmation,
            on_blank_screen_write=capture_blank_screen_policy if bind_blank_screen_policy else None,
            prepared_blank_screen=prepared_blank_screen,
            prepared_video=prepared_video,
        )
        return written_policy

    async def _async_verify(
        self,
        coordinator: GoveeBLECoordinator,
        compiled: CompiledApplication,
        transaction: _DeploymentTransaction,
        current: Callable[[], bool],
        *,
        written_blank_screen_policy: BlankScreenPolicy | None = None,
        prepared_blank_screen: _PreparedBlankScreenPolicy | None = None,
        prepared_video: _PreparedVideoState | None = None,
        write_guard: Callable[[], None] | None = None,
    ) -> tuple[bool | None, ObservationConfidence]:
        if isinstance(compiled, CompiledStaticRgb):
            return static_rgb_matches(coordinator, compiled), ObservationConfidence.SETTINGS_MATCH
        expectations, confidence = compiled_observation(compiled, profile=coordinator.profile)
        if expectations is None:
            return None, ObservationConfidence.UNKNOWN
        if not isinstance(compiled, CompiledEffect):
            return await self._async_verify_profile(
                coordinator,
                compiled,
                transaction,
                current,
                written_blank_screen_policy=written_blank_screen_policy,
                prepared_blank_screen=prepared_blank_screen,
                prepared_video=prepared_video,
                write_guard=write_guard,
            )
        if compiled.activation_packet is None:
            raise RuntimeError("compiled activation verification has no activation packet")
        refreshed = None
        for attempt in range(VERIFICATION_ATTEMPTS):
            # Suppressed or missing readback does not spend an activation retry.
            verification_evidence = None
            for observation in range(VERIFICATION_ATTEMPTS):
                try:
                    verification_evidence = SceneVerificationEvidence.capture(coordinator)
                    candidate = await coordinator.async_observe_effect(expectations, timeout=4.0)
                except Exception:
                    if observation + 1 == VERIFICATION_ATTEMPTS:
                        raise
                    continue
                if candidate is not None:
                    refreshed = candidate
                    break
            if refreshed is True:
                return True, confidence
            if refreshed is not False or attempt + 1 == VERIFICATION_ATTEMPTS or not current():
                break
            await transaction.store(replace(transaction.current, phase=DeploymentPhase.ACTIVATING))
            retry_packets = scene_verification_retry_packets(
                coordinator,
                observed=refreshed,
                selector=compiled.diy_code or 0,
                upload_packets=compiled.upload_packets,
                activation_packet=compiled.activation_packet,
                upload_transport=compiled.upload_transport,
                selector_kind=compiled.selector_kind,
                upload_acknowledged=DIY_ACK_EVIDENCE in compiled.evidence_codes,
                catalogue_scene=compiled.content_kind == "scene_builtin",
                verification_evidence=verification_evidence,
            )
            if len(retry_packets) == 1:
                await self._async_activate(coordinator, compiled, write_guard)
            elif retry_packets:
                assert verification_evidence is not None

                def replay_guard(evidence: SceneVerificationEvidence = verification_evidence) -> None:
                    if write_guard is not None:
                        write_guard()
                    evidence.require_current(coordinator)

                await coordinator.async_write_effect_sequence(
                    retry_packets,
                    intent=ControlIntent.APPLY,
                    write_guard=replay_guard,
                    retry_allowed=lambda: False,
                    packet_write_guard=lambda _index: _clear_retained_scene_body(coordinator),
                )
            else:
                break
            await transaction.store(replace(transaction.current, phase=DeploymentPhase.VERIFYING))
        return refreshed, ObservationConfidence.UNKNOWN

    async def _async_verify_profile(
        self,
        coordinator: GoveeBLECoordinator,
        compiled: CompiledMusicProfile | CompiledVideoProfile,
        transaction: _DeploymentTransaction,
        current: Callable[[], bool],
        *,
        written_blank_screen_policy: BlankScreenPolicy | None = None,
        prepared_blank_screen: _PreparedBlankScreenPolicy | None = None,
        prepared_video: _PreparedVideoState | None = None,
        write_guard: Callable[[], None] | None = None,
    ) -> tuple[bool | None, ObservationConfidence]:
        base_expectations, confidence = compiled_observation(compiled, profile=coordinator.profile)
        if base_expectations is None:
            return None, ObservationConfidence.UNKNOWN
        refreshed = None
        for attempt in range(VERIFICATION_ATTEMPTS):
            expectations = dict(base_expectations)
            if prepared_blank_screen is not None:
                expectations.update(blank_screen_policy_expectations(prepared_blank_screen.policy))
            if written_blank_screen_policy is not None:
                expectations.update(blank_screen_policy_expectations(written_blank_screen_policy))
            refreshed = await coordinator.async_observe_effect(expectations, timeout=4.0)
            if refreshed is True:
                return True, confidence
            if refreshed is None:
                continue
            if isinstance(compiled, CompiledMusicProfile):
                continue
            if not current():
                break
            if attempt + 1 < VERIFICATION_ATTEMPTS:
                if prepared_video is not None and prepared_video.blank_screen is not None:
                    if not await coordinator.refresh_state(
                        RefreshRequest(
                            blank_screen_policy=prepared_video.blank_screen.policy,
                            display_settings=frozenset({"blank_screen"}),
                        )
                    ):
                        break
                    prepared_video = replace(
                        prepared_video,
                        blank_screen=_PreparedBlankScreenPolicy.capture(
                            coordinator,
                            prepared_video.blank_screen.policy,
                        ),
                    )
                    prepared_video.require_current(coordinator)
                await transaction.store(
                    replace(
                        transaction.current,
                        phase=DeploymentPhase.UPLOADING,
                        progress_current=0,
                    )
                )
                written_blank_screen_policy = await self._async_apply_profile(
                    coordinator,
                    compiled,
                    transaction,
                    write_guard=write_guard,
                    bind_blank_screen_policy=written_blank_screen_policy is not None,
                    defer_confirmation=True,
                    prepared_video=prepared_video,
                )
                await transaction.store(replace(transaction.current, phase=DeploymentPhase.VERIFYING))
        return refreshed, ObservationConfidence.UNKNOWN

    async def _async_finish_failure(
        self,
        coordinator: GoveeBLECoordinator,
        record: DeploymentRecord,
        *,
        error_code: str,
        writes_attempted: bool | None = None,
        prior_origin: _PriorEffectOrigin | None = None,
    ) -> DeploymentRecord:
        writes_may_have_started = record.phase in {
            DeploymentPhase.UPLOADING,
            DeploymentPhase.ACTIVATING,
            DeploymentPhase.VERIFYING,
            DeploymentPhase.RECOVERING,
        }
        if writes_attempted is False or not writes_may_have_started:
            failed = replace(
                record,
                phase=DeploymentPhase.FAILED,
                error_code=str(error_code),
                verification_confidence=ObservationConfidence.UNKNOWN,
            )
            await self._deployments.async_put(
                failed,
                expected_version=None,
                expected_record=record if self._deployments.get_optional(record.operation_id) is not None else None,
            )
            self._publish_coordinator_state(coordinator)
            return failed
        if isinstance(error_code, UploadOutcome):
            return await self._async_finish_upload_failure(coordinator, record, error_code)

        recovering = replace(
            record,
            phase=DeploymentPhase.RECOVERING,
            error_code=error_code,
            verification_confidence=ObservationConfidence.UNKNOWN,
        )
        recovered = False
        async with coordinator.async_mode_transition(purpose=ModeTransitionPurpose.RECOVERY) as transition:
            await self._deployments.async_put(recovering, expected_version=None, expected_record=record)
            restore = getattr(coordinator, "async_restore_effect_control_state", None)
            if (
                restore is not None
                and recovering.prior_state is not None
                and (coordinator.profile.supports_color_mode_readback or error_code != "device_state_unconfirmed")
            ):
                try:
                    recovered = await restore(
                        recovering.prior_state,
                        overwritten_diy_code=(
                            recovering.diy_code
                            if _record_signature(recovering, coordinator.model)
                            in {f"custom:{recovering.diy_code}", f"scene-code:{recovering.diy_code}"}
                            else -1
                            if recovering.target_mode in {ActivationMode.SCENE.value, ActivationMode.CUSTOM.value}
                            else None
                        ),
                    )
                except Exception:
                    _LOGGER.exception(
                        "Failed to recover the prior state after Effect Studio deployment %s",
                        recovering.operation_id,
                    )
            final = replace(
                recovering,
                phase=DeploymentPhase.FAILED if recovered else DeploymentPhase.UNCERTAIN,
            )
            await self._deployments.async_put(final, expected_version=None, expected_record=recovering)
            recovered = recovered and transition.current()
        if recovered and prior_origin is not None:
            observed, workspace = prior_origin
            if self._device_cache is not None and observed is not None:
                self._device_cache.set(
                    replace(
                        observed,
                        confidence=ObservationConfidence.UNKNOWN,
                        matched_operation_id=None,
                        active_effect=(
                            replace(observed.active_effect, confidence=ObservationConfidence.UNKNOWN)
                            if observed.active_effect is not None
                            else None
                        ),
                    )
                )
            if (
                self._active_workspaces is not None
                and workspace is not None
                and self._active_workspaces.get(record.config_entry_id) != workspace
            ):
                self._active_workspaces.set(replace(workspace, confidence=ObservationConfidence.UNKNOWN))
        write_only_completed = (
            not coordinator.profile.supports_color_mode_readback and error_code == "device_state_unconfirmed"
        )
        self._reconcile_observation(
            coordinator,
            config_entry_id=record.config_entry_id,
            observed_at=record.updated_at,
            refreshed=recovered,
            matched_record=final if write_only_completed and record.source_kind == "saved_effect" else None,
        )
        self._publish_coordinator_state(coordinator)
        return final

    async def _async_finish_upload_failure(
        self, coordinator: GoveeBLECoordinator, record: DeploymentRecord, outcome: UploadOutcome
    ) -> DeploymentRecord:
        prior = record.prior_state
        previous = coordinator._mode_transition

        def current() -> bool:
            return (
                previous is not None
                and previous.owner is asyncio.current_task()
                and previous.current()
                and previous.foreground_generation == coordinator._control_arbiter.foreground_generation
            )

        try:
            if prior is not None and not prior.is_on and current():
                async with coordinator._lock:
                    await coordinator._ensure_connected()
                async with coordinator.async_mode_transition(purpose=ModeTransitionPurpose.RECOVERY) as transition:
                    if current() and transition.current():

                        def powering_off() -> None:
                            transition.powering_off = True

                        def guard() -> None:
                            if not current():
                                raise ValueError("Upload cleanup ownership changed")
                            transition.require_current()

                        await coordinator.send_command(
                            build_power(False, coordinator.model),
                            write_guard=guard,
                            on_write=powering_off,
                        )
                        if coordinator.profile.can_read(ReadDomain.POWER):
                            await coordinator.refresh_state(RefreshRequest(on=False))
        finally:
            final = replace(
                record,
                phase=DeploymentPhase.UNCERTAIN,
                error_code=str(outcome),
                verification_confidence=ObservationConfidence.UNKNOWN,
            )
            try:
                await self._deployments.async_put(final, expected_version=None, expected_record=record)
            finally:
                self._reconcile_observation(
                    coordinator,
                    config_entry_id=record.config_entry_id,
                    observed_at=record.updated_at,
                    refreshed=False,
                )
                self._publish_coordinator_state(coordinator)
        return final

    @staticmethod
    def _publish_coordinator_state(coordinator: GoveeBLECoordinator) -> None:
        publish = getattr(coordinator, "async_set_updated_data", None)
        if publish is not None:
            publish(getattr(coordinator, "data", None) or {})

    async def _async_finish_failure_best_effort(
        self,
        coordinator: GoveeBLECoordinator,
        record: DeploymentRecord,
        *,
        error_code: str,
    ) -> None:
        try:
            # Ownership was never acquired: persist failure without admitting new control.
            await self._async_finish_failure(
                coordinator,
                record,
                error_code=error_code,
                writes_attempted=False,
            )
        except Exception:
            _LOGGER.exception(
                "Failed to persist the terminal state for Effect Studio deployment %s",
                record.operation_id,
            )

    async def _async_finish_failure_while_locked_best_effort(
        self,
        coordinator: GoveeBLECoordinator,
        record: DeploymentRecord,
        *,
        error_code: str,
        writes_attempted: bool | None = None,
        prior_origin: _PriorEffectOrigin | None = None,
    ) -> None:
        try:
            await self._async_finish_failure(
                coordinator,
                record,
                error_code=error_code,
                writes_attempted=writes_attempted,
                prior_origin=prior_origin,
            )
        except Exception:
            _LOGGER.exception(
                "Failed to persist the terminal state for Effect Studio deployment %s",
                record.operation_id,
            )

    async def _async_refresh_for_reconciliation(
        self,
        coordinator: GoveeBLECoordinator,
    ) -> bool:
        if not coordinator.profile.state_readable:
            return False
        try:
            return await coordinator.refresh_state() is True
        except Exception:
            _LOGGER.debug(
                "Could not refresh %s before Effect Studio reconciliation",
                getattr(coordinator, "address", coordinator.model),
                exc_info=True,
            )
            return False

    async def _async_prepare_prior_state(
        self,
        coordinator: GoveeBLECoordinator,
        compiled: CompiledApplication,
        *,
        prepared_video: _PreparedVideoState | None = None,
    ) -> tuple[bool, _PreparedBlankScreenPolicy | None]:
        refreshed = await async_prepare_effect_control_state(coordinator, require_restorable_static=False)
        if not isinstance(compiled, CompiledVideoProfile):
            return refreshed, None
        if prepared_video is not None:
            prepared_video.require_current(coordinator)
            return refreshed, prepared_video.blank_screen
        profile = coordinator.profile
        refresh_display_settings = frozenset(
            setting
            for setting, requested in (
                ("white_balance", compiled.white_balance_wire is not None),
                ("video_sensitivity", compiled.video_sensitivity is not None),
                ("hdmi_input", compiled.hdmi_input is not None),
                ("hdmi_box_light", compiled.hdmi_box_light is not None),
                ("color_calibration", compiled.color_calibration is not None),
                (
                    "saturation",
                    compiled.saturation is not None
                    and video_saturation_route(profile, coordinator) is VideoSaturationRoute.REGISTER,
                ),
                (
                    "color_calibration_red",
                    compiled.color_calibration is not None and len(compiled.color_calibration) == 4,
                ),
                ("blank_screen", compiled.blank_screen is not None),
                ("black_border", compiled.black_border is not None),
                ("hdr_contrast", compiled.hdr is not None),
            )
            if requested
        )
        if compiled.whole_relative_brightness is not None and not await coordinator.async_read_video_setting(
            "whole_relative_brightness"
        ):
            raise RuntimeError("Could not read the current whole-video brightness before applying the profile")
        if compiled.relative_brightness_inline and (
            coordinator.video_parameters is None or not coordinator.source_field_fresh("video_parameters")
        ):
            if not await coordinator.async_read_video_setting("video_parameters"):
                raise RuntimeError("Could not read the current inline video brightness before applying the profile")
        refresh_relative_brightness = (
            compiled.relative_brightness is not None and not compiled.relative_brightness_inline
        )
        if not refresh_display_settings and not refresh_relative_brightness:
            return refreshed, None
        if not refreshed or not await coordinator.refresh_state(
            RefreshRequest(
                display_settings=refresh_display_settings, refresh_relative_brightness=refresh_relative_brightness
            ),
        ):
            raise RuntimeError("Could not read the current video settings before applying the profile")
        required: list[object | None] = []
        if compiled.black_border is not None:
            required.append(coordinator.black_border)
        if compiled.hdr is not None:
            required.extend((coordinator.hdr_enabled, coordinator.hdr_contrast))
        if compiled.video_sensitivity is not None:
            required.append(coordinator.video_sensitivity)
        if compiled.hdmi_input is not None:
            required.append(coordinator.video_hdmi_input)
        if compiled.hdmi_box_light is not None:
            required.extend(
                (
                    coordinator.hdmi_box_light,
                    coordinator.hdmi_box_brightness,
                    coordinator.hdmi_box_automatic,
                    coordinator.hdmi_box_effect,
                )
            )
        if compiled.color_calibration is not None:
            required.append(coordinator.video_color_calibration)
        if compiled.white_balance_wire is not None:
            required.extend(
                (coordinator.white_balance_scalar,)
                if profile.video_white_balance_representation == "scalar"
                else (
                    coordinator.white_balance_flag,
                    coordinator.white_balance_red,
                    coordinator.white_balance_blue,
                    coordinator.white_balance_default_flag,
                    coordinator.white_balance_default_red,
                    coordinator.white_balance_default_blue,
                )
            )
        if compiled.relative_brightness is not None and not compiled.relative_brightness_inline:
            required.extend(
                getattr(coordinator, f"relative_brightness_{zone}") for zone in profile.video_brightness_zones
            )
        if compiled.relative_brightness_inline:
            required.append(coordinator.video_parameters)
        if (
            compiled.saturation is not None
            and video_saturation_route(profile, coordinator) is VideoSaturationRoute.REGISTER
        ):
            required.append(coordinator.video_saturation)
        if compiled.blank_screen is not None:
            required.extend(
                (
                    coordinator.blank_screen,
                    *(getattr(coordinator, field) for field in blank_screen_policy_fields(profile)),
                )
            )
        if any(value is None for value in required):
            raise RuntimeError("The current video settings are incomplete")
        if (
            compiled.white_balance_wire is not None
            and profile.video_white_balance_representation == "position"
            and coordinator.white_balance_flag not in (0, 1)
        ):
            raise RuntimeError("The current white-balance mode cannot be safely restored")
        prepared_blank_screen = None
        if compiled.blank_screen is not None and compiled.blank_screen_policy is None:
            policy = blank_screen_policy_from_state(profile, coordinator)
            if policy is None:
                raise RuntimeError("The current blank-screen policy is incomplete")
            prepared_blank_screen = _PreparedBlankScreenPolicy.capture(coordinator, policy)
        return True, prepared_blank_screen

    def _capture_prior_state(
        self,
        coordinator: GoveeBLECoordinator,
        *,
        config_entry_id: str,
    ) -> PriorControlState:
        capture = getattr(coordinator, "capture_effect_control_state", None)
        if capture is not None:
            captured = capture()
            if not isinstance(captured, PriorControlState):
                raise TypeError("coordinator returned an invalid prior control state")
            observed = self._device_cache.get(config_entry_id) if self._device_cache is not None else None
            if captured.scene_code is not None and observed is not None and observed.matched_operation_id is not None:
                matched = self._deployments.get_optional(observed.matched_operation_id)
                if (
                    matched is not None
                    and matched.target_mode == ActivationMode.SCENE.value
                    and matched.diy_code == captured.scene_code
                ):
                    captured = replace(captured, effect=matched.target_effect)
            return captured
        return PriorControlState(
            mode=_coordinator_mode(coordinator),
            is_on=getattr(coordinator, "is_on", True),
            brightness_pct=getattr(coordinator, "brightness_pct", 100),
            rgb_color=getattr(coordinator, "rgb_color", (255, 255, 255)),
            color_temp_kelvin=getattr(coordinator, "color_temp_kelvin", None),
            segment_colors=tuple(coordinator.segment_colors)
            if getattr(coordinator, "segment_state_source", None) == "observed"
            else None,
            segment_brightness=tuple(coordinator.segment_brightness)
            if getattr(coordinator, "segment_state_source", None) == "observed"
            else None,
            effect=getattr(coordinator, "effect", None),
            scene_code=getattr(coordinator, "scene_code", None),
            diy_code=coordinator.diy_code,
            music_mode=getattr(coordinator, "music_mode", "off"),
            music_model=coordinator.model,
            music_palette=getattr(coordinator, "music_palette", None),
            music_body=getattr(coordinator, "music_body", None),
            music_parameters=capture_music_parameters(
                coordinator,
                coordinator.profile,
                getattr(coordinator, "music_mode", "off"),
            ),
            video_mode=getattr(coordinator, "video_mode", "off"),
            video_parameters=getattr(coordinator, "video_parameters", None),
            music_sensitivity=getattr(coordinator, "music_sensitivity", 100),
            music_calm=getattr(coordinator, "music_calm", False),
            music_color=getattr(coordinator, "music_color", None),
            music_separation_point=getattr(coordinator, "music_separation_point", 1),
            music_separation_gradient=getattr(coordinator, "music_separation_gradient", True),
            music_hopping_brightness=getattr(coordinator, "music_hopping_brightness", 50),
            music_piano_key_count=getattr(coordinator, "music_piano_key_count", 15),
            music_fountain_direction=getattr(coordinator, "music_fountain_direction", "clockwise"),
            music_daynight_segments=getattr(coordinator, "music_daynight_segments", 1),
            music_daynight_speed=getattr(coordinator, "music_daynight_speed", 10),
            music_daynight_gradient=getattr(coordinator, "music_daynight_gradient", False),
            video_full_screen=getattr(coordinator, "video_full_screen", True),
            video_saturation=getattr(coordinator, "video_saturation", 100),
            video_sound_effects=getattr(coordinator, "video_sound_effects", False),
            video_sound_effects_softness=getattr(
                coordinator,
                "video_sound_effects_softness",
                min(100, coordinator.profile.video_softness_max),
            ),
            video_sensitivity=getattr(coordinator, "video_sensitivity", None),
            video_hdmi_input=getattr(coordinator, "video_hdmi_input", None),
            hdmi_box_light=getattr(coordinator, "hdmi_box_light", None),
            hdmi_box_brightness=getattr(coordinator, "hdmi_box_brightness", None),
            hdmi_box_automatic=getattr(coordinator, "hdmi_box_automatic", None),
            hdmi_box_effect=getattr(coordinator, "hdmi_box_effect", None),
            video_color_calibration=getattr(coordinator, "video_color_calibration", None),
            white_balance_red=getattr(coordinator, "white_balance_red", None),
            white_balance_blue=getattr(coordinator, "white_balance_blue", None),
            white_balance_flag=getattr(coordinator, "white_balance_flag", None),
            white_balance_default_flag=getattr(coordinator, "white_balance_default_flag", None),
            white_balance_default_red=getattr(coordinator, "white_balance_default_red", None),
            white_balance_default_blue=getattr(coordinator, "white_balance_default_blue", None),
            white_balance_scalar=getattr(coordinator, "white_balance_scalar", None),
            relative_brightness=getattr(coordinator, "relative_brightness", None),
            whole_relative_brightness=getattr(coordinator, "whole_relative_brightness", None),
            relative_brightness_left=getattr(coordinator, "relative_brightness_left", None),
            relative_brightness_top=getattr(coordinator, "relative_brightness_top", None),
            relative_brightness_right=getattr(coordinator, "relative_brightness_right", None),
            relative_brightness_bottom=getattr(coordinator, "relative_brightness_bottom", None),
            relative_brightness_strip_left=getattr(coordinator, "relative_brightness_strip_left", None),
            relative_brightness_strip_right=getattr(coordinator, "relative_brightness_strip_right", None),
            blank_screen=getattr(coordinator, "blank_screen", None),
            black_border=getattr(coordinator, "black_border", None),
            hdr_enabled=getattr(coordinator, "hdr_enabled", None),
            hdr_contrast=getattr(coordinator, "hdr_contrast", None),
            blank_screen_detection=getattr(coordinator, "blank_screen_detection", None),
            blank_screen_low_brightness_duration_seconds=getattr(
                coordinator,
                "blank_screen_low_brightness_duration_seconds",
                None,
            ),
            blank_screen_same_tone_duration_seconds=getattr(
                coordinator,
                "blank_screen_same_tone_duration_seconds",
                None,
            ),
            blank_screen_duration_seconds=getattr(coordinator, "blank_screen_duration_seconds", None),
        )

    def _reconcile_observation(
        self,
        coordinator: GoveeBLECoordinator,
        *,
        config_entry_id: str,
        observed_at: str,
        refreshed: bool,
        matched_record: DeploymentRecord | None = None,
        match_current: bool = True,
    ) -> ObservedDeviceState:
        mode = _coordinator_mode(coordinator)
        previous = self._device_cache.get(config_entry_id) if self._device_cache is not None else None
        scene_code = getattr(coordinator, "scene_code", None)
        diy_code = coordinator.diy_code if mode == "custom" else None
        effect = coordinator.effect if mode == "scene" else None
        observable_signature = observable_signature_for_coordinator(coordinator)
        observable_signatures = observable_signatures_for_coordinator(coordinator)
        workspace = self._active_workspaces.get(config_entry_id) if self._active_workspaces is not None else None
        workspace_matches = active_workspace_matches(coordinator, workspace)
        if (
            workspace_matches
            and workspace is not None
            and isinstance(workspace.content, RetainedSceneEffect | PaletteDiyEffect)
            and scene_code is not None
            and workspace.observable_signature == f"scene-code:{scene_code}"
        ):
            mode, diy_code, effect = "custom", scene_code, None
        if not match_current:
            matched_record = None
        verified_now = matched_record is not None
        if matched_record is None and match_current and not workspace_matches:
            latest = max(
                (
                    record
                    for record in self._deployments.snapshot().records
                    if record.config_entry_id == config_entry_id
                    and record.target_mode not in {"music", "video"}
                    and _record_signature(record, coordinator.model) in observable_signatures
                ),
                key=lambda record: record.updated_at,
                default=None,
            )
            if latest is not None and (
                latest.phase is DeploymentPhase.CONFIRMED
                or (
                    not coordinator.profile.supports_color_mode_readback
                    and latest.phase is DeploymentPhase.UNCERTAIN
                    and latest.error_code == "device_state_unconfirmed"
                )
            ):
                if _activation_matches(coordinator, latest):
                    matched_record = latest
        if matched_record is not None and matched_record.target_mode == ActivationMode.SCENE.value:
            observable_signature = f"scene-code:{scene_code}" if scene_code is not None else observable_signature
            if (
                workspace is not None
                and workspace.model == coordinator.model
                and observable_signature is not None
                and matched_record.target_effect is not None
                and workspace.observable_signature
                in {
                    observable_signature,
                    f"scene:{matched_record.target_effect}",
                }
            ):
                migrated_workspace = replace(workspace, observable_signature=observable_signature)
                workspace_matches = active_workspace_matches(coordinator, migrated_workspace)
                if (
                    workspace_matches
                    and self._active_workspaces is not None
                    and workspace.observable_signature != observable_signature
                ):
                    workspace = migrated_workspace
                    self._active_workspaces.set(workspace)
        if matched_record is not None:
            observable_signature = _record_signature(matched_record, coordinator.model)
            if matched_record.target_mode == ActivationMode.CUSTOM.value:
                mode, diy_code, effect = "custom", matched_record.diy_code, None
        profile_match = matched_record is not None and (
            (matched_record.content_kind == "music_profile" and mode == "music")
            or (matched_record.content_kind == "video_profile" and mode == "video")
        )
        if workspace_matches and matched_record is None:
            assert workspace is not None
            confidence = (
                ObservationConfidence.MODE_MATCH
                if mode in {"music", "video"} and workspace.confidence is ObservationConfidence.SETTINGS_MATCH
                else workspace.confidence
            )
        elif matched_record is not None and matched_record.content_kind == "static_rgb":
            confidence = ObservationConfidence.SETTINGS_MATCH
        elif matched_record is not None and (
            matched_record.phase is DeploymentPhase.UNCERTAIN
            or matched_record.phase is DeploymentPhase.APPLIED
            and matched_record.verification_confidence is ObservationConfidence.WRITE_COMPLETED
        ):
            confidence = ObservationConfidence.WRITE_COMPLETED
        elif profile_match and matched_record is not None:
            confidence = matched_record.verification_confidence if verified_now else ObservationConfidence.MODE_MATCH
        elif diy_code is not None or effect is not None or scene_code is not None:
            confidence = (
                ObservationConfidence.ACTIVATION_MATCH if matched_record is not None else ObservationConfidence.UNKNOWN
            )
        elif mode in {"music", "video"}:
            confidence = ObservationConfidence.UNKNOWN
        elif refreshed:
            confidence = ObservationConfidence.EXACT_SESSION
        else:
            confidence = ObservationConfidence.UNKNOWN
        active_effect = (
            ActiveEffectHint.from_record(
                matched_record,
                observable_signature=observable_signature,
                confidence=confidence,
            )
            if matched_record is not None
            and observable_signature is not None
            and confidence
            in {
                ObservationConfidence.ACTIVATION_MATCH,
                ObservationConfidence.SETTINGS_MATCH,
                ObservationConfidence.MODE_MATCH,
                ObservationConfidence.WRITE_COMPLETED,
            }
            else None
        )
        if (
            active_effect is None
            and not workspace_matches
            and previous is not None
            and previous.active_effect is not None
            and (
                previous.active_effect.observable_signature == observable_signature
                or (mode == "off" and previous.active_effect.observable_signature.startswith(("music:", "video:")))
            )
        ):
            confidence = ObservationConfidence.UNKNOWN
            active_effect = replace(previous.active_effect, confidence=confidence)
        state = ObservedDeviceState(
            config_entry_id=config_entry_id,
            mode=mode,
            observed_at=observed_at,
            confidence=confidence,
            diy_code=diy_code,
            effect=effect,
            native_mode=_native_mode_for_state(coordinator, mode=mode),
            matched_operation_id=(
                matched_record.operation_id
                if matched_record is not None
                and confidence
                in {
                    ObservationConfidence.ACTIVATION_MATCH,
                    ObservationConfidence.SETTINGS_MATCH,
                    ObservationConfidence.MODE_MATCH,
                    ObservationConfidence.WRITE_COMPLETED,
                }
                else None
            ),
            active_effect=active_effect,
        )
        if self._device_cache is not None:
            self._device_cache.set(state)
        return state


def _native_mode_for_state(
    coordinator: GoveeBLECoordinator,
    *,
    mode: str,
) -> str | None:
    if mode == "scene":
        effect = getattr(coordinator, "effect", None)
        return effect if isinstance(effect, str) and effect else None
    if mode == "music":
        music_mode = getattr(coordinator, "music_mode", None)
        return music_mode if isinstance(music_mode, str) and music_mode != "off" else None
    if mode == "video":
        video_mode = getattr(coordinator, "video_mode", None)
        return video_mode if isinstance(video_mode, str) and video_mode != "off" else None
    return None


def observable_signature_for_state(
    coordinator: GoveeBLECoordinator,
    *,
    mode: str,
    diy_code: int | None,
    effect: str | None,
) -> str | None:
    if mode == "colour" and getattr(coordinator, "segment_state_source", None) == "observed":
        return _static_rgb_signature(coordinator.segment_colors)
    if mode == "custom" and diy_code is not None:
        return f"custom:{diy_code}"
    if mode == "scene" and effect is not None:
        return f"scene:{effect}"
    if mode == "music":
        music_mode = getattr(coordinator, "music_mode", None)
        return f"music:{music_mode}" if isinstance(music_mode, str) and music_mode != "off" else None
    if mode == "video":
        video_mode = getattr(coordinator, "video_mode", None)
        return f"video:{video_mode}" if isinstance(video_mode, str) and video_mode != "off" else None
    return None


def _active_workspace_content(
    source: EffectContent,
    compiled: CompiledApplication | None,
    *,
    profile: ModelProfile | None = None,
) -> EffectContent:
    if not isinstance(compiled, CompiledEffect) or not compiled.upload_packets:
        return source
    if isinstance(source, LayeredEffect) and compiled.rgbic_scene_v0 is not None:
        return source
    try:
        decoded = decode_effect_frames(
            compiled.upload_packets,
            compiled.model,
            compiled.upload_transport,
            profile=profile,
        )
    except ValueError:
        return source
    if isinstance(source, LayeredEffect) and isinstance(decoded, LayeredEffect):
        return replace(decoded, native_diy=source.native_diy)
    if isinstance(source, NativeEffect) and isinstance(decoded, NativeEffect):
        return replace(decoded, template=source.template, speed_index=source.speed_index, preset_id=source.preset_id)
    return decoded if type(decoded) is type(source) else source


def active_workspace_matches(
    coordinator: GoveeBLECoordinator,
    workspace: ActiveEffectWorkspace | None,
) -> bool:
    """Match the exact selector without mistaking a shared scene code for content."""
    if (
        workspace is None
        or workspace.model != coordinator.model
        or workspace.observable_signature not in observable_signatures_for_coordinator(coordinator)
    ):
        return False
    content = workspace.content
    if isinstance(content, MusicProfile):
        if coordinator.music_sensitivity != content.sensitivity:
            return False
        body = coordinator.music_body
        if body is None:
            return True
        try:
            parameters = music_body_parameters(body, content.mode, profile=coordinator.profile)
            return (
                content.calm is None
                or music_body_style(body, content.mode, profile=coordinator.profile) == content.calm
            ) and all(parameters.get(key) == value for key, value in content.parameters.items())
        except ValueError:
            return False
    identity: tuple[int, int] | None
    if isinstance(content, BuiltinScene | PaletteScene | LayeredScene):
        from .scenes import resolve_scene_target

        resolved_scene = resolve_scene_target(workspace.model, content.template)
        identity = (resolved_scene[1].scene_id, resolved_scene[1].effect_id) if resolved_scene else None
    elif isinstance(content, LayeredEffect):
        if content.native_diy is not None:
            if requires_diy_destination_consent(workspace.model):
                return coordinator.diy_code is not None
            return getattr(coordinator, "scene_code", None) == content.native_diy
        if coordinator.profile.advanced_diy_selector is not None:
            return getattr(coordinator, "scene_code", None) == coordinator.profile.advanced_diy_selector
        identity = get_profile(workspace.model).advanced_scene_carrier
    else:
        return True
    resolved = None if identity is None else resolve_scene_identity(workspace.model, *identity)
    if resolved is None:
        return False
    key, entry = resolved
    selector = scene_selector_code(
        workspace.model,
        entry,
        profile=getattr(coordinator, "profile", None),
        authored=isinstance(content, PaletteScene),
    )
    scene_code = getattr(coordinator, "scene_code", None)
    selector_matches = scene_code is None or scene_code == selector
    if isinstance(content, PaletteScene) and selector_matches:
        return True
    return selector_matches and (
        not scene_code_is_ambiguous(workspace.model, selector, profile=getattr(coordinator, "profile", None))
        or coordinator.effect == canonical_scene_key(workspace.model, key)
    )


def observable_signature_for_coordinator(
    coordinator: GoveeBLECoordinator,
) -> str | None:
    scene_code = getattr(coordinator, "scene_code", None)
    if scene_code is not None:
        return f"scene-code:{scene_code}"
    return observable_signature_for_state(
        coordinator,
        mode=_coordinator_mode(coordinator),
        diy_code=coordinator.diy_code,
        effect=coordinator.effect,
    )


def observable_signatures_for_coordinator(
    coordinator: GoveeBLECoordinator,
) -> frozenset[str]:
    if not coordinator.is_on:
        return frozenset()
    signatures = {
        signature
        for signature in (
            observable_signature_for_coordinator(coordinator),
            (f"scene-code:{coordinator.scene_code}" if getattr(coordinator, "scene_code", None) is not None else None),
            f"scene:{coordinator.effect}"
            if coordinator.effect is not None and getattr(coordinator, "scene_code", None) is None
            else None,
        )
        if signature is not None
    }
    return frozenset(signatures)


def _coordinator_mode(coordinator: GoveeBLECoordinator) -> str:
    mode = getattr(coordinator, "active_mode", None)
    if isinstance(mode, str):
        return mode
    if not getattr(coordinator, "is_on", True):
        return "off"
    if getattr(coordinator, "unknown_scene_code", None) is not None:
        return "scene"
    if coordinator.diy_code is not None:
        return "custom"
    if getattr(coordinator, "effect", None) is not None:
        return "scene"
    if getattr(coordinator, "music_mode", "off") not in (None, "off"):
        return "music"
    if getattr(coordinator, "video_mode", "off") not in (None, "off"):
        return "video"
    return "colour"


async def async_prepare_effect_control_state(
    coordinator: GoveeBLECoordinator,
    *,
    require_restorable_static: bool,
) -> bool:
    """Prepare current state and admit Live through the shared static recovery contract."""
    if require_restorable_static:
        intent = coordinator._control_arbiter.current_task_intent or ControlIntent.PREVIEW
        async with (
            async_control_intent(coordinator, intent),
            coordinator.async_mode_transition(purpose=ModeTransitionPurpose.PREVIEW),
        ):
            profile = coordinator.profile
            if coordinator.music_mode in profile.music_modes:
                variant = music_variant(
                    profile, music_code_for(coordinator.model, coordinator.music_mode, profile=profile)
                )
                if variant and variant.fixed_colour_default is not None:
                    prior = coordinator.capture_effect_control_state()
                    if prior.mode == "music" and prior.music_color is None:
                        raise EffectRestorationError("The current music colour cannot be safely restored after preview")
            if profile.diy_upload_transport == "single":
                inline_fields = ("is_on", "brightness_pct", "color_mode")
                if not all(coordinator.source_field_fresh(field) for field in inline_fields) and (
                    await coordinator.refresh_state(
                        RefreshRequest(
                            refresh_all=True,
                            query_native_settings=False,
                            required_domains=frozenset(
                                {ReadDomain.POWER, ReadDomain.BRIGHTNESS, ReadDomain.COLOUR_MODE}
                            ),
                        )
                    )
                    is not True
                    or coordinator.profile != profile
                    or not all(coordinator.source_field_fresh(field) for field in inline_fields)
                ):
                    raise EffectStateReadError("Could not read the current state before preview")
                prior = coordinator.capture_effect_control_state()
                if prior.mode == "custom":
                    raise EffectRestorationError("The current inline DIY body cannot be safely restored after preview")
                if prior.mode == "unknown":
                    raise EffectRestorationError("The current mode cannot be safely restored after preview")
            try:
                await coordinator.async_admit_effect_selection()
            except HomeAssistantError as error:
                if error.translation_key == "identity_not_ready":
                    raise
                if error.translation_key == "recovery_read_failed":
                    raise EffectStateReadError("Could not read the current source state before Live") from error
                raise EffectRestorationError(
                    "Live needs observations of the original static layout. Set static colours first, "
                    "or use Apply for supported write-only layouts."
                ) from error
        return True
    profile = coordinator.profile
    if not profile.state_readable:
        return False
    revisions = getattr(coordinator, "_field_revisions", {})
    baselines = {
        field: revisions.get(field, 0)
        for field, readable in (
            ("is_on", profile.can_read(ReadDomain.POWER)),
            ("brightness_pct", profile.can_read(ReadDomain.BRIGHTNESS)),
            ("color_mode", profile.supports_color_mode_readback),
        )
        if readable and hasattr(coordinator, "_field_revisions")
    }
    refreshed = (
        await coordinator.refresh_state(
            RefreshRequest(
                query_native_settings=STATIC_RECOVERY_SETTINGS,
                query_segments=False,
                required_domains=profile.read_domains
                & {ReadDomain.POWER, ReadDomain.BRIGHTNESS, ReadDomain.COLOUR_MODE, ReadDomain.MODE},
            ),
        )
        is True
    )
    if not refreshed or any(
        coordinator._field_revisions.get(field, 0) <= baseline for field, baseline in baselines.items()
    ):
        raise RuntimeError("Could not read the current power, mode and brightness before applying the effect")
    if (
        not profile.segment_colour_mode_ambiguous
        and profile.supports_segments
        and profile.can_read(ReadDomain.SEGMENTS)
        and _coordinator_mode(coordinator) in {"colour", "off"}
        and await coordinator.async_refresh_segments() is not True
        and not profile.configured_string_counts
    ):
        raise RuntimeError("Could not read the current segment layout before applying the effect")
    return True


def compiled_observation(
    compiled: CompiledApplication,
    *,
    profile: ModelProfile | None = None,
) -> tuple[dict[str, Any] | None, ObservationConfidence]:
    """Fields with evidenced readback, independent of the write grammar."""
    profile = get_profile(compiled.model) if profile is None else profile
    if isinstance(compiled, CompiledStaticRgb):
        if profile.can_read(ReadDomain.SEGMENTS) and None not in compiled.segments:
            return {"segment_colors": list(compiled.segments)}, ObservationConfidence.SETTINGS_MATCH
        return None, ObservationConfidence.UNKNOWN
    if not profile.can_read(ReadDomain.POWER) or not profile.supports_color_mode_readback:
        return None, ObservationConfidence.UNKNOWN
    expectations: dict[str, Any] = {"is_on": True}
    if isinstance(compiled, CompiledEffect):
        expectations["diy_code" if compiled.selector_kind == "diy" else "scene_code"] = compiled.diy_code
        if (
            compiled.activation_mode is ActivationMode.SCENE
            and compiled.diy_code is not None
            and compiled.expected_effect is not None
            and scene_code_is_ambiguous(compiled.model, compiled.diy_code, profile=profile)
        ):
            expectations["effect"] = canonical_scene_key(compiled.model, compiled.expected_effect)
        return expectations, ObservationConfidence.ACTIVATION_MATCH
    if isinstance(compiled, CompiledMusicProfile):
        if profile.music_readback_ambiguous:
            return None, ObservationConfidence.UNKNOWN
        expectations["music_mode"] = compiled.mode
        if profile.music_grammar_has("music_selector_bar_parameters"):
            variant = music_variant(profile, music_code_for(compiled.model, compiled.mode, profile=profile))
            writes = prepare_music_profile_writes(
                compiled.model,
                compiled.mode,
                compiled.sensitivity,
                compiled.colour,
                compiled.calm,
                compiled.parameters,
                profile=profile,
                palette=compiled.palette,
            )
            for _, state in writes:
                expectations.update(
                    (field, value)
                    for field, value in state.items()
                    if field.startswith("music_")
                    and field != "music_color"
                    and (field != "music_calm" or (variant and variant.supports_style))
                )
            return expectations, (
                ObservationConfidence.MODE_MATCH if variant and variant.layout else ObservationConfidence.SETTINGS_MATCH
            )
        readback_fields = profile.music_readback_fields
        if "sensitivity" in readback_fields:
            expectations["music_sensitivity"] = compiled.sensitivity
        variant = (
            music_variant(
                profile,
                music_code_for(compiled.model, compiled.mode, profile=profile),
            )
            if readback_fields & {"color", "style"}
            else None
        )
        if "color" in readback_fields:
            if profile.supports_music_color and (variant is None or variant.supports_fixed_colour):
                expectations["music_color"] = compiled.colour
        if "style" in readback_fields and compiled.mode == "rhythm":
            if variant and variant.supports_style:
                expectations["music_calm"] = compiled.calm
        if len(compiled.packets) > 2:
            return expectations, ObservationConfidence.MODE_MATCH
    else:
        expectations["video_mode"] = compiled.mode
        if not profile.video_grammar_has("video_status_settings"):
            return None, ObservationConfidence.UNKNOWN
        complete = True
        for field in ("full_screen", "saturation", "sound_effects", "sound_effects_softness"):
            if (value := getattr(compiled, field)) is not None:
                expectations[f"video_{field}"] = value
        if compiled.white_balance_wire is not None:
            if profile.can_read(ReadDomain.DISPLAY_SETTING):
                fields = (
                    ("white_balance_scalar",)
                    if profile.video_white_balance_representation == "scalar"
                    else ("white_balance_red", "white_balance_blue")
                )
                expectations.update(zip(fields, compiled.white_balance_wire, strict=True))
                if profile.video_white_balance_representation == "position":
                    expectations["white_balance_flag"] = 1
            else:
                complete = False
        if compiled.video_sensitivity is not None:
            if profile.can_read(ReadDomain.DISPLAY_SETTING):
                expectations["video_sensitivity"] = compiled.video_sensitivity
            else:
                complete = False
        if compiled.hdmi_input is not None:
            if profile.can_read(ReadDomain.DISPLAY_SETTING):
                expectations["video_hdmi_input"] = compiled.hdmi_input
            else:
                complete = False
        if compiled.hdmi_box_light is not None:
            if profile.can_read(ReadDomain.HARDWARE):
                expectations.update(
                    zip(
                        (
                            "hdmi_box_light",
                            "hdmi_box_brightness",
                            "hdmi_box_automatic",
                            "hdmi_box_effect",
                        ),
                        compiled.hdmi_box_light,
                        strict=True,
                    )
                )
            else:
                complete = False
        if compiled.color_calibration is not None:
            if profile.can_read(ReadDomain.DISPLAY_SETTING):
                expectations["video_color_calibration"] = compiled.color_calibration
            else:
                complete = False
        if compiled.blank_screen is not None:
            if profile.can_read(ReadDomain.DISPLAY_SETTING):
                expectations["blank_screen"] = compiled.blank_screen
                if compiled.blank_screen_policy is not None:
                    expectations.update(blank_screen_policy_expectations(compiled.blank_screen_policy))
            else:
                complete = False
        if compiled.black_border is not None:
            if profile.can_read(ReadDomain.DISPLAY_SETTING):
                expectations["black_border"] = compiled.black_border
            else:
                complete = False
        if compiled.hdr is not None:
            if profile.can_read(ReadDomain.DISPLAY_SETTING):
                expectations["hdr_enabled"], expectations["hdr_contrast"] = compiled.hdr
            else:
                complete = False
        if compiled.relative_brightness is not None:
            if compiled.relative_brightness_inline:
                expectations["video_parameters"] = video_parameters_from_brightness(
                    profile.video_grammar, compiled.relative_brightness
                )
            elif profile.can_read(ReadDomain.RELATIVE_BRIGHTNESS):
                expectations.update(
                    (f"relative_brightness_{zone}", value)
                    for zone, value in zip(profile.video_brightness_zones, compiled.relative_brightness, strict=True)
                )
                expectations["relative_brightness"] = (
                    compiled.relative_brightness[0] if len(set(compiled.relative_brightness)) == 1 else None
                )
            else:
                complete = False
        if compiled.whole_relative_brightness is not None:
            if profile.can_read(ReadDomain.DISPLAY_SETTING):
                expectations["whole_relative_brightness"] = compiled.whole_relative_brightness
            else:
                complete = False
        if not complete:
            return expectations, ObservationConfidence.MODE_MATCH
    confidence = ObservationConfidence.SETTINGS_MATCH if len(expectations) > 2 else ObservationConfidence.MODE_MATCH
    return expectations, confidence


def observable_signature_for_compiled(compiled: CompiledApplication) -> str | None:
    if isinstance(compiled, CompiledStaticRgb):
        return _static_rgb_signature(compiled.segments)
    if isinstance(compiled, CompiledEffect):
        if compiled.diy_code is None:
            return None
        domain = "custom" if compiled.selector_kind == "diy" else "scene-code"
        return f"{domain}:{compiled.diy_code}"
    return f"{'music' if isinstance(compiled, CompiledMusicProfile) else 'video'}:{compiled.mode}"


def _static_rgb_signature(segments: Sequence[tuple[int, int, int] | None]) -> str | None:
    if not segments or None in segments:
        return None
    return "static-rgb:" + hashlib.sha256(json.dumps(segments, separators=(",", ":")).encode()).hexdigest()


def static_rgb_matches(coordinator: GoveeBLECoordinator, compiled: CompiledStaticRgb) -> bool | None:
    if getattr(coordinator, "segment_state_source", None) != "observed":
        return None
    actual = coordinator.segment_colors
    return len(actual) == len(compiled.segments) and all(
        expected is None or actual[index] == expected for index, expected in enumerate(compiled.segments)
    )


def _record_signature(record: DeploymentRecord, model: str) -> str | None:
    if record.target_model is not None and record.target_model != model:
        return None
    if record.observable_signature is not None:
        return record.observable_signature
    # Old records only identify a selector when their shipped content route is known.
    if record.target_mode == "scene":
        return f"scene-code:{record.diy_code}" if record.diy_code is not None else f"scene:{record.target_effect}"
    if record.target_mode == "custom" and record.diy_code is not None:
        if record.content_kind in {"workshop", "shared_scene"}:
            return f"scene-code:{record.diy_code}"
        return legacy_deployment_effect_signature(get_profile(model), record.content_kind, record.diy_code)
    return None


def _activation_matches(
    coordinator: GoveeBLECoordinator,
    record: DeploymentRecord,
) -> bool:
    if not coordinator.is_on:
        return False
    signature = _record_signature(record, getattr(coordinator, "model", ""))
    if signature is None:
        return False
    if record.target_mode == ActivationMode.SCENE.value:
        scene_code = getattr(coordinator, "scene_code", None)
        if scene_code is not None:
            return _scene_record_matches(coordinator, record, scene_code)
        return record.target_effect is not None and coordinator.effect == record.target_effect
    return signature in observable_signatures_for_coordinator(coordinator)


def _scene_record_matches(
    coordinator: GoveeBLECoordinator,
    record: DeploymentRecord,
    scene_code: int,
) -> bool:
    if record.diy_code != scene_code:
        return False
    if (
        record.content_kind == "scene_palette"
        and record.target_effect is None
        and getattr(coordinator, "profile", None) is not None
        and coordinator.profile.authored_palette_scene_selector == scene_code
    ):
        return False
    if not scene_code_is_ambiguous(coordinator.model, scene_code, profile=getattr(coordinator, "profile", None)):
        return True
    return (
        record.target_effect is not None
        and coordinator.effect is not None
        and canonical_scene_key(coordinator.model, record.target_effect) == coordinator.effect
    )
