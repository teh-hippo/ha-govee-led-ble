"""Effect recovery: restoring the prior control state after previews and effect writes."""

import asyncio
import logging
import time
from collections.abc import AsyncIterator, Callable, Iterator, Mapping
from contextlib import asynccontextmanager, nullcontext
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import TYPE_CHECKING, Any, cast

from bleak.exc import BleakError
from homeassistant.exceptions import HomeAssistantError

from .const import (
    DOMAIN,
    KELVIN_RANGE_1000_10000,
    NATIVE_ZONE_CONTROLS,
    ModelProfile,
    ReadDomain,
    get_profile,
    same_control_profile,
)
from .control_arbiter import ControlIntent, async_control_intent
from .coordinator_base import EffectRecoveryOutcome, RetainedSceneBody, _CoordinatorBase
from .coordinator_modes import ModeTransitionPurpose
from .coordinator_refresh import (
    STATE_QUERY_TIMEOUT,
    STATIC_RECOVERY_SETTINGS,
    RefreshRequest,
    blank_screen_policy_fields,
    blank_screen_policy_from_state,
)
from .coordinator_sources import (
    PreparedSourceValue,
    async_restore_source_flags,
    has_segmented_sources,
    native_source_fields,
    segment_colour_matches,
    source_kelvin_hint_fields,
)
from .coordinator_status import (
    ParsedMode,
)
from .effect_contracts import CapabilityState, CapabilityWorkflow, profile_supports_workflow
from .effect_deployments import PriorControlState
from .generated_protocol_adapter import (
    build_brightness,
    build_diy_activation,
    build_power,
    require_profile_packet,
    table_kelvin_rgb,
    table_rgb_kelvin,
)
from .light_commands import (
    build_color_rgb,
    build_color_temp,
    build_segment_brightness_packets,
    build_segment_color_temp,
    build_segment_kelvin_packets,
    build_segment_paint,
    kelvin_rendering_matches,
    normalize_kelvin,
)
from .music_commands import MusicWriteSequence, prepare_music_profile_writes
from .music_protocol import music_code_for
from .music_semantics import (
    COMPANION_MUSIC_LAYOUTS,
    capture_music_parameters,
    music_variant,
)
from .native_profile_controls import (
    PreparedVideoModeState,
    apply_active_video_mode,
    apply_black_border,
    apply_blank_screen,
    apply_hdmi_box_light,
    apply_hdmi_input,
    apply_hdr_contrast,
    apply_relative_brightness,
    apply_video_color_calibration,
    apply_video_saturation,
    apply_video_sensitivity,
    apply_white_balance,
    apply_whole_relative_brightness,
    async_prepare_video_mode,
    async_require_video_controls,
)
from .scenes import (
    MODEL_SCENES,
    SceneEntry,
    canonical_scene_key,
    resolve_scene_code,
    scene_code_is_ambiguous,
    scene_for_profile,
    scene_selector_code,
    scene_supported,
)
from .video_applicability import (
    VideoSaturationRoute,
    video_control_states,
    video_identity_fields,
    video_saturation_route,
)

if TYPE_CHECKING:
    pass

_LOGGER = logging.getLogger(__name__)

# (name passed to apply_active_video_mode, coordinator/state attribute, restore control)
_VIDEO_VALUE_FIELDS = (
    ("full_screen", "video_full_screen", "capture_region"),
    ("saturation", "video_saturation", "saturation"),
    ("sound_effects", "video_sound_effects", "sound_effects"),
    ("sound_effects_softness", "video_sound_effects_softness", "sound_effects"),
)


def video_restore_target_available(profile: ModelProfile, state: PriorControlState) -> bool:
    if (
        state.mode != "video"
        or not profile.supports_video_sound_effects
        or state.video_restore_controls is not None
        and "sound_effects" not in state.video_restore_controls
    ):
        return True
    softness = state.video_sound_effects_softness
    return type(softness) is int and profile.video_softness_min <= softness <= profile.video_softness_max


def restorable_bar_white(state: PriorControlState, profile: ModelProfile) -> bool:
    if not profile.setting_grammar_has("paired_bar_settings") or state.segment_colors is None:
        return False
    half = profile.segment_count // 2
    if len(state.segment_colors) != profile.segment_count or not half:
        return False
    return all(
        kelvin is not None
        and KELVIN_RANGE_1000_10000[0] <= kelvin <= KELVIN_RANGE_1000_10000[1]
        and state.segment_colors[start : start + half] == (table_kelvin_rgb(normalize_kelvin(kelvin)),) * half
        for start, kelvin in ((0, state.left_bar_kelvin), (half, state.right_bar_kelvin))
    )


def source_segment_kelvin(state: PriorControlState, profile: ModelProfile) -> tuple[int, ...] | None:
    if state.segment_colors is None or len(state.segment_colors) != profile.segment_count:
        return None
    whole_kelvin_override = (
        profile.kelvin_readback_ignores_segment_rgb
        and not profile.supports_segment_color_temperature
        and profile.supports_color_temperature
        and not any(source.native_control or source.kelvin_hint_source is not None for source in profile.light_sources)
    )
    intents = list(
        state.segment_kelvin
        if state.segment_kelvin is not None
        else ((0 if state.static_rgb_known else None),) * profile.segment_count
    )
    paired_bar = profile.setting_grammar_has("paired_bar_settings")
    palette_fallback = (
        _palette_recovered_intents(state.segment_colors, profile, known_intents=tuple(intents))
        if profile.static_palette_recovery and state.static_colour_observed
        else None
    )
    covered: set[int] = set()
    for source in profile.light_sources:
        if not source.segments:
            continue
        native = getattr(state, f"{source.key}_kelvin", None)
        legacy = (state.source_static_intents or {}).get(source.key)
        source_indices = [position - 1 for position in source.segments if position - 1 < len(intents)]
        if len(source_indices) != len(source.segments):
            return None
        if paired_bar:
            known: list[int] = []
            for index in source_indices:
                intent = intents[index]
                if state.segment_kelvin is None and legacy is not None:
                    if isinstance(legacy, tuple) and state.segment_colors[index] != legacy:
                        return None
                    intent = legacy if type(legacy) is int else 0
                if intent is not None:
                    known.append(intent)
            known_values = {normalize_kelvin(intent, profile) if intent else 0 for intent in known}
            if len(known_values) > 1:
                return None
            if native is not None:
                bar_intent = normalize_kelvin(native, profile) if native else 0
                if known_values and known_values != {bar_intent}:
                    return None
            elif known_values:
                bar_intent = next(iter(known_values))
            elif palette_fallback is not None:
                bar_intent = (
                    palette_fallback[source_indices[0]]
                    if len({state.segment_colors[index] for index in source_indices}) == 1
                    else 0
                )
            elif state.static_rgb_known or source.palette_restore or not profile.supports_color_temperature:
                bar_intent = 0
            else:
                return None
            if (
                bar_intent
                and native is None
                and any(
                    not kelvin_rendering_matches(
                        state.segment_colors[index],
                        normalize_kelvin(bar_intent, profile),
                        profile,
                    )
                    for index in source_indices
                )
            ):
                return None
            covered.update(source_indices)
            for index in source_indices:
                intents[index] = normalize_kelvin(bar_intent, profile) if bar_intent else 0
            continue
        source_palette: dict[int, int] | None = None
        if palette_fallback is not None:
            source_palette = {index: palette_fallback[index] for index in source_indices}
        for position in source.segments:
            index = position - 1
            if index >= len(intents):
                return None
            covered.add(index)
            intent = intents[index]
            if state.segment_kelvin is None and legacy is not None:
                if isinstance(legacy, tuple) and state.segment_colors[index] != legacy:
                    return None
                intent = legacy if type(legacy) is int else 0
            if intent is None:
                intent = native
            if (
                intent is None
                and whole_kelvin_override
                and state.static_colour_observed
                and state.color_temp_kelvin is not None
            ):
                intent = state.color_temp_kelvin
            if intent is None and source_palette is not None:
                intent = source_palette[index]
            if intent is None and (
                state.static_rgb_known or source.palette_restore or not profile.supports_color_temperature
            ):
                intent = 0
            if intent is None or native is not None and native != intent:
                return None
            if whole_kelvin_override and intent:
                if state.color_temp_kelvin is None or normalize_kelvin(
                    state.color_temp_kelvin, profile
                ) != normalize_kelvin(intent, profile):
                    return None
            elif (
                intent
                and native != intent
                and not kelvin_rendering_matches(
                    state.segment_colors[index], normalize_kelvin(intent, profile), profile
                )
            ):
                return None
            intents[index] = normalize_kelvin(intent, profile) if intent else 0
    if covered != set(range(profile.segment_count)) or any(value is None for value in intents):
        return None
    if whole_kelvin_override and any(intents) and len(set(intents)) != 1:
        return None
    return tuple(value for value in intents if value is not None)


def _palette_recovered_intents(
    colours: tuple[tuple[int, int, int], ...],
    profile: ModelProfile,
    *,
    known_intents: tuple[int | None, ...] | None = None,
) -> tuple[int, ...]:
    recovered = tuple(
        kelvin if kelvin is not None and normalize_kelvin(kelvin, profile) == kelvin else 0
        for kelvin in (table_rgb_kelvin(rgb) for rgb in colours)
    )
    if profile.supports_segment_color_temperature:
        return recovered
    if (
        profile.supports_color_temperature
        and len(set(colours)) == 1
        and recovered[0] > 0
        and (known_intents is None or all(intent in (None, recovered[0]) for intent in known_intents))
    ):
        return recovered
    return (0,) * len(colours)


def static_segment_kelvin(state: PriorControlState, profile: ModelProfile) -> tuple[int, ...] | None:
    if has_segmented_sources(profile):
        return source_segment_kelvin(state, profile)
    if state.segment_colors is None or len(state.segment_colors) != profile.segment_count:
        return None
    if restorable_bar_white(state, profile):
        assert state.left_bar_kelvin is not None and state.right_bar_kelvin is not None
        half = profile.segment_count // 2
        return (normalize_kelvin(state.left_bar_kelvin, profile),) * half + (
            normalize_kelvin(state.right_bar_kelvin, profile),
        ) * half
    fallback = (
        state.color_temp_kelvin
        if state.color_temp_kelvin is not None and not profile.segment_colour_mode_ambiguous
        else 0
        if not profile.segment_colour_mode_ambiguous
        else None
    )
    if state.segment_kelvin is not None:
        intents = state.segment_kelvin
        if len(intents) != profile.segment_count:
            return None
    elif state.color_temp_kelvin is not None and not profile.segment_colour_mode_ambiguous:
        intents = (state.color_temp_kelvin,) * profile.segment_count
    elif state.static_rgb_known:
        intents = (0,) * profile.segment_count
    elif profile.static_palette_recovery and state.static_colour_observed:
        intents = _palette_recovered_intents(state.segment_colors, profile)
    elif not profile.segment_colour_mode_ambiguous:
        intents = (0,) * profile.segment_count
    else:
        return None
    palette_fallback = (
        _palette_recovered_intents(state.segment_colors, profile, known_intents=intents)
        if profile.static_palette_recovery and state.static_colour_observed
        else None
    )
    result: list[int] = []
    for index, (rgb, raw_intent) in enumerate(zip(state.segment_colors, intents, strict=True)):
        if raw_intent is None:
            if state.static_rgb_known:
                raw_intent = 0
            elif palette_fallback is not None:
                raw_intent = palette_fallback[index]
            elif state.segment_kelvin is not None and (
                profile.segment_colour_mode_ambiguous or state.color_temp_kelvin is not None
            ):
                return None
            elif fallback is not None:
                raw_intent = fallback
            else:
                return None
        intent = normalize_kelvin(raw_intent, profile) if raw_intent else 0
        if intent and (not profile.supports_color_temperature or not kelvin_rendering_matches(rgb, intent, profile)):
            return None
        result.append(intent)
    if profile.kelvin_renders_device_white:
        rendered_by_kelvin: dict[int, tuple[int, int, int]] = {}
        for rgb, intent in zip(state.segment_colors, result, strict=True):
            if intent and rendered_by_kelvin.setdefault(intent, rgb) != rgb:
                return None
    return tuple(result)


class StaticRecoveryStrategy(StrEnum):
    PROJECTOR = "projector"
    NATIVE_SOURCE = "native_source"
    BAR_WHITE = "bar_white"
    PALETTE = "palette"
    PURE_RGB = "pure_rgb"
    WHOLE_KELVIN = "whole_kelvin"
    SEGMENT_KELVIN = "segment_kelvin"
    COMPOUND_KELVIN_RGB = "compound_kelvin_rgb"
    SCALAR_RGB = "scalar_rgb"
    SCALAR_KELVIN = "scalar_kelvin"


@dataclass(frozen=True, slots=True)
class StaticOffGuard:
    check: Callable[[], None]
    baseline: PriorControlState | None = None

    def __call__(self) -> None:
        self.check()


def compound_static_recovery_authorized(coordinator: _CoordinatorBase, profile: ModelProfile) -> bool:
    identity_fields = profile.static_recovery_identity_fields
    return (
        profile.supports_compound_static_recovery
        and coordinator.effect_authorization_profile.supports_compound_static_recovery
        and (identity_fields is None or coordinator.identity_fields_confirmed(identity_fields))
    )


@dataclass(frozen=True, slots=True)
class StaticRecoveryVerification:
    segment_colors: tuple[tuple[int, int, int], ...] | None = None
    segment_brightness: tuple[int, ...] | None = None
    segment_kelvin: tuple[int, ...] | None = None
    left_bar_kelvin: int | None = None
    right_bar_kelvin: int | None = None
    rgb_color: tuple[int, int, int] | None = None
    color_temp_kelvin: int | None = None
    independently_observed: bool = False


@dataclass(frozen=True)
class PreparedStaticRecovery:
    captured: PriorControlState
    state: PriorControlState
    packets: tuple[bytes, ...]
    strategy: StaticRecoveryStrategy
    verification: StaticRecoveryVerification
    profile: ModelProfile
    generation: int
    subscription: object | None
    native_writes: tuple[PreparedSourceValue, ...] = ()
    off_guard: Callable[[], None] | None = None

    @property
    def whole_kelvin(self) -> bool:
        return self.strategy in {
            StaticRecoveryStrategy.WHOLE_KELVIN,
            StaticRecoveryStrategy.COMPOUND_KELVIN_RGB,
        } or (
            self.strategy in {StaticRecoveryStrategy.PALETTE, StaticRecoveryStrategy.NATIVE_SOURCE}
            and not self.profile.supports_segment_color_temperature
            and self.state.color_temp_kelvin is not None
        )

    def check(self, coordinator: _CoordinatorBase) -> None:
        transition = coordinator._mode_transition
        coordinator._reconcile_authorization()
        if not same_control_profile(coordinator.profile, self.profile):
            raise ValueError("The colour restoration profile changed")
        if coordinator._profile_generation != self.generation:
            raise ValueError("The colour restoration generation changed")
        if self.strategy is StaticRecoveryStrategy.COMPOUND_KELVIN_RGB and not compound_static_recovery_authorized(
            coordinator, self.profile
        ):
            raise ValueError("The compound colour restoration identity is no longer authorised")
        if self.subscription is not None and coordinator._notification_token is not self.subscription:
            raise ValueError("The colour restoration subscription changed")
        if transition is not None and transition.owner is asyncio.current_task() and transition.superseded:
            raise ValueError("The colour restoration was superseded")
        if self.off_guard is not None and (
            transition is None
            or transition.owner is not asyncio.current_task()
            or transition.purpose is not ModeTransitionPurpose.RECOVERY
            or transition.snapshot is None
        ):
            raise ValueError("The colour restoration transition changed")
        if self.off_guard is not None:
            self.off_guard()


@dataclass(frozen=True, slots=True)
class _PreparedRetainedSceneRestore:
    body: RetainedSceneBody
    scene: SceneEntry
    packets: tuple[bytes, ...]


class _RecoveryMixin(_CoordinatorBase):
    def _static_recovery_error(self) -> HomeAssistantError:
        return HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="projector_recovery_not_ready"
            if self.profile.projector_grammar is not None
            else "recovery_not_ready",
        )

    def _recovery_brightness_supported(self) -> bool:
        profile = self._authorization_profile() if get_profile(self.model).requires_pact_confirmation else self.profile
        operations = profile.command_operations
        return operations is None or "brightness" in operations

    def _recovery_brightness_known(self, state: PriorControlState) -> bool:
        return state.brightness_pct_known is not False and self._recovery_brightness_supported()

    def require_static_baseline(self) -> PriorControlState:
        if self._pre_mode_snapshot is None:
            raise self._static_recovery_error()
        return self._pre_mode_snapshot

    def static_mode_confirmed(self) -> bool:
        return (
            self.color_mode is ParsedMode.COLOUR
            and self._observed_color_mode is ParsedMode.COLOUR
            and self.source_field_fresh("color_mode")
            and self.effect is None
            and self.scene_code is None
            and self.diy_code is None
            and self.music_mode in (None, "off")
            and self.video_mode in (None, "off")
        )

    async def async_preflight_static_off(self) -> Callable[[], None] | None:
        async with async_control_intent(self, ControlIntent.BACKGROUND), self.async_mode_transition():
            if not self.profile.supports_color_mode_readback:
                self.require_static_baseline()
                return None
            revision = self._field_revisions.get("color_mode", 0)
            try:
                refreshed = await self.refresh_state(
                    RefreshRequest(
                        query_segments=False,
                        query_native_settings=False,
                        required_domains=self.profile.read_domains & {ReadDomain.COLOUR_MODE, ReadDomain.MODE},
                    )
                )
            except BleakError as error:
                raise self._static_recovery_error() from error
            if (
                refreshed is not True
                or self._field_revisions.get("color_mode", 0) <= revision
                or not self.source_field_fresh("color_mode")
            ):
                raise self._static_recovery_error()
            static = self.static_mode_confirmed()
            history = self._pre_mode_snapshot
            snapshot = None if static else history or await self.async_prepare_static_baseline()
            if not static and self._observed_color_mode in (None, ParsedMode.UNKNOWN, ParsedMode.COLOUR):
                raise self._static_recovery_error()
            selector_revision = self._selector_revision
            subscription = self._notification_token
            generation = self._profile_generation

            def check() -> None:
                if (
                    subscription is not self._notification_token
                    or generation != self._profile_generation
                    or not self.source_field_fresh("color_mode")
                    or (
                        not self.static_mode_confirmed()
                        if static
                        else self._selector_revision != selector_revision
                        or self._pre_mode_snapshot is not history
                        or (
                            history is None
                            and (
                                (current := self._capture_retained_static_palette()) is None
                                or snapshot is None
                                or not self._same_static_appearance(snapshot, current)
                            )
                        )
                    )
                ):
                    raise self._static_recovery_error()

            return StaticOffGuard(check, snapshot if history is None else None)

    def _static_history_profile_current(self, *, require_identity: bool = True) -> bool:
        profile = self._pre_mode_profile
        if self._pre_mode_snapshot is None and self._incomplete_static_exit is None:
            return False
        if profile is None:
            self._discard_static_baseline()
            return False
        if self._pre_mode_needs_qualification:
            identity_fields = profile.static_identity_fields | (
                profile.profile_identity_fields
                | profile.effect_identity_fields
                | frozenset(video_identity_fields(profile))
                if profile.static_recovery_identity_fields is None
                else profile.static_recovery_identity_fields
            )
            if (
                require_identity
                and (
                    profile.projector_grammar is not None
                    and not self.identity_fields_confirmed(frozenset({"pact"}))
                    or not self.identity_fields_confirmed(identity_fields)
                )
                or profile.segment_count_ic_divisor is not None
                and not self._physical_ic_count_confirmed
                or profile.configured_string_counts
                and not self._configured_strings_confirmed
            ):
                return False
        current = self._as_coordinator._authorization_profile()
        version_qualified_static_wire = get_profile(self.model).requires_pact_confirmation and bool(
            profile.static_identity_fields
        )
        original_static_continuity = (
            profile.command_grammar == current.command_grammar
            and profile.status_grammar == current.status_grammar
            and (
                version_qualified_static_wire
                or (profile.static_outbound_transform or profile.outbound_transform)
                == (current.static_outbound_transform or current.outbound_transform)
            )
            and profile.segment_count == current.segment_count
            and profile.segment_group_size == current.segment_group_size
            and profile.physical_ic_count == current.physical_ic_count
            and profile.configured_string_counts == current.configured_string_counts
            and profile.light_sources == current.light_sources
            and profile.native_zones == current.native_zones
            and profile.static_readback_echoes_color == current.static_readback_echoes_color
            and profile.static_readback_kelvin == current.static_readback_kelvin
            and profile.static_readback_zero_kelvin_is_rgb == current.static_readback_zero_kelvin_is_rgb
            and profile.kelvin_readback_ignores_segment_rgb == current.kelvin_readback_ignores_segment_rgb
            and profile.static_palette_recovery == current.static_palette_recovery
            and profile.supports_compound_static_recovery == current.supports_compound_static_recovery
            and profile.supports_color_temperature == current.supports_color_temperature
            and profile.supports_segments == current.supports_segments
            and profile.supports_segment_writes == current.supports_segment_writes
            and profile.supports_segment_brightness == current.supports_segment_brightness
            and profile.supports_segment_color_temperature == current.supports_segment_color_temperature
        )
        static_continuity = same_control_profile(profile, current) or original_static_continuity
        if not static_continuity:
            self._discard_static_baseline()
            return False
        return True

    @asynccontextmanager
    async def _async_qualified_static_history(self, *, require_identity: bool = True) -> AsyncIterator[None]:
        with self._reserve_geometry_read():
            async with self.async_mask_transaction():
                foreground = self._control_arbiter.foreground_generation
                subscription = self._notification_token
                observations = {
                    field: self._field_revisions.get(field, 0) for field in ("color_mode", "segment_colors")
                }
                async with self._lock:
                    client = self._client
                    if client is None or not client.is_connected:
                        client = await self._ensure_connected()
                    profile = self._pre_mode_profile
                    if (
                        self._pre_mode_needs_qualification
                        and profile is not None
                        and profile.projector_grammar is not None
                    ):
                        await self._as_coordinator._async_require_identity(client, frozenset({"pact"}))
                if foreground != self._control_arbiter.foreground_generation:
                    raise ValueError("Static restoration ownership changed; refresh and retry")
                if subscription is not None and subscription is not self._notification_token:
                    raise ValueError("Static restoration subscription changed; refresh and retry")
                if (
                    self._incomplete_static_exit is None
                    and self.color_mode is ParsedMode.COLOUR
                    and any(self._field_revisions.get(field, 0) != revision for field, revision in observations.items())
                ):
                    self._discard_static_baseline()
                    raise ValueError("Static restoration observations changed; refresh and retry")
                if self._pre_mode_needs_qualification:
                    if not self._static_history_profile_current(require_identity=require_identity):
                        raise self._static_recovery_error()
                    if require_identity:
                        self._pre_mode_needs_qualification = False
                yield

    @asynccontextmanager
    async def async_prepare_static_recovery(
        self, off_guard: Callable[[], None] | None, *, brightness_pct: int | None = None
    ) -> AsyncIterator[PreparedStaticRecovery | None]:
        transition = self._mode_transition
        if (
            transition is None
            or transition.owner is not asyncio.current_task()
            or transition.purpose is not ModeTransitionPurpose.RECOVERY
            or self._control_arbiter.current_task_intent is None
        ):
            raise RuntimeError("Static restoration requires an owned recovery transition")
        if off_guard is not None:
            off_guard()
            if self.static_mode_confirmed():
                incomplete = self._incomplete_static_exit
                if incomplete is not None:
                    current = await self.async_prepare_static_baseline()
                    off_guard()
                    if not self._same_static_appearance(incomplete, current):
                        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="partial_command")
                    attempts = self.control_write_attempts
                    subscription, generation = self._notification_token, self._profile_generation
                    transition.observations_match = lambda: (
                        self.control_write_attempts != attempts
                        or (
                            subscription is self._notification_token
                            and generation == self._profile_generation
                            and self._incomplete_static_exit is incomplete
                            and self.static_mode_confirmed()
                            and self._same_static_appearance(incomplete, self.capture_effect_control_state())
                        )
                    )
                yield None
                if incomplete is not None and not transition.current():
                    raise HomeAssistantError(translation_domain=DOMAIN, translation_key="partial_command")
                self._discard_static_baseline(restored=True)
                return
        async with self._async_qualified_static_history():
            state = self._pre_mode_snapshot or (off_guard.baseline if isinstance(off_guard, StaticOffGuard) else None)
            if state is None:
                raise self._static_recovery_error()
            if brightness_pct is not None and not self._recovery_brightness_supported():
                raise HomeAssistantError(translation_domain=DOMAIN, translation_key="identity_not_ready")
            target = (
                replace(state, brightness_pct=brightness_pct, brightness_pct_known=True)
                if brightness_pct is not None
                else state
            )
            inherited = transition.static_recovery
            prepared = (
                inherited
                if brightness_pct is None and inherited is not None and inherited.captured == target
                else self._prepare_static_colour(target)
            )
            if prepared is None:
                raise self._static_recovery_error()
            attempts = self.control_write_attempts

            def check_before_first_write() -> None:
                # The recovery writes can change mode themselves once the restore has started.
                if off_guard is not None and self.control_write_attempts == attempts:
                    off_guard()

            transition.snapshot = state
            transition.profile = self.profile
            transition.profile_generation = self._profile_generation
            transition.subscription = self._notification_token
            transition.foreground_generation = self._control_arbiter.foreground_generation
            prepared = replace(prepared, off_guard=check_before_first_write)
            prepared.check(self)
            yield prepared

    async def async_prepare_static_baseline(self) -> PriorControlState:
        transition = self._mode_transition
        allow_suspended_history = (
            transition is not None
            and transition.owner is asyncio.current_task()
            and transition.purpose is ModeTransitionPurpose.SELECTION
            and self.color_mode is not ParsedMode.COLOUR
        )
        authorization = self._authorization_profile()
        controls_unavailable = authorization.basic_controls_only or authorization.command_operations == frozenset()
        if controls_unavailable and (self._client is None or not self._client.is_connected):
            async with self._lock:
                await self._ensure_connected()
        authorization = self._authorization_profile()
        if authorization.basic_controls_only or authorization.command_operations == frozenset():
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="identity_not_ready")
        if self._pre_mode_needs_qualification:
            async with self._async_qualified_static_history(require_identity=not allow_suspended_history):
                pass
        if self._authorization_profile().basic_controls_only:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="identity_not_ready")
        profile = self.profile
        transition = self._mode_transition
        baselines = transition.field_baselines if transition is not None else dict(self._field_revisions)

        def fresh(field: str) -> bool:
            return self._field_revisions.get(field, 0) > baselines.get(field, 0) and self.source_field_fresh(field)

        if (
            self.color_mode is not ParsedMode.COLOUR
            and profile.supports_color_mode_readback
            and not fresh("color_mode")
        ):
            if (
                await self.refresh_state(
                    RefreshRequest(
                        query_segments=False,
                        query_native_settings=False,
                        required_domains=profile.read_domains
                        & {ReadDomain.POWER, ReadDomain.COLOUR_MODE, ReadDomain.MODE},
                    )
                )
                is not True
            ):
                raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recovery_read_failed")
        if not same_control_profile(profile, self.profile):
            raise self._static_recovery_error()
        if self.color_mode is ParsedMode.COLOUR and profile.projector_grammar is not None:
            from .projector_runtime import prepare_baseline

            await prepare_baseline(self._as_coordinator)
            projector_baseline = self.capture_effect_control_state()
            if projector_baseline.projector_appearance is None:
                raise self._static_recovery_error()
            return self._qualify_static_baseline(projector_baseline)
        retained_palette = (
            profile.static_palette_readback_in_effects
            and self._pre_mode_snapshot is None
            and self._incomplete_static_exit is None
            and not self._static_history_invalidated
        )
        if self.color_mode is not ParsedMode.COLOUR and not retained_palette:
            baseline = self._pre_mode_snapshot
        else:
            deadline = None
            if (
                profile.can_read(ReadDomain.SEGMENTS)
                and profile.segment_count_ic_divisor is not None
                and not self._segment_layout_confirmed()
            ):
                deadline = time.monotonic() + STATE_QUERY_TIMEOUT
                try:
                    async with asyncio.timeout_at(deadline), self.async_mask_transaction():
                        profile = self.profile
                except (BleakError, TimeoutError, ValueError) as error:
                    raise self._static_recovery_error() from error
            fields = {
                *(("is_on",) if profile.can_read(ReadDomain.POWER) else ()),
                *(
                    ("brightness_pct",)
                    if profile.can_read(ReadDomain.BRIGHTNESS) and self._recovery_brightness_supported()
                    else ()
                ),
                *(("color_mode",) if profile.supports_color_mode_readback else ()),
                *(
                    ("color_temp_kelvin",)
                    if profile.kelvin_readback_ignores_segment_rgb and profile.static_readback_kelvin
                    else ()
                ),
                *(f"boolean_{name}" for name in profile.boolean_controls.intersection(NATIVE_ZONE_CONTROLS)),
                *native_source_fields(profile),
                *source_kelvin_hint_fields(profile),
            }
            segment_fields = (
                {"segment_colors"} if profile.can_read(ReadDomain.SEGMENTS) and profile.supports_segments else set()
            )
            if segment_fields and profile.supports_segment_brightness and self.segment_brightness_readable:
                segment_fields.add("segment_brightness")
            fields |= segment_fields
            missing = {field for field in fields if not fresh(field)}
            refreshed: bool | None
            timeout = STATE_QUERY_TIMEOUT if deadline is None else max(0.0, deadline - time.monotonic())
            if missing and missing <= segment_fields:
                refreshed = (
                    await self.async_refresh_segments()
                    if deadline is None
                    else await self.async_refresh_segments(timeout=timeout)
                )
            elif missing:
                refreshed = await self.refresh_state(
                    RefreshRequest(
                        refresh_all=True,
                        timeout=timeout,
                        query_native_settings=STATIC_RECOVERY_SETTINGS,
                        query_segments=profile.can_read(ReadDomain.SEGMENTS),
                        required_domains=profile.read_domains
                        & {
                            ReadDomain.POWER,
                            ReadDomain.BRIGHTNESS,
                            ReadDomain.COLOUR_MODE,
                            ReadDomain.MODE,
                            ReadDomain.SEGMENTS,
                        },
                    )
                )
            else:
                refreshed = True
            if not same_control_profile(profile, self.profile):
                raise self._static_recovery_error()
            if "segment_colors" in segment_fields and profile.supports_segment_brightness:
                if self.segment_brightness_readable:
                    fields.add("segment_brightness")
                else:
                    fields.discard("segment_brightness")
            if refreshed is not True or any(not fresh(field) for field in fields):
                raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recovery_read_failed")
            baseline = self._pre_mode_snapshot
            if self.color_mode is ParsedMode.COLOUR:
                baseline = self.capture_effect_control_state()
                scalar_field = (
                    "color_temp_kelvin"
                    if self.color_temp_kelvin is not None
                    and (profile.static_readback_kelvin or profile.static_readback_nonzero_kelvin)
                    else "rgb_color"
                    if profile.static_readback_echoes_color
                    else None
                )
                if (
                    not self._power_known
                    or self._recovery_brightness_supported()
                    and not self._brightness_pct_known
                    or profile.kelvin_readback_ignores_segment_rgb
                    and profile.static_readback_kelvin
                    and (self.color_temp_kelvin_source != "observed" or not fresh("color_temp_kelvin"))
                    or not profile.supports_segments
                    and (not self._static_colour_known or scalar_field is not None and not fresh(scalar_field))
                ):
                    baseline = None
            elif retained_palette:
                baseline = self._capture_retained_static_palette()
        qualified = self._qualify_static_baseline(baseline)
        if self.color_mode is ParsedMode.COLOUR:
            self._static_history_invalidated = False
        return qualified

    def _capture_retained_static_palette(self) -> PriorControlState | None:
        profile = self.profile
        zones = profile.boolean_controls.intersection(NATIVE_ZONE_CONTROLS)
        required_fields = (
            "is_on",
            *(("brightness_pct",) if self._recovery_brightness_supported() else ()),
            "color_mode",
            "segment_colors",
            "segment_brightness",
            *(f"boolean_{name}" for name in zones),
        )
        if (
            not profile.static_palette_readback_in_effects
            or not profile.static_palette_recovery
            or not profile.can_read(ReadDomain.SEGMENTS)
            or self.color_mode not in (ParsedMode.SCENE, ParsedMode.DIY, ParsedMode.MUSIC)
            or self._observed_color_mode is not self.color_mode
            or self._pre_mode_snapshot is not None
            or self._incomplete_static_exit is not None
            or self._static_history_invalidated
            or self._notify_started_monotonic is None
            or any(
                not self.source_field_fresh(field)
                or self._field_received_at.get(field, -1) < self._notify_started_monotonic
                for field in required_fields
            )
        ):
            return None
        state = self.capture_effect_control_state()
        if (
            not self._power_known
            or (self._recovery_brightness_supported() and not self._recovery_brightness_known(state))
            or state.segment_colors is None
            or not state.segment_brightness_observed
            or any(getattr(state, name) is None for name in zones)
        ):
            return None
        return replace(
            state,
            mode="colour",
            color_temp_kelvin=None,
            left_bar_kelvin=None,
            right_bar_kelvin=None,
            static_rgb_known=False,
            static_colour_observed=True,
            segment_kelvin=None,
            effect=None,
            scene_code=None,
            diy_code=None,
            music_mode="off",
            video_mode="off",
        )

    def _qualify_static_baseline(self, baseline: PriorControlState | None) -> PriorControlState:
        profile, transition = self.profile, self._mode_transition
        if (
            baseline is not None
            and transition is not None
            and transition.purpose is ModeTransitionPurpose.PREVIEW
            and (has_segmented_sources(profile) or profile.configured_string_counts or profile.projector_grammar)
            and not baseline.static_colour_observed
        ):
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="live_recovery_not_observed")
        prepared = self._prepare_static_colour(baseline) if baseline is not None else None
        if (
            baseline is None
            or prepared is None
            or (
                transition is not None
                and transition.purpose is ModeTransitionPurpose.PREVIEW
                and not prepared.verification.independently_observed
            )
        ):
            _LOGGER.debug(
                "Static effect admission rejected model=%s mode=%s baseline_mode=%s power_known=%s "
                "brightness_known=%s palette_source=%s captured_colours=%s captured_levels=%s "
                "captured_kelvin=%s segment_intents=%s observed=%s rgb_known=%s missing_flags=%s",
                self.model,
                self.color_mode,
                baseline.mode if baseline is not None else None,
                self._power_known,
                self._brightness_pct_known,
                self.segment_state_source,
                baseline is not None and baseline.segment_colors is not None,
                baseline is not None and baseline.segment_brightness is not None,
                baseline.color_temp_kelvin if baseline is not None else None,
                baseline.segment_kelvin if baseline is not None else None,
                baseline.static_colour_observed if baseline is not None else None,
                baseline.static_rgb_known if baseline is not None else None,
                sorted(
                    name
                    for name in profile.boolean_controls.intersection(NATIVE_ZONE_CONTROLS)
                    if baseline is None or getattr(baseline, name) is None
                ),
            )
            raise self._static_recovery_error()
        if transition is not None:
            transition.static_recovery = prepared
        if transition is not None and transition.purpose is not ModeTransitionPurpose.RECOVERY:
            selector_revision = self._selector_revision
            from_static = self.color_mode is ParsedMode.COLOUR
            transition.observations_match = lambda: (
                self._selector_revision == selector_revision
                and (
                    self._same_static_appearance(
                        baseline,
                        self.capture_effect_control_state(),
                        prepared=prepared,
                    )
                    if from_static
                    else self._pre_mode_snapshot is baseline
                    or (
                        self._pre_mode_snapshot is None
                        and (current := self._capture_retained_static_palette()) is not None
                        and self._same_static_appearance(baseline, current, prepared=prepared)
                    )
                )
            )
        return baseline

    def _same_static_appearance(
        self,
        target: PriorControlState,
        current: PriorControlState,
        *,
        prepared: PreparedStaticRecovery | None = None,
    ) -> bool:
        profile = self.profile
        target_plan = (
            prepared
            or (
                self._incomplete_static_recovery
                if target is self._incomplete_static_exit and self._incomplete_static_recovery is not None
                else None
            )
            or self._prepare_static_colour(target)
        )
        current_plan = self._prepare_static_colour(current)
        if target_plan is None or current_plan is None:
            return False
        if profile.projector_grammar is not None:
            return (
                current.mode == target.mode == "colour"
                and current.is_on == target.is_on
                and (not self._recovery_brightness_known(target) or current.brightness_pct == target.brightness_pct)
                and target.projector_appearance is not None
                and target.projector_appearance == current.projector_appearance
            )
        fields = (
            "is_on",
            *profile.boolean_controls.intersection(NATIVE_ZONE_CONTROLS),
            *(("brightness_pct",) if self._recovery_brightness_known(target) else ()),
            *native_source_fields(profile),
            *source_kelvin_hint_fields(profile),
            *(("left_bar_kelvin", "right_bar_kelvin") if profile.setting_grammar_has("paired_bar_settings") else ()),
        )
        target_verification = target_plan.verification
        current_verification = current_plan.verification
        matching_palette = (
            current_verification.segment_colors is not None
            and target_verification.segment_colors is not None
            and current_verification.segment_kelvin is not None
            and target_verification.segment_kelvin is not None
            and current_verification.segment_kelvin == target_verification.segment_kelvin
            and len(current_verification.segment_colors)
            == len(target_verification.segment_colors)
            == len(target_verification.segment_kelvin)
            and all(
                bool(
                    target_plan.captured.left_bar_kelvin
                    if index < profile.segment_count // 2
                    else target_plan.captured.right_bar_kelvin
                )
                or not (profile.static_palette_recovery and table_rgb_kelvin(expected) == intent)
                and intent > 0
                or actual == expected
                for index, (actual, expected, intent) in enumerate(
                    zip(
                        current_verification.segment_colors,
                        target_verification.segment_colors,
                        target_verification.segment_kelvin,
                        strict=True,
                    )
                )
            )
        )
        return (
            current.mode == target.mode == "colour"
            and all(getattr(current_plan.state, field) == getattr(target_plan.state, field) for field in fields)
            and (target.static_gradual is None or current.static_gradual == target.static_gradual)
            and (
                matching_palette and current_verification.segment_brightness == target_verification.segment_brightness
                if profile.supports_segments
                else current_verification.color_temp_kelvin == target_verification.color_temp_kelvin
                and (
                    target_verification.color_temp_kelvin is not None
                    or current_verification.rgb_color == target_verification.rgb_color
                )
            )
        )

    def capture_effect_control_state(self) -> PriorControlState:
        transition = self._mode_transition
        gradual_observed = self.source_field_fresh("static_gradual") and (
            transition is None
            or transition.owner is not asyncio.current_task()
            or self._field_revisions.get("static_gradual", 0) > transition.field_baselines.get("static_gradual", 0)
        )
        current_source_layout = (
            self._client is not None
            and self._client.is_connected
            and self._notify_started_monotonic is not None
            and self._field_received_at.get("segment_colors", -1) >= self._notify_started_monotonic
            and self._field_received_at.get("color_mode", -1) >= self._notify_started_monotonic
            and self._observed_mode_write_generation == self._mode_write_generation
            and self._observed_mode_profile_generation == self._profile_generation
        )
        guarded_colours = any(
            not segment_colour_matches(self._as_coordinator, index, self.segment_colors[index], expected[0])
            for index in range(len(self.segment_colors))
            if (expected := self._expected_state.get(f"segment_colour_{index}")) is not None
        )
        observed_segments = (
            not guarded_colours
            and self.segment_state_source == "observed"
            and (not self.profile.supports_segments or current_source_layout)
        )
        delivered_segments = (
            self.profile.supports_segments
            and not guarded_colours
            and not self.profile.can_read(ReadDomain.SEGMENTS)
            and self.color_mode is ParsedMode.COLOUR
            and len(self.segment_kelvin) == self.profile.segment_count
            and all(value is not None for value in self.segment_kelvin)
        )
        known_segments = observed_segments or delivered_segments
        zone_flags = {
            name: value
            for name, value in self.boolean_control_state.items()
            if name in NATIVE_ZONE_CONTROLS
            and self._notify_started_monotonic is not None
            and self._field_received_at.get(f"boolean_{name}", -1) >= self._notify_started_monotonic
        }
        if self.profile.minimum_enabled_sources:
            zone_flags = self._as_coordinator._fresh_source_power() or {}
        # active_mode hides the resident mode while powered off and maps unknown to colour.
        mode = (
            "unknown"
            if self.color_mode is ParsedMode.UNKNOWN or self.color_mode is ParsedMode.COLOUR and self.color_temp_unknown
            else "custom"
            if self.diy_code is not None
            else "scene"
            if self.effect is not None or self.scene_code is not None
            else "music"
            if self.color_mode is ParsedMode.MUSIC or self.music_mode not in (None, "off")
            else "video"
            if self.video_mode not in (None, "off")
            else "colour"
        )
        observed_controls: dict[str, int | None] = {
            name: getattr(self, name)
            if self._notify_started_monotonic is not None
            and self._field_received_at.get(name, -1) >= self._notify_started_monotonic
            else None
            for name in ("top_kelvin", "bottom_kelvin", "bottom_brightness", "ripple_speed")
        }
        music_colour = self.music_color
        if mode == "music" and self.music_mode in self.profile.music_modes:
            variant = music_variant(self.profile, music_code_for(self.model, self.music_mode, profile=self.profile))
            if (
                variant
                and variant.fixed_colour_default is not None
                and not self._as_coordinator.source_field_fresh("music_color")
            ):
                music_colour = None
        kelvin_readback_fresh = not (
            self.profile.kelvin_readback_ignores_segment_rgb and self.profile.static_readback_kelvin
        ) or (
            self.color_temp_kelvin_source == "observed"
            and self.source_field_fresh("color_mode")
            and self.source_field_fresh("color_temp_kelvin")
        )
        return PriorControlState(
            mode=mode,
            is_on=self.is_on,
            brightness_pct=self.brightness_pct,
            brightness_pct_known=(
                False
                if not self._recovery_brightness_supported() or not self._brightness_pct_evidence.baseline_qualified
                else None
            ),
            rgb_color=self.rgb_color,
            projector_appearance=(
                self.projector_appearance
                if self.projector_mode_active
                and self._projector_token is self._notification_token
                and self._notification_token is not None
                and self._projector_generation == self._profile_generation
                else None
            ),
            color_temp_kelvin=self.color_temp_kelvin if kelvin_readback_fresh else None,
            static_rgb_known=self._static_rgb_known
            and (self.segment_state_source == "observed" or delivered_segments)
            or not self.profile.supports_segments
            and not self.projector_mode_active
            and self._static_colour_known
            and self.color_temp_kelvin is None,
            static_gradual=self.static_gradual if self.color_mode is ParsedMode.COLOUR and gradual_observed else None,
            static_colour_observed=self.color_mode is ParsedMode.COLOUR
            and (
                self.projector_appearance_observed
                and self.source_field_fresh("projector_appearance")
                or observed_segments
                and kelvin_readback_fresh
                and self.profile.can_read(ReadDomain.SEGMENTS)
                or not self.profile.supports_segments
                and not self.projector_mode_active
                and self._static_colour_known
                and self.source_field_fresh("color_mode")
                and self.source_field_fresh("color_temp_kelvin" if self.color_temp_kelvin is not None else "rgb_color")
                and (
                    self.color_temp_kelvin_source == "observed"
                    if self.color_temp_kelvin is not None
                    else self.rgb_color_source == "observed"
                )
            ),
            panel_enabled=zone_flags.get("panel_enabled"),
            ring_enabled=zone_flags.get("ring_enabled"),
            left_bar_enabled=zone_flags.get("left_bar_enabled"),
            right_bar_enabled=zone_flags.get("right_bar_enabled"),
            pole_enabled=zone_flags.get("pole_enabled"),
            base_enabled=zone_flags.get("base_enabled"),
            source_0_enabled=zone_flags.get("source_0_enabled"),
            source_1_enabled=zone_flags.get("source_1_enabled"),
            top_enabled=zone_flags.get("top_enabled"),
            middle_enabled=zone_flags.get("middle_enabled"),
            side_enabled=zone_flags.get("side_enabled"),
            bottom_enabled=zone_flags.get("bottom_enabled"),
            segment_kelvin=tuple(
                value
                if (expected := self._expected_state.get(f"segment_colour_{index}")) is None
                or segment_colour_matches(self._as_coordinator, index, self.segment_colors[index], expected[0])
                else None
                for index, value in enumerate(self.segment_kelvin)
            )
            if known_segments
            and kelvin_readback_fresh
            and self.color_mode is ParsedMode.COLOUR
            and len(self.segment_kelvin) == self.profile.segment_count
            else None,
            top_kelvin=observed_controls["top_kelvin"],
            bottom_kelvin=observed_controls["bottom_kelvin"],
            bottom_brightness=observed_controls["bottom_brightness"],
            ripple_speed=observed_controls["ripple_speed"],
            left_bar_kelvin=self.left_bar_kelvin
            if self._notify_started_monotonic is not None
            and self._field_received_at.get("left_bar_kelvin", -1) >= self._notify_started_monotonic
            else None,
            right_bar_kelvin=self.right_bar_kelvin
            if self._notify_started_monotonic is not None
            and self._field_received_at.get("right_bar_kelvin", -1) >= self._notify_started_monotonic
            else None,
            segment_colors=tuple(self.segment_colors) if known_segments else None,
            segment_brightness=tuple(self.segment_brightness)
            if known_segments and (self.segment_brightness_readable or all(self.segment_brightness_known))
            else None,
            segment_brightness_observed=bool(known_segments and observed_segments and self.segment_brightness_readable),
            effect=self.effect,
            scene_code=self.scene_code,
            diy_code=self.diy_code,
            diy_companion=self.diy_companion
            if self.color_mode is ParsedMode.DIY
            and self._notify_started_monotonic is not None
            and self._field_received_at.get("diy_companion", -1) >= self._notify_started_monotonic
            else None,
            music_mode=self.music_mode,
            music_model=self.model,
            music_parameters=capture_music_parameters(self, self.profile, self.music_mode),
            music_palette=self.music_palette,
            music_body=self.music_body,
            video_mode=self.video_mode,
            video_parameters=dict(self.video_parameters) if self.video_parameters is not None else None,
            whole_relative_brightness=self.whole_relative_brightness,
            music_sensitivity=self.music_sensitivity,
            music_calm=self.music_calm,
            music_color=music_colour,
            video_full_screen=self.video_full_screen,
            video_saturation=self.video_saturation,
            video_mode_saturation_byte=(
                self.video_mode_saturation_byte
                if mode == "video"
                and (
                    self._notify_started_monotonic is None
                    or self._field_received_at.get("video_mode_saturation_byte", -1) >= self._notify_started_monotonic
                )
                else None
            ),
            video_sound_effects=self.video_sound_effects,
            video_sound_effects_softness=self.video_sound_effects_softness,
            video_sensitivity=self.video_sensitivity,
            video_hdmi_input=self.video_hdmi_input,
            hdmi_box_light=self.hdmi_box_light,
            hdmi_box_brightness=self.hdmi_box_brightness,
            hdmi_box_automatic=self.hdmi_box_automatic,
            hdmi_box_effect=self.hdmi_box_effect,
            video_color_calibration=self.video_color_calibration,
            white_balance_red=self.white_balance_red,
            white_balance_blue=self.white_balance_blue,
            white_balance_flag=self.white_balance_flag,
            white_balance_default_flag=self.white_balance_default_flag,
            white_balance_default_red=self.white_balance_default_red,
            white_balance_default_blue=self.white_balance_default_blue,
            white_balance_scalar=self.white_balance_scalar,
            relative_brightness=self.relative_brightness,
            relative_brightness_left=self.relative_brightness_left,
            relative_brightness_top=self.relative_brightness_top,
            relative_brightness_right=self.relative_brightness_right,
            relative_brightness_bottom=self.relative_brightness_bottom,
            relative_brightness_strip_left=self.relative_brightness_strip_left,
            relative_brightness_strip_right=self.relative_brightness_strip_right,
            blank_screen=self.blank_screen,
            black_border=self.black_border,
            hdr_enabled=self.hdr_enabled,
            hdr_contrast=self.hdr_contrast,
            blank_screen_detection=self.blank_screen_detection,
            blank_screen_low_brightness_duration_seconds=self.blank_screen_low_brightness_duration_seconds,
            blank_screen_same_tone_duration_seconds=self.blank_screen_same_tone_duration_seconds,
            blank_screen_duration_seconds=self.blank_screen_duration_seconds,
        )

    def preview_recovery_target_available(self, state: PriorControlState) -> bool:
        profile = self.profile
        if not video_restore_target_available(profile, state):
            return False
        native_zones = profile.boolean_controls.intersection(NATIVE_ZONE_CONTROLS)
        expected = {name: value for name in native_zones if (value := getattr(state, name)) is not None}
        if profile.minimum_enabled_sources and (
            set(expected) != native_zones
            or not (
                profile.minimum_enabled_sources
                <= sum(expected.values())
                <= (profile.maximum_enabled_sources or len(native_zones))
            )
            or any(sum(expected.get(name, False) for name in group) > 1 for group in profile.exclusive_source_groups)
        ):
            return False
        if self._prepare_native_sources(state) is None:
            return False
        authorization = self._authorization_profile()
        strict = get_profile(self.model).requires_pact_confirmation
        if state.mode == "colour":
            return self._prepare_static_colour(state) is not None
        if state.mode == "custom":
            return (
                state.diy_code is not None
                and profile.supports_custom_effects
                and profile.diy_upload_transport != "single"
                and (not profile.command_grammar_has("diy_companion_required") or state.diy_companion is not None)
                and (not strict or authorization.supports_custom_effects)
            )
        if state.mode == "scene":
            from .effect_catalogue import scene_activated_native_diy_selectors

            native_selectors = set(scene_activated_native_diy_selectors(self.model, profile=profile))
            if profile.supports_advanced_effects and profile.advanced_diy_selector is not None:
                native_selectors.add(profile.advanced_diy_selector)
            if profile.authored_palette_scene_selector is not None and profile_supports_workflow(
                profile, CapabilityWorkflow.EDITED_PALETTE_SCENES
            ):
                native_selectors.add(profile.authored_palette_scene_selector)
            if state.scene_code in native_selectors:
                return False
            resolved = (
                resolve_scene_code(
                    self.model,
                    state.scene_code,
                    preferred_key=state.effect,
                    profile=profile,
                )
                if state.scene_code is not None
                else None
            )
            if resolved is None:
                if state.effect is None:
                    return False
                scene = MODEL_SCENES.get(self.model, {}).get(canonical_scene_key(self.model, state.effect))
            else:
                _scene_name, scene = resolved
            if scene is None or not scene_supported(scene, profile) or (strict and not authorization.supports_scenes):
                return False
            try:
                requires_upload = self._scene_requires_upload(scene, profile=profile)
            except ValueError:
                return False
            if not requires_upload:
                return True
            retained = self.scene_body
            return retained is not None and self._prepare_retained_scene_restore(state, retained) is not None
        if state.mode == "music":
            return (not strict or state.music_mode in authorization.music_modes) and self._prepare_music_restore(
                state
            ) is not None
        if state.mode == "video":
            try:
                from .generated_protocol_adapter import validate_video_parameters

                validate_video_parameters(profile.video_grammar, state.video_parameters or {})
            except ValueError:
                return False
            states = video_control_states(profile, self)
            for _name, attr, control in _VIDEO_VALUE_FIELDS:
                if (
                    states.get(control) is CapabilityState.SUPPORTED
                    and (state.video_restore_controls is None or control in state.video_restore_controls)
                    and getattr(state, attr) is None
                ):
                    return False
            return (
                profile.supports_video_mode
                and state.video_mode in {"movie", "game"}
                and (not strict or authorization.supports_video_mode)
            )
        return False

    def _prepare_retained_scene_restore(
        self,
        state: PriorControlState,
        retained: RetainedSceneBody,
    ) -> _PreparedRetainedSceneRestore | None:
        from .effect_catalogue import scene_activated_native_diy_selectors
        from .native_scenes import build_native_scene_packets

        profile = self.profile
        if (
            state.mode != "scene"
            or state.scene_code is None
            or state.scene_code != retained.selector
            or retained.subscription is not self._notification_token
            or retained.profile_generation != self._profile_generation
            or retained.route_signature
            != (
                profile.command_grammar,
                profile.effect_grammar,
                profile.selector_only_scene_bits,
                profile.authored_palette_scene_selector if retained.authored_palette else None,
            )
            or retained.physical_ic_count != profile.physical_ic_count
            or retained.rgbic_scene_v0 != profile.rgbic_scene_v0
            or not profile.supports_scenes
            or scene_code_is_ambiguous(self.model, retained.selector, profile=profile)
        ):
            return None
        authorization = self._authorization_profile()
        if get_profile(self.model).requires_pact_confirmation and not authorization.supports_scenes:
            return None
        shared_selectors = set(scene_activated_native_diy_selectors(self.model, profile=profile))
        if profile.advanced_diy_selector is not None and profile.supports_advanced_effects:
            shared_selectors.add(profile.advanced_diy_selector)
        if profile.authored_palette_scene_selector is not None:
            shared_selectors.add(profile.authored_palette_scene_selector)
        shared_selectors.update(selector for _name, _subtype, selector in profile.shared_scene_carriers)
        shared_selectors.update(selector for _name, _subtype, selector in profile.workshop_carriers)
        if retained.selector in shared_selectors:
            return None
        catalogue = MODEL_SCENES.get(self.model, {})
        scene = catalogue.get(retained.scene_key)
        if scene is None:
            scene = next(
                (
                    entry
                    for entry in catalogue.values()
                    if entry.scene_id == retained.scene_id and entry.effect_id == retained.effect_id
                ),
                None,
            )
        if (
            scene is None
            or scene.scene_id != retained.scene_id
            or scene.effect_id != retained.effect_id
            or not scene.param
            or not scene_supported(scene, profile)
        ):
            return None
        scene = scene_for_profile(scene, profile)
        try:
            if (
                scene_selector_code(
                    self.model,
                    scene,
                    profile=profile,
                    authored=retained.authored_palette,
                )
                != retained.selector
            ):
                return None
            packets = tuple(
                build_native_scene_packets(
                    self.model,
                    scene,
                    speed_index=retained.speed_index,
                    canonical_body=retained.canonical_body,
                    profile=profile,
                    authored_palette=retained.authored_palette,
                )
            )
        except ValueError:
            return None
        if packets != retained.packets:
            return None
        return _PreparedRetainedSceneRestore(retained, scene, packets)

    def _scene_requires_upload(
        self,
        scene: SceneEntry,
        *,
        profile: ModelProfile | None = None,
    ) -> bool:
        from .native_scenes import build_native_scene_packets

        effective_profile = self.profile if profile is None else profile
        return len(build_native_scene_packets(self.model, scene, profile=effective_profile)) > 1

    def _cold_scene_restore_body_missing(self, state: PriorControlState) -> bool:
        if state.mode != "scene":
            return False
        resolved = (
            resolve_scene_code(
                self.model,
                state.scene_code,
                preferred_key=state.effect,
                profile=self.profile,
            )
            if state.scene_code is not None
            else None
        )
        scene = None if resolved is None else resolved[1]
        if scene is None and state.effect is not None:
            scene = MODEL_SCENES.get(self.model, {}).get(canonical_scene_key(self.model, state.effect))
        if scene is None:
            return False
        try:
            return self._scene_requires_upload(scene)
        except ValueError:
            return True

    async def async_restore_effect_control_state(
        self,
        state: PriorControlState | PreparedStaticRecovery,
        *,
        overwritten_diy_code: int | None,
        retained_scene_body: RetainedSceneBody | None = None,
        require_complete_scene_body: bool = False,
    ) -> bool:
        outcome = await self.async_restore_effect_control_state_outcome(
            state,
            overwritten_diy_code=overwritten_diy_code,
            retained_scene_body=retained_scene_body,
            require_complete_scene_body=require_complete_scene_body,
        )
        return outcome is EffectRecoveryOutcome.VERIFIED

    async def async_restore_effect_control_state_outcome(
        self,
        state: PriorControlState | PreparedStaticRecovery,
        *,
        overwritten_diy_code: int | None,
        retained_scene_body: RetainedSceneBody | None = None,
        require_complete_scene_body: bool = False,
    ) -> EffectRecoveryOutcome:
        target = state.state if isinstance(state, PreparedStaticRecovery) else state
        if not video_restore_target_available(self.profile, target):
            return EffectRecoveryOutcome.FAILED
        prepared_scene: _PreparedRetainedSceneRestore | None = None
        if target.mode == "scene":
            if (
                require_complete_scene_body
                and retained_scene_body is None
                and self._cold_scene_restore_body_missing(target)
            ):
                return EffectRecoveryOutcome.FAILED
            if retained_scene_body is not None:
                prepared_scene = self._prepare_retained_scene_restore(target, retained_scene_body)
                if prepared_scene is None:
                    return EffectRecoveryOutcome.FAILED
        intent = self._control_arbiter.current_task_intent or ControlIntent.USER
        async with (
            async_control_intent(self, intent),
            self.async_mode_transition(purpose=ModeTransitionPurpose.RECOVERY),
        ):
            transition = self._mode_transition
            if transition is not None and not transition.current():
                return EffectRecoveryOutcome.FAILED
            if target.mode == "colour" and get_profile(self.model).static_identity_fields:
                await self._as_coordinator.async_prepare_identity_gated_control()
            inherited = transition.static_recovery if transition is not None else None
            prepared_candidate = (
                state
                if isinstance(state, PreparedStaticRecovery)
                else inherited
                if inherited is not None and inherited.captured == target
                else self._prepare_static_colour(target)
            )
            deferred_geometry_recovery = (
                not target.is_on
                and target.mode == "colour"
                and prepared_candidate is None
                and self._static_recovery_geometry_matches(target)
            )
            geometry_transaction = (
                target.is_on
                and target.mode == "colour"
                and (prepared_candidate is not None or self._static_recovery_geometry_matches(target))
            )
            with self._reserve_geometry_read() if geometry_transaction else nullcontext():
                async with self.async_mask_transaction() if geometry_transaction else nullcontext():
                    prepared = (
                        state
                        if isinstance(state, PreparedStaticRecovery)
                        else inherited
                        if inherited is not None and inherited.captured == target
                        else self._prepare_static_colour(target)
                    )
                    if prepared is not None:
                        prepared.check(self)
                    elif target.mode == "colour" and not deferred_geometry_recovery:
                        if target.video_restore_controls:
                            await self._restore_video_controls(target)
                        if not target.is_on:
                            await self.send_command(build_power(False, self.model), state_values={"is_on": False})
                            await self.refresh_state(RefreshRequest(on=False))
                        return EffectRecoveryOutcome.FAILED
                    attempts = self.control_write_attempts
                    snapshot = self._pre_mode_snapshot
                    restored = False
                    try:
                        restored = await self._async_restore_prior_control_state(
                            target,
                            overwritten_diy_code=overwritten_diy_code,
                            prepared_colour=prepared,
                            prepared_scene=prepared_scene,
                        ) and (transition is None or transition.current())
                        if not restored:
                            return EffectRecoveryOutcome.FAILED
                        return (
                            EffectRecoveryOutcome.DELIVERED_SELECTOR_CONFIRMED
                            if prepared_scene is not None
                            else EffectRecoveryOutcome.VERIFIED
                        )
                    finally:
                        if (
                            prepared is not None
                            and self.control_write_attempts != attempts
                            and self._pre_mode_snapshot is snapshot
                            and prepared.generation == self._profile_generation
                            and (prepared.subscription is None or prepared.subscription is self._notification_token)
                        ):
                            if restored:
                                self._incomplete_static_exit = None
                                self._incomplete_static_recovery = None
                            else:
                                self._incomplete_static_exit = prepared.state
                                self._incomplete_static_recovery = prepared

    async def _async_restore_prior_control_state(
        self,
        state: PriorControlState,
        *,
        overwritten_diy_code: int | None,
        prepared_colour: PreparedStaticRecovery | None = None,
        prepared_scene: _PreparedRetainedSceneRestore | None = None,
    ) -> bool:
        if state.mode == "custom" and self.profile.diy_upload_transport == "single":
            return False
        native_zones = self.profile.boolean_controls.intersection(NATIVE_ZONE_CONTROLS)
        expected = {name: value for name in native_zones if (value := getattr(state, name)) is not None}
        if self.profile.minimum_enabled_sources and (
            set(expected) != native_zones
            or not (
                self.profile.minimum_enabled_sources
                <= sum(expected.values())
                <= (self.profile.maximum_enabled_sources or len(native_zones))
            )
            or any(
                sum(expected.get(name, False) for name in group) > 1 for group in self.profile.exclusive_source_groups
            )
        ):
            return False
        native_writes = (
            prepared_colour.native_writes if prepared_colour is not None else self._prepare_native_sources(state)
        )
        if native_writes is None:
            return False
        source_values = () if prepared_colour is not None else tuple(self._native_recovery_values(state, native_writes))
        for write in native_writes:
            field = "ripple_speed" if write.attribute == "ripple_speed" else f"{write.source}_{write.attribute}"
            transition = self._mode_transition
            if (
                transition is not None
                and self._field_revisions.get(field, 0) > transition.field_baselines.get(field, 0)
                and self.source_field_fresh(field)
                and getattr(self, field) == write.value
            ):
                continue
            await self._as_coordinator.async_apply_source_value(
                write, write_guard=(lambda: prepared_colour.check(self)) if prepared_colour is not None else None
            )
        restored = await self._async_restore_effect_appearance(
            state,
            overwritten_diy_code=overwritten_diy_code,
            prepared_colour=prepared_colour,
            prepared_scene=prepared_scene,
        )
        if prepared_colour is not None:
            prepared_colour.check(self)
        transition = self._mode_transition
        if not restored or transition is not None and not transition.current():
            return False
        if not native_zones:
            return restored
        if not expected:
            return False
        async with self._lock:
            client = await self._ensure_connected()
            if self.profile.setting_grammar_has("paired_bar_settings"):
                from .generated_protocol_adapter import build_boolean_control_query

                if not await self._as_coordinator._async_read_bar_flags(
                    client,
                    build_boolean_control_query(next(iter(native_zones)), self.model, profile=self.profile),
                    deadline=time.monotonic() + 4.0,
                ):
                    return False
            elif self.profile.setting_grammar_has("separate_native_setting_read"):
                from .generated_protocol_adapter import build_boolean_control_query

                if not await self._as_coordinator._async_read_setting_fields(
                    client,
                    build_boolean_control_query(next(iter(native_zones)), self.model, profile=self.profile),
                    tuple(f"boolean_{name}" for name in sorted(native_zones)),
                    deadline=time.monotonic() + 4.0,
                ):
                    return False
            else:
                revisions = {
                    f"boolean_{name}": self._field_revisions.get(f"boolean_{name}", 0) for name in native_zones
                }
                if not await self._async_read_bulk_status(
                    client, deadline=time.monotonic() + 4.0, domains=("zone_enable",)
                ) or any(self._field_revisions.get(field, 0) <= revision for field, revision in revisions.items()):
                    return False
        if not await async_restore_source_flags(self._as_coordinator, expected):
            return False
        return (
            restored
            and set(expected) == native_zones
            and all(self.boolean_control_state.get(name) == value for name, value in expected.items())
            and all(getattr(self, field) == value for field, value in source_values)
        )

    async def _async_restore_effect_appearance(
        self,
        state: PriorControlState,
        *,
        overwritten_diy_code: int | None,
        prepared_colour: PreparedStaticRecovery | None = None,
        prepared_scene: _PreparedRetainedSceneRestore | None = None,
    ) -> bool:
        if not state.is_on:
            return await self._async_restore_effect_control_state(
                state,
                overwritten_diy_code=overwritten_diy_code,
                prepared_colour=prepared_colour,
                **({"prepared_scene": prepared_scene} if prepared_scene is not None else {}),
            )
        result = await self._async_restore_effect_control_state(
            state,
            overwritten_diy_code=overwritten_diy_code,
            prepared_colour=prepared_colour,
            **({"prepared_scene": prepared_scene} if prepared_scene is not None else {}),
        )
        if result and self._pre_mode_snapshot is state:
            self._pre_mode_profile = self.profile
        return result

    async def _async_restore_effect_control_state(
        self,
        state: PriorControlState,
        *,
        overwritten_diy_code: int | None,
        prepared_colour: PreparedStaticRecovery | None = None,
        prepared_scene: _PreparedRetainedSceneRestore | None = None,
    ) -> bool:
        if not state.is_on:
            return await self._restore_effect_while_off(
                state,
                overwritten_diy_code=overwritten_diy_code,
                prepared_colour=prepared_colour,
                prepared_scene=prepared_scene,
            )
        if state.mode == "video" and self.profile.supports_video_mode:
            # A legacy snapshot cannot reconstruct values overwritten since it was captured.
            from .generated_protocol_adapter import validate_video_parameters

            validate_video_parameters(self.profile.video_grammar, state.video_parameters or {})
        physical_ic_count = self.profile.physical_ic_count
        prepared = self._prepare_music_restore(state)
        if prepared is None:
            return False
        variant, music_writes = prepared
        permitted, complete = await self._restore_video_controls(state)
        if self._mode_transition is not None:
            # Intermediate controls can use a different mode from the final resident effect.
            self._mode_transition.verifying_resident_effect = state.mode != "colour"
        authorization = self._authorization_profile()
        strictly_authorized = get_profile(self.model).requires_pact_confirmation
        if state.mode == "custom":
            if strictly_authorized and not authorization.supports_custom_effects:
                return False
            return await self._restore_custom(state, overwritten_diy_code, complete)
        if (
            state.mode == "scene"
            and (not strictly_authorized or authorization.supports_scenes)
            and (state.effect is not None or state.scene_code is not None)
        ):
            return await self._restore_scene(state, overwritten_diy_code, complete, prepared_scene)
        if state.mode == "music" and (not strictly_authorized or state.music_mode in authorization.music_modes):
            return await self._restore_music(state, variant, music_writes, physical_ic_count, complete)
        if (
            state.mode == "video"
            and state.video_mode in {"movie", "game"}
            and (not strictly_authorized or authorization.supports_video_mode)
        ):
            return await self._restore_video_mode(state, permitted, complete)
        if state.mode != "colour":
            return False
        if self.profile.supports_segments:
            return await self._restore_segmented_colour(state, complete, prepared=prepared_colour)
        return await self._restore_static_colour(state, complete, prepared=prepared_colour)

    async def _restore_effect_while_off(
        self,
        state: PriorControlState,
        *,
        overwritten_diy_code: int | None,
        prepared_colour: PreparedStaticRecovery | None = None,
        prepared_scene: _PreparedRetainedSceneRestore | None = None,
    ) -> bool:
        attempts = self.control_write_attempts
        transition = self._mode_transition

        def powering_off() -> None:
            if transition is not None:
                transition.powering_off = True

        geometry_transaction = state.mode == "colour" and (
            prepared_colour is not None or self._static_recovery_geometry_matches(state)
        )
        try:
            with self._reserve_geometry_read() if geometry_transaction else nullcontext():
                async with self.async_mask_transaction() if geometry_transaction else nullcontext():
                    if geometry_transaction and (
                        prepared_colour is None
                        or prepared_colour.subscription is not self._notification_token
                        or prepared_colour.generation != self._profile_generation
                    ):
                        prepared_colour = self._prepare_static_colour(state)
                        if prepared_colour is None:
                            raise self._static_recovery_error()
                    appearance_restored = await self._async_restore_effect_appearance(
                        replace(state, is_on=True),
                        overwritten_diy_code=overwritten_diy_code,
                        prepared_colour=prepared_colour,
                        prepared_scene=prepared_scene,
                    )
        except BaseException:
            if self.is_on or self.control_write_attempts != attempts:
                try:
                    await self.send_command(
                        build_power(False, self.model), state_values={"is_on": False}, on_write=powering_off
                    )
                except Exception:
                    _LOGGER.debug("Power-off cleanup failed during effect recovery", exc_info=True)
            raise
        await self.send_command(build_power(False, self.model), state_values={"is_on": False}, on_write=powering_off)
        powered_off = (
            await self.refresh_state(RefreshRequest(on=False)) is True
            if self.profile.can_read(ReadDomain.POWER)
            else not self.is_on
        )
        return powered_off and appearance_restored

    def _prepare_music_restore(self, state: PriorControlState) -> tuple[Any, MusicWriteSequence] | None:
        """Return (variant, writes) for a music snapshot, or None when it cannot be recovered."""
        from .music_commands import prepare_music_body_writes

        variant = None
        music_writes = MusicWriteSequence()
        if state.mode == "music":
            if state.music_model is not None and state.music_model != self.model:
                raise ValueError("music recovery model does not match device")
            if state.music_mode not in self.profile.music_modes:
                return None
            variant = music_variant(
                self.profile,
                music_code_for(self.model, state.music_mode, profile=self.profile),
            )
            if variant and any(
                not spec.optional and spec.profile_key not in (state.music_parameters or {})
                for spec in variant.selector_parameters
            ):
                return None
            if (
                self.profile.music_grammar_has("music_selector_bar_parameters")
                and variant
                and variant.supports_fixed_colour
            ):
                parameters = state.music_parameters or {}
                if "fixed_colour" not in parameters or (
                    parameters["fixed_colour"] and not {"left_colour", "right_colour"} <= parameters.keys()
                ):
                    return None
            # Legacy snapshots retain style across modes even when the active selector
            # has no style byte semantics. Do not reinterpret that retained value.
            music_calm = state.music_calm if variant and variant.supports_style else False
            if variant and variant.layout in COMPANION_MUSIC_LAYOUTS:
                if state.music_body is None:
                    # The selector cannot recover resident companions; presets are not a backup.
                    return None
                music_writes = prepare_music_body_writes(
                    self.model, state.music_mode, state.music_sensitivity, state.music_body, profile=self.profile
                )
            else:
                music_writes = prepare_music_profile_writes(
                    self.model,
                    state.music_mode,
                    state.music_sensitivity,
                    state.music_color
                    if self.profile.supports_music_color and (variant is None or variant.supports_fixed_colour)
                    else None,
                    music_calm,
                    {
                        spec.profile_key: (state.music_parameters or {})[spec.profile_key]
                        for spec in (() if variant is None else variant.selector_parameters)
                        if spec.profile_key in (state.music_parameters or {})
                    },
                    profile=self.profile,
                    include_parameters=False,
                )
        return variant, music_writes

    async def _restore_video_controls(self, state: PriorControlState) -> tuple[set[str], bool]:
        """Re-apply captured video controls; return the permitted controls and whether recovery is complete."""
        restore_saturation = state.video_restore_controls is None or "saturation" in state.video_restore_controls
        saturation_route = video_saturation_route(self.profile, self)
        if restore_saturation and saturation_route is VideoSaturationRoute.UNKNOWN:
            try:
                await async_require_video_controls(self._as_coordinator, ("saturation",))
            except ValueError:
                pass
            saturation_route = video_saturation_route(self.profile, self)
        states = video_control_states(self.profile, self)
        restore_policy = (
            state.video_restore_controls is not None and "blank_screen_policy" in state.video_restore_controls
        )
        policy_revision = self._blank_screen_notification_revision

        def check_policy() -> None:
            if self._blank_screen_notification_revision != policy_revision:
                raise ValueError("Blank-screen policy changed before recovery write; refresh and retry")

        permitted = {
            control
            for control, status in states.items()
            if status is CapabilityState.SUPPORTED
            and (state.video_restore_controls is None or control in state.video_restore_controls)
        }
        saturation_proof_missing = (
            restore_saturation
            and saturation_route is VideoSaturationRoute.REGISTER
            and state.video_saturation_register is None
        )
        saturation_route_changed = (
            restore_saturation
            and state.video_saturation_register is not None
            and saturation_route is not VideoSaturationRoute.REGISTER
        )
        saturation_route_unknown = restore_saturation and saturation_route is VideoSaturationRoute.UNKNOWN
        if saturation_proof_missing or saturation_route_changed or saturation_route_unknown:
            permitted.discard("saturation")
        restore_red = state.video_restore_controls is None or "color_calibration_red" in state.video_restore_controls
        if restore_red and state.video_color_calibration is not None and len(state.video_color_calibration) != 4:
            restore_red = False
        calibration = (
            state.video_color_calibration
            if restore_red
            else state.video_color_calibration[:3]
            if state.video_color_calibration is not None
            else None
        )
        if (
            restore_red
            and state.video_color_calibration is not None
            and len(state.video_color_calibration) == 4
            and "color_calibration_red" not in permitted
        ):
            permitted.discard("color_calibration")
        needed = {
            control
            for control, fields in (
                (
                    "white_balance",
                    ("white_balance_scalar",)
                    if self.profile.video_white_balance_representation == "scalar"
                    else ("white_balance_flag", "white_balance_red", "white_balance_blue"),
                ),
                (
                    "relative_brightness",
                    tuple(f"relative_brightness_{zone}" for zone in self.profile.video_brightness_zones),
                ),
                ("inline_relative_brightness", ("video_parameters",)),
                (
                    "blank_screen",
                    ("blank_screen", *blank_screen_policy_fields(self.profile))
                    if restore_policy
                    else ("blank_screen",),
                ),
                ("black_border", ("black_border",)),
                ("hdr_contrast", ("hdr_enabled", "hdr_contrast")),
                ("whole_relative_brightness", ("whole_relative_brightness",)),
                ("video_sensitivity", ("video_sensitivity",)),
                ("hdmi_input", ("video_hdmi_input",)),
                (
                    "hdmi_box_light",
                    ("hdmi_box_light", "hdmi_box_brightness", "hdmi_box_automatic", "hdmi_box_effect"),
                ),
                ("color_calibration", ()),
                (
                    "color_calibration_red",
                    ("video_color_calibration",)
                    if state.video_color_calibration is not None and len(state.video_color_calibration) == 4
                    else (),
                ),
            )
            if (control != "inline_relative_brightness" or self.profile.video_embeds_relative_brightness)
            and fields
            and (state.video_restore_controls is None or control in state.video_restore_controls)
            and any(
                getattr(state, field) is not None and getattr(self, field) != getattr(state, field) for field in fields
            )
        }
        if (
            calibration is not None
            and (state.video_restore_controls is None or "color_calibration" in state.video_restore_controls)
            and (
                self.video_color_calibration is None or self.video_color_calibration[: len(calibration)] != calibration
            )
        ):
            needed.add("color_calibration")
        restore_register_saturation = saturation_route is VideoSaturationRoute.REGISTER and (
            state.video_restore_controls is None or "saturation" in state.video_restore_controls
        )
        if (
            restore_register_saturation
            and state.video_saturation_register is not None
            and (
                self.video_saturation != state.video_saturation_register
                or not self.source_field_fresh("video_saturation")
            )
        ):
            needed.add("saturation")
        if saturation_proof_missing or saturation_route_changed or saturation_route_unknown:
            needed.add("saturation")
        complete = not (needed - permitted)
        if self.profile.video_embeds_relative_brightness and (
            state.video_restore_controls is None or "inline_relative_brightness" in state.video_restore_controls
        ):
            if state.video_parameters is None:
                complete = False
            elif "inline_relative_brightness" in needed and state.mode != "video":
                if self.video_mode not in self.profile.video_modes:
                    complete = False
                else:
                    await apply_active_video_mode(
                        self._as_coordinator,
                        mode=self.video_mode,
                        requested_values={},
                        parameters=state.video_parameters,
                    )
        restore_white_balance = self.profile.supports_white_balance and (
            state.video_restore_controls is None or "white_balance" in state.video_restore_controls
        )
        if restore_white_balance and self.profile.video_white_balance_representation == "position":
            # A fresh read cannot recover a legacy snapshot's missing pre-write mode.
            if (
                state.white_balance_flag not in (0, 1)
                or state.white_balance_red is None
                or state.white_balance_blue is None
            ):
                if (
                    "white_balance" in needed
                    or state.video_restore_controls is not None
                    or any(
                        value is not None
                        for value in (state.white_balance_flag, state.white_balance_red, state.white_balance_blue)
                    )
                ):
                    complete = False
                permitted.discard("white_balance")
            else:
                # Even equal retained values are not fresh recovery proof.
                needed.add("white_balance")
                complete = complete and "white_balance" in permitted
        if (
            restore_policy
            and state.blank_screen is not None
            and (state.video_restore_controls is None or "blank_screen" in state.video_restore_controls)
            and blank_screen_policy_from_state(self.profile, state) is None
        ):
            complete = False
        if (
            "white_balance" in permitted & needed
            and state.white_balance_scalar is not None
            and self.profile.video_white_balance_representation == "scalar"
        ):
            await apply_white_balance(self._as_coordinator, (state.white_balance_scalar,))
        if (
            "white_balance" in permitted & needed
            and self.profile.video_white_balance_representation == "position"
            and state.white_balance_red is not None
            and state.white_balance_blue is not None
        ):
            assert state.white_balance_flag is not None
            await apply_white_balance(
                self._as_coordinator, (state.white_balance_red, state.white_balance_blue), flag=state.white_balance_flag
            )
            # Defaults are device-owned, not writable. Never install persisted defaults as observations.
            complete = complete and all(
                getattr(state, field) is None or getattr(self, field) == getattr(state, field)
                for field in ("white_balance_default_flag", "white_balance_default_red", "white_balance_default_blue")
            )
        if "relative_brightness" in permitted & needed:
            values = tuple(
                getattr(state, f"relative_brightness_{zone}") for zone in self.profile.video_brightness_zones
            )
            if any(value is None for value in values):
                complete = False
                permitted.discard("relative_brightness")
            else:
                await apply_relative_brightness(self._as_coordinator, values)
        if "whole_relative_brightness" in permitted & needed and state.whole_relative_brightness is not None:
            await apply_whole_relative_brightness(self._as_coordinator, state.whole_relative_brightness)
        if "video_sensitivity" in permitted & needed and state.video_sensitivity is not None:
            await apply_video_sensitivity(self._as_coordinator, state.video_sensitivity)
        if "hdmi_input" in permitted & needed and state.video_hdmi_input is not None:
            await apply_hdmi_input(self._as_coordinator, state.video_hdmi_input)
        if "hdmi_box_light" in permitted & needed:
            values = (
                state.hdmi_box_light,
                state.hdmi_box_brightness,
                state.hdmi_box_automatic,
                state.hdmi_box_effect,
            )
            if any(value is None for value in values):
                complete = False
                permitted.discard("hdmi_box_light")
            else:
                await apply_hdmi_box_light(self._as_coordinator, cast(tuple[bool, int, bool, int], values))
        if "color_calibration" in permitted & needed and calibration is not None:
            await apply_video_color_calibration(self._as_coordinator, calibration)
        if "saturation" in permitted & needed and state.video_saturation_register is not None:
            await apply_video_saturation(self._as_coordinator, state.video_saturation_register)
        if "blank_screen" in permitted & needed and state.blank_screen is not None:
            if not restore_policy:
                await apply_blank_screen(self._as_coordinator, state.blank_screen)
            elif (policy := blank_screen_policy_from_state(self.profile, state)) is None:
                complete = False
            else:
                await apply_blank_screen(
                    self._as_coordinator,
                    state.blank_screen,
                    policy=policy,
                    write_guard=check_policy,
                )
        if "black_border" in permitted & needed and state.black_border is not None:
            await apply_black_border(self._as_coordinator, state.black_border)
        if "hdr_contrast" in permitted & needed:
            if state.hdr_enabled is None or state.hdr_contrast is None:
                complete = False
            else:
                await apply_hdr_contrast(self._as_coordinator, state.hdr_enabled, state.hdr_contrast)
        return permitted, complete

    async def _restore_custom(self, state: PriorControlState, overwritten_diy_code: int | None, complete: bool) -> bool:
        if (
            state.diy_code is None
            or (overwritten_diy_code is not None and state.diy_code == overwritten_diy_code)
            or not self.profile.supports_custom_effects
        ):
            return False
        if self.profile.command_grammar_has("diy_companion_required") and state.diy_companion is None:
            return False
        activation = build_diy_activation(
            state.diy_code,
            self.model,
            profile=self.profile,
            companion=state.diy_companion if self.profile.command_grammar_has("diy_companion_required") else None,
        )
        await self.send_command(build_power(True, self.model))
        if self._recovery_brightness_known(state):
            await self.send_command(build_brightness(state.brightness_pct, self.model))
        expected: dict[str, Any] = {"is_on": True, "diy_code": state.diy_code}
        if self.profile.command_grammar_has("diy_companion_required"):
            expected["diy_companion"] = state.diy_companion
        await self.send_command(activation, state_values={"diy_code": state.diy_code})
        return (
            await self.async_observe_effect(expected) is True
            and await self.refresh_state(
                RefreshRequest(
                    on=True,
                    brightness=state.brightness_pct if self._recovery_brightness_known(state) else None,
                )
            )
            is True
            and complete
        )

    async def _restore_scene(
        self,
        state: PriorControlState,
        overwritten_diy_code: int | None,
        complete: bool,
        prepared_retained: _PreparedRetainedSceneRestore | None = None,
    ) -> bool:
        from .effect_catalogue import scene_activated_native_diy_selectors
        from .generated_protocol_adapter import build_scene_activation

        if prepared_retained is not None:
            retained = prepared_retained.body

            def retained_guard() -> None:
                if self._prepare_retained_scene_restore(state, retained) is None:
                    raise ValueError("Retained scene recovery authority changed; refresh and retry")

            cleared = False

            def retained_packet_guard(_index: int) -> None:
                nonlocal cleared
                if not cleared:
                    retained_guard()
                    self._clear_retained_scene_body()
                    cleared = True

            await self.send_command(build_power(True, self.model), write_guard=retained_guard)
            if self._recovery_brightness_known(state):
                await self.send_command(
                    build_brightness(state.brightness_pct, self.model),
                    write_guard=retained_guard,
                )
            require_ack = self.profile.requires_scene_upload_ack
            await self.async_write_effect_sequence(
                prepared_retained.packets,
                intent=ControlIntent.APPLY,
                write_guard=retained_guard,
                packet_write_guard=retained_packet_guard,
                require_upload_ack=require_ack,
                upload_ack_index=len(prepared_retained.packets) - 2 if require_ack else None,
            )
            restored = (
                await self.refresh_state(
                    RefreshRequest(
                        on=True,
                        brightness=state.brightness_pct if self._recovery_brightness_known(state) else None,
                        scene_code=retained.selector,
                    )
                )
                is True
                and self.is_on
                and self.color_mode is ParsedMode.SCENE
                and self._scene_code == retained.selector
                and complete
            )
            if restored and self._notification_token is retained.subscription:
                self._retained_scene_body = retained
            return restored

        native_selectors = set(scene_activated_native_diy_selectors(self.model, profile=self.profile))
        if self.profile.supports_advanced_effects and self.profile.advanced_diy_selector is not None:
            native_selectors.add(self.profile.advanced_diy_selector)
        if self.profile.authored_palette_scene_selector is not None and profile_supports_workflow(
            self.profile, CapabilityWorkflow.EDITED_PALETTE_SCENES
        ):
            native_selectors.add(self.profile.authored_palette_scene_selector)
        if state.scene_code is not None and state.scene_code in native_selectors:
            if state.scene_code == overwritten_diy_code:
                return False
            await self.send_command(build_power(True, self.model))
            if self._recovery_brightness_known(state):
                await self.send_command(build_brightness(state.brightness_pct, self.model))
            await self.send_command(build_scene_activation(self.model, state.scene_code, profile=self.profile))
            await self.refresh_state(
                RefreshRequest(
                    on=True,
                    brightness=state.brightness_pct if self._recovery_brightness_known(state) else None,
                    scene_code=state.scene_code,
                )
            )
            # Selection is restored, but no supported read proves resident body equality.
            return False
        resolved = (
            resolve_scene_code(
                self.model,
                state.scene_code,
                preferred_key=state.effect,
                profile=self.profile,
            )
            if state.scene_code is not None
            else None
        )
        if resolved is not None:
            scene_name, scene = resolved
        elif state.effect is not None:
            scene_name = canonical_scene_key(self.model, state.effect)
            candidate = MODEL_SCENES.get(self.model, {}).get(scene_name)
            if candidate is None:
                return False
            if not scene_supported(candidate, self.profile):
                return False
            scene = candidate
        else:
            return False
        try:
            requires_upload = self._scene_requires_upload(scene)
        except ValueError:
            return False
        selector = scene_selector_code(self.model, scene, profile=self.profile)
        await self.send_command(build_power(True, self.model))
        if self._recovery_brightness_known(state):
            await self.send_command(build_brightness(state.brightness_pct, self.model))
        # A catalogue body/default speed is not the original authored resident body.
        await self.send_command(build_scene_activation(self.model, selector, scene.music_code))
        return (
            await self.refresh_state(
                RefreshRequest(
                    on=True,
                    brightness=state.brightness_pct if self._recovery_brightness_known(state) else None,
                    scene_code=selector,
                )
            )
            is True
            and not requires_upload
            and complete
        )

    async def _restore_music(
        self,
        state: PriorControlState,
        variant: Any,
        music_writes: MusicWriteSequence,
        physical_ic_count: int | None,
        complete: bool,
    ) -> bool:
        observes_color = (variant is None or variant.layout is None) and not self.profile.music_grammar_has(
            "music_selector_bar_parameters"
        )
        observes_style = bool(variant and variant.supports_style) and (
            observes_color or self.profile.music_grammar_has("music_selector_bar_parameters")
        )
        selector_expectations = {
            spec.key: (state.music_parameters or {})[spec.profile_key]
            for spec in (() if variant is None else variant.selector_parameters)
            if self.profile.music_grammar_has("music_selector_bar_parameters")
            and spec.profile_key in (state.music_parameters or {})
        }
        selector_baselines = {field: self._field_revisions.get(field, 0) for field in selector_expectations}

        def guard_music_recovery() -> None:
            self._reconcile_authorization()
            profile = self._authorization_profile()
            if (
                state.music_mode not in profile.music_modes
                or music_variant(
                    profile,
                    music_code_for(self.model, state.music_mode, profile=profile),
                )
                != variant
            ):
                raise ValueError("Music variant changed before recovery; refresh and retry")

        if self._recovery_brightness_known(state):
            await self.send_command(
                build_brightness(state.brightness_pct, self.model), write_guard=guard_music_recovery
            )
        await self.async_write_music_sequence(
            music_writes,
            mode_code=music_code_for(self.model, state.music_mode, profile=self.profile),
            physical_ic_count=physical_ic_count,
            intent=ControlIntent.APPLY,
        )
        restored = (
            self.profile.state_readable
            and await self.refresh_state(
                RefreshRequest(
                    on=True,
                    brightness=state.brightness_pct if self._recovery_brightness_known(state) else None,
                    music_mode=state.music_mode,
                    music_sensitivity=state.music_sensitivity,
                    music_color=state.music_color if observes_color else None,
                    music_auto_color=observes_color and state.music_color is None,
                    music_calm=state.music_calm if observes_style else None,
                ),
            )
            is True
            and complete
            # Successful upload/ACK retains bytes; no supported query verifies the body.
            and state.music_body is None
        )
        return restored and all(
            getattr(self, field, None) == value and self._field_revisions.get(field, 0) > selector_baselines[field]
            for field, value in selector_expectations.items()
        )

    async def _restore_video_mode(self, state: PriorControlState, permitted: set[str], complete: bool) -> bool:
        restore_saturation = state.video_restore_controls is None or "saturation" in state.video_restore_controls
        saturation_route = video_saturation_route(self.profile, self)
        if restore_saturation and (
            saturation_route is VideoSaturationRoute.UNKNOWN
            or saturation_route is VideoSaturationRoute.REGISTER
            and state.video_saturation_register is None
            or saturation_route is VideoSaturationRoute.MODE
            and state.video_saturation_register is not None
        ):
            return False
        for _name, attr, control in _VIDEO_VALUE_FIELDS:
            if (
                (state.video_restore_controls is None or control in state.video_restore_controls)
                and (control != "saturation" or saturation_route is not VideoSaturationRoute.REGISTER)
            ) and control not in permitted:
                complete = complete and getattr(self, attr) == getattr(state, attr)
        restored = [
            (name, attr)
            for name, attr, control in _VIDEO_VALUE_FIELDS
            if control in permitted
            and (control != "saturation" or saturation_route is not VideoSaturationRoute.REGISTER)
        ]
        prepared_tuple = await async_prepare_video_mode(
            self._as_coordinator,
            mode=state.video_mode,
            requested_values={name: getattr(state, attr) for name, attr in restored},
            parameters=state.video_parameters,
            require_current_retained=True,
            inline_saturation_byte=state.video_mode_saturation_byte,
        )
        prepared = PreparedVideoModeState(*prepared_tuple)
        await self.send_command(build_power(True, self.model))
        if self._recovery_brightness_known(state):
            await self.send_command(build_brightness(state.brightness_pct, self.model))
        return (
            await apply_active_video_mode(
                self._as_coordinator,
                mode=state.video_mode,
                requested_values={name: getattr(state, attr) for name, attr in restored},
                parameters=state.video_parameters,
                prepared=prepared,
            )
            and await self.refresh_state(
                RefreshRequest(
                    on=True,
                    brightness=state.brightness_pct if self._recovery_brightness_known(state) else None,
                )
            )
            is True
            and complete
        )

    def _prepare_native_sources(self, state: PriorControlState) -> tuple[PreparedSourceValue, ...] | None:
        if any(getattr(state, field) is None for field in source_kelvin_hint_fields(self.profile)):
            return None
        writes = []
        for field, (source, attribute) in native_source_fields(self.profile).items():
            value = getattr(state, field)
            if value is None or attribute == "kelvin" and value <= 0:
                return None
            writes.append(
                PreparedSourceValue.prepare(
                    source,
                    attribute,
                    normalize_kelvin(value, self.profile) if attribute == "kelvin" else value,
                    self.profile,
                )
            )
        return tuple(writes)

    def _native_recovery_values(
        self, state: PriorControlState, writes: tuple[PreparedSourceValue, ...]
    ) -> Iterator[tuple[str, int]]:
        for write in writes:
            field = "ripple_speed" if write.attribute == "ripple_speed" else f"{write.source}_{write.attribute}"
            yield field, write.value
        for field in source_kelvin_hint_fields(self.profile):
            if (value := getattr(state, field)) is not None:
                yield field, normalize_kelvin(value, self.profile) if value else 0

    def _prepare_static_colour(self, state: PriorControlState) -> PreparedStaticRecovery | None:
        if state.mode != "colour":
            return None
        captured = state
        if (
            state is self._incomplete_static_exit
            and self._incomplete_static_recovery is not None
            and self._incomplete_static_recovery.state is state
        ):
            captured = replace(
                captured,
                left_bar_kelvin=self._incomplete_static_recovery.captured.left_bar_kelvin,
                right_bar_kelvin=self._incomplete_static_recovery.captured.right_bar_kelvin,
            )
        if self.profile.projector_grammar is not None:
            if state.projector_appearance is None:
                return None
            from .projector_protocol import build_appearance

            packets = (
                build_power(True, self.model),
                *(
                    (build_brightness(state.brightness_pct, self.model),)
                    if self._recovery_brightness_known(state)
                    else ()
                ),
                *build_appearance(state.projector_appearance, self.profile),
            )
            for packet in packets:
                require_profile_packet(packet, self.profile)
            return PreparedStaticRecovery(
                captured=captured,
                state=state,
                packets=packets,
                strategy=StaticRecoveryStrategy.PROJECTOR,
                verification=StaticRecoveryVerification(independently_observed=state.static_colour_observed),
                profile=self.profile,
                generation=self._profile_generation,
                subscription=self._notification_token,
            )
        zones = self.profile.boolean_controls.intersection(NATIVE_ZONE_CONTROLS)
        flags = {name: getattr(state, name) for name in zones}
        if any(value is None for value in flags.values()):
            return None
        if self.profile.minimum_enabled_sources and (
            not self.profile.minimum_enabled_sources
            <= sum(bool(value) for value in flags.values())
            <= (self.profile.maximum_enabled_sources or len(zones))
            or any(sum(bool(flags.get(name)) for name in group) > 1 for group in self.profile.exclusive_source_groups)
        ):
            return None
        native_writes = self._prepare_native_sources(state)
        if native_writes is None:
            return None
        native_values = dict(self._native_recovery_values(state, native_writes))
        if native_values:
            state = replace(
                state,
                top_kelvin=native_values.get("top_kelvin", state.top_kelvin),
                bottom_kelvin=native_values.get("bottom_kelvin", state.bottom_kelvin),
            )
        if self.profile.supports_segments:
            prepared = self._prepare_segmented_colour(state, captured=captured)
            return replace(prepared, native_writes=native_writes) if prepared is not None else None
        if not state.static_rgb_known and state.color_temp_kelvin is None:
            return None
        if state.color_temp_kelvin is not None:
            state = replace(state, color_temp_kelvin=normalize_kelvin(state.color_temp_kelvin, self.profile))
        packet = (
            build_color_temp(state.color_temp_kelvin, self.model, profile=self.profile)
            if state.color_temp_kelvin is not None
            else build_color_rgb(*state.rgb_color, self.model, profile=self.profile)
        )
        packets = (
            build_power(True, self.model),
            *((build_brightness(state.brightness_pct, self.model),) if self._recovery_brightness_known(state) else ()),
            packet,
        )
        for packet in packets:
            require_profile_packet(packet, self.profile)
        return PreparedStaticRecovery(
            captured=captured,
            state=state,
            packets=packets,
            strategy=(
                StaticRecoveryStrategy.SCALAR_KELVIN
                if state.color_temp_kelvin is not None
                else StaticRecoveryStrategy.SCALAR_RGB
            ),
            verification=StaticRecoveryVerification(
                rgb_color=None if state.color_temp_kelvin is not None else state.rgb_color,
                color_temp_kelvin=state.color_temp_kelvin,
                independently_observed=state.static_colour_observed,
            ),
            profile=self.profile,
            generation=self._profile_generation,
            subscription=self._notification_token,
            native_writes=native_writes,
        )

    def _static_recovery_geometry_matches(self, state: PriorControlState) -> bool:
        if (
            not self.profile.supports_segments
            or not self.profile.configured_string_counts
            or state.segment_colors is None
            or state.segment_brightness is None
            and self.profile.supports_segment_brightness
        ):
            return False
        segment_count = len(state.segment_colors)
        valid_counts = {count * self.profile.bulbs_per_string for count in self.profile.configured_string_counts}
        if segment_count not in valid_counts:
            return False
        profile = replace(
            self.profile,
            segment_count=segment_count,
            physical_ic_count=segment_count,
        )
        return static_segment_kelvin(state, profile) is not None

    def _prepare_segmented_colour(
        self,
        state: PriorControlState,
        *,
        captured: PriorControlState | None = None,
    ) -> PreparedStaticRecovery | None:
        captured = captured or state
        if (
            state.segment_colors is None
            or len(state.segment_colors) != self.profile.segment_count
            or (
                state.segment_brightness is None
                and self.profile.supports_segment_brightness
                and not self.profile.static_recovery_preserves_segment_brightness
            )
        ):
            return None
        source_restore = has_segmented_sources(self.profile)
        target_intents = static_segment_kelvin(state, self.profile)
        if target_intents is None:
            return None
        complete_segment_intent = (
            state.segment_kelvin is not None
            and len(state.segment_kelvin) == self.profile.segment_count
            and all(intent is not None for intent in state.segment_kelvin)
        )
        bar_restore = restorable_bar_white(state, self.profile)
        positive = {intent for intent in target_intents if intent}
        if source_restore:
            strategy = StaticRecoveryStrategy.NATIVE_SOURCE
        elif bar_restore:
            strategy = StaticRecoveryStrategy.BAR_WHITE
        elif self.profile.static_palette_recovery:
            if (
                positive
                and not self.profile.supports_segment_color_temperature
                and (
                    len(positive) != 1
                    or len(set(target_intents)) != 1
                    or len(set(state.segment_colors)) != 1
                    or not self.profile.supports_color_temperature
                )
            ):
                return None
            strategy = StaticRecoveryStrategy.PALETTE
        elif not positive:
            strategy = StaticRecoveryStrategy.PURE_RGB
        elif len(positive) == 1:
            if len(set(target_intents)) == 1 and self.profile.supports_color_temperature:
                strategy = StaticRecoveryStrategy.WHOLE_KELVIN
            elif (
                compound_static_recovery_authorized(self, self.profile)
                and complete_segment_intent
                and state.static_colour_observed
                and state.segment_brightness_observed
                and self.profile.can_read(ReadDomain.SEGMENTS)
            ):
                strategy = StaticRecoveryStrategy.COMPOUND_KELVIN_RGB
            elif self.profile.supports_segment_color_temperature:
                strategy = StaticRecoveryStrategy.SEGMENT_KELVIN
            else:
                return None
        elif self.profile.supports_segment_color_temperature:
            strategy = StaticRecoveryStrategy.SEGMENT_KELVIN
        else:
            return None
        target_colours = list(state.segment_colors)
        if not (
            self.profile.kelvin_renders_device_white
            or self.profile.kelvin_readback_ignores_segment_rgb
            or self.profile.static_palette_recovery
        ):
            for index, kelvin in enumerate(target_intents):
                if kelvin:
                    target_colours[index] = table_kelvin_rgb(kelvin)
        left, right = state.left_bar_kelvin, state.right_bar_kelvin
        if source_restore or bar_restore:
            if self.profile.setting_grammar_has("paired_bar_settings"):
                half = self.profile.segment_count // 2
                if left is None and half:
                    left_intents = set(target_intents[:half])
                    if len(left_intents) == 1:
                        left = next(iter(left_intents))
                if right is None and half:
                    right_intents = set(target_intents[half:])
                    if len(right_intents) == 1:
                        right = next(iter(right_intents))
                if left is None or right is None:
                    return None
            left = normalize_kelvin(left, self.profile) if left else left
            right = normalize_kelvin(right, self.profile) if right else right
        if bar_restore:
            assert left is not None and right is not None
            half = self.profile.segment_count // 2
            target_colours = [table_kelvin_rgb(left)] * half + [table_kelvin_rgb(right)] * half
        native_whole_kelvin = (
            strategy is StaticRecoveryStrategy.NATIVE_SOURCE
            and not self.profile.supports_segment_color_temperature
            and self.profile.supports_color_temperature
            and len(positive) == 1
            and len(set(target_intents)) == 1
        )
        whole = (
            next(iter(positive))
            if strategy in {StaticRecoveryStrategy.WHOLE_KELVIN, StaticRecoveryStrategy.COMPOUND_KELVIN_RGB}
            or native_whole_kelvin
            or (
                strategy is StaticRecoveryStrategy.PALETTE
                and not self.profile.supports_segment_color_temperature
                and positive
            )
            else None
            if strategy in {StaticRecoveryStrategy.PALETTE, StaticRecoveryStrategy.NATIVE_SOURCE}
            and not self.profile.supports_segment_color_temperature
            else state.color_temp_kelvin
        )
        if whole is not None and (
            strategy in {StaticRecoveryStrategy.WHOLE_KELVIN, StaticRecoveryStrategy.COMPOUND_KELVIN_RGB}
            or native_whole_kelvin
            or (strategy is StaticRecoveryStrategy.PALETTE and not self.profile.supports_segment_color_temperature)
        ):
            whole = normalize_kelvin(whole, self.profile)
        state = replace(
            state,
            color_temp_kelvin=whole,
            left_bar_kelvin=left,
            right_bar_kelvin=right,
            top_kelvin=normalize_kelvin(state.top_kelvin, self.profile)
            if source_restore and state.top_kelvin
            else state.top_kelvin,
            source_static_intents=None,
            segment_kelvin=target_intents,
            segment_colors=tuple(target_colours),
        )
        assert state.segment_colors is not None
        brightness_groups: dict[int, list[int]] = {}
        if state.segment_brightness is not None and self.profile.supports_segment_brightness:
            for index, brightness in enumerate(state.segment_brightness, 1):
                brightness_groups.setdefault(brightness, []).append(index)
        if bar_restore:
            half = self.profile.segment_count // 2
            packets = [
                build_segment_color_temp(range(start + 1, start + half + 1), kelvin, self.model, profile=self.profile)
                for start, kelvin in ((0, state.left_bar_kelvin), (half, state.right_bar_kelvin))
                if kelvin is not None
            ]
        elif strategy is StaticRecoveryStrategy.WHOLE_KELVIN and state.color_temp_kelvin is not None:
            packets = [build_color_temp(state.color_temp_kelvin, self.model, profile=self.profile)]
        elif strategy is StaticRecoveryStrategy.COMPOUND_KELVIN_RGB:
            assert state.color_temp_kelvin is not None
            packets = [build_color_temp(state.color_temp_kelvin, self.model, profile=self.profile)]
            exceptions: dict[tuple[int, int, int], list[int]] = {}
            for index, (intent, rgb) in enumerate(zip(target_intents, state.segment_colors, strict=True), 1):
                if not intent:
                    exceptions.setdefault(rgb, []).append(index)
            for rgb, segments in exceptions.items():
                packets.extend(build_segment_paint([(segments, rgb)], self.model, profile=self.profile))
        elif (
            strategy is StaticRecoveryStrategy.NATIVE_SOURCE
            and not self.profile.supports_segment_color_temperature
            and self.profile.supports_color_temperature
            and len(positive) == 1
            and len(set(target_intents)) == 1
        ):
            packets = [build_color_temp(next(iter(positive)), self.model, profile=self.profile)]
        elif (
            strategy is StaticRecoveryStrategy.PALETTE
            and not self.profile.supports_segment_color_temperature
            and positive
        ):
            packets = [
                build_color_temp(
                    next(iter(positive)),
                    self.model,
                    profile=self.profile,
                    companion_rgb=state.segment_colors[0],
                )
            ]
        else:
            packets = []
            semantic_groups: dict[tuple[int, tuple[int, int, int]], list[int]] = {}
            for index, (intent, rgb) in enumerate(zip(target_intents, state.segment_colors, strict=True), 1):
                semantic_groups.setdefault((intent, rgb), []).append(index)
            for (intent, rgb), segments in semantic_groups.items():
                if intent:
                    packets.extend(
                        build_segment_kelvin_packets(
                            segments,
                            intent,
                            self.model,
                            profile=self.profile,
                            companion_rgb=(
                                rgb
                                if self.profile.static_palette_recovery and table_rgb_kelvin(rgb) == intent
                                else None
                            ),
                        )
                    )
                else:
                    packets.extend(build_segment_paint([(segments, rgb)], self.model, profile=self.profile))
        packets.extend(
            packet
            for brightness, segments in brightness_groups.items()
            for packet in build_segment_brightness_packets(segments, brightness, self.model, profile=self.profile)
        )
        prepared_packets = (
            build_power(True, self.model),
            *((build_brightness(state.brightness_pct, self.model),) if self._recovery_brightness_known(state) else ()),
            *packets,
        )
        for packet in prepared_packets:
            require_profile_packet(packet, self.profile)
        return PreparedStaticRecovery(
            captured=captured,
            state=state,
            packets=prepared_packets,
            strategy=strategy,
            verification=StaticRecoveryVerification(
                segment_colors=state.segment_colors,
                segment_brightness=state.segment_brightness,
                segment_kelvin=target_intents,
                left_bar_kelvin=captured.left_bar_kelvin,
                right_bar_kelvin=captured.right_bar_kelvin,
                independently_observed=state.static_colour_observed
                and (
                    not self.profile.supports_segment_brightness
                    or self.profile.static_recovery_preserves_segment_brightness
                    or state.segment_brightness_observed
                ),
            ),
            profile=self.profile,
            generation=self._profile_generation,
            subscription=self._notification_token,
        )

    async def _restore_segmented_colour(
        self, state: PriorControlState, complete: bool, *, prepared: PreparedStaticRecovery | None = None
    ) -> bool:
        prepared = prepared or self._prepare_segmented_colour(state)
        if prepared is None:
            return False
        state = prepared.state
        verification = prepared.verification
        expected_colours = verification.segment_colors
        expected_brightness = verification.segment_brightness
        target_intents = verification.segment_kelvin
        if expected_colours is None or target_intents is None:
            return False
        source_restore = prepared.strategy is StaticRecoveryStrategy.NATIVE_SOURCE
        kelvin_restore = prepared.whole_kelvin
        bar_restore = prepared.strategy is StaticRecoveryStrategy.BAR_WHITE
        prepared.check(self)
        subscription = await self._write_static_restore(prepared)
        mode_revision = self._field_revisions.get("color_mode", 0)
        request = RefreshRequest(
            on=True,
            brightness=state.brightness_pct
            if self.profile.can_read(ReadDomain.BRIGHTNESS) and self._recovery_brightness_known(state)
            else None,
            required_domains=self.profile.read_domains
            & {ReadDomain.POWER, ReadDomain.BRIGHTNESS, ReadDomain.COLOUR_MODE, ReadDomain.MODE},
            query_native_settings=False,
            query_segments=False,
            color_temp_kelvin=(
                normalize_kelvin(state.color_temp_kelvin, self.profile)
                if kelvin_restore and state.color_temp_kelvin is not None and self.profile.static_readback_kelvin
                else None
            ),
            zero_kelvin=(
                self.profile.static_readback_zero_kelvin_is_rgb
                and not kelvin_restore
                and not bar_restore
                and (not source_restore or self.profile.kelvin_readback_ignores_segment_rgb)
            ),
        )
        basic_matches = await self.refresh_state(request)
        segments_match = await self.async_refresh_segments() if self.profile.can_read(ReadDomain.SEGMENTS) else True

        verify_gradual = False
        ignores_kelvin_rgb = kelvin_restore and self.profile.kelvin_readback_ignores_segment_rgb

        def matches_layout() -> bool:
            return (
                (not self.profile.can_read(ReadDomain.SEGMENTS) or self.segment_state_source == "observed")
                and (
                    prepared.strategy is not StaticRecoveryStrategy.COMPOUND_KELVIN_RGB
                    or self.segment_brightness_readable
                )
                and (not self._recovery_brightness_known(state) or self.brightness_pct == state.brightness_pct)
                and len(self.segment_colors) == len(expected_colours)
                and (
                    ignores_kelvin_rgb
                    or prepared.strategy is not StaticRecoveryStrategy.WHOLE_KELVIN
                    or len(set(self.segment_colors)) == 1
                )
                and (
                    ignores_kelvin_rgb
                    and self.color_temp_kelvin_source == "observed"
                    and self.color_temp_kelvin == state.color_temp_kelvin
                    or not ignores_kelvin_rgb
                    and all(
                        segment_colour_matches(
                            self._as_coordinator,
                            index,
                            actual,
                            intent
                            if (
                                verification.left_bar_kelvin
                                if index < self.profile.segment_count // 2
                                else verification.right_bar_kelvin
                            )
                            else expected
                            if self.profile.static_palette_recovery and table_rgb_kelvin(expected) == intent
                            else intent or expected,
                        )
                        for index, (actual, expected, intent) in enumerate(
                            zip(self.segment_colors, expected_colours, target_intents, strict=True)
                        )
                    )
                )
                and (expected_brightness is None or tuple(self.segment_brightness) == expected_brightness)
                and (not verify_gradual or self.static_gradual == state.static_gradual)
                and (
                    not self.profile.setting_grammar_has("paired_bar_settings")
                    or (self.left_bar_kelvin, self.right_bar_kelvin) == (state.left_bar_kelvin, state.right_bar_kelvin)
                )
                and (
                    (not source_restore or state.top_kelvin is None or self.top_kelvin == state.top_kelvin)
                    and (
                        bar_restore
                        or source_restore
                        and not self.profile.kelvin_readback_ignores_segment_rgb
                        and all(
                            getattr(self, f"{source.key}_kelvin", None) in (None, intent)
                            for source in self.profile.light_sources
                            for intent in {target_intents[position - 1] for position in source.segments}
                        )
                        or (
                            len(self.segment_kelvin) == len(target_intents)
                            and all(
                                actual is not None and actual == expected
                                for actual, expected in zip(self.segment_kelvin, target_intents, strict=True)
                            )
                        )
                    )
                )
            )

        restored = (
            complete
            and basic_matches is True
            and segments_match is True
            and (
                not self.profile.supports_color_mode_readback
                or self._field_revisions.get("color_mode", 0) > mode_revision
            )
            and self._confirm_static_appearance(prepared, subscription, request, matches_layout)
        )
        if not restored:
            return False
        if state.static_gradual is not None:
            if "gradual" not in self.profile.boolean_controls:
                return False
            await self.async_set_boolean_control("gradual", state.static_gradual)
            if self.profile.static_readback_gradual:
                # The register reply does not establish the static mode's Gradual flag.
                gradual_revision = self._field_revisions.get("static_gradual", 0)
                if (
                    await self.refresh_state(
                        RefreshRequest(
                            query_native_settings=False,
                            query_segments=False,
                            required_domains=self.profile.read_domains & {ReadDomain.COLOUR_MODE, ReadDomain.MODE},
                        )
                    )
                    is not True
                    or self._field_revisions.get("static_gradual", 0) <= gradual_revision
                ):
                    return False
            verify_gradual = True
            if not self._confirm_static_appearance(prepared, subscription, request, matches_layout):
                return False
        self._static_rgb_known = state.static_rgb_known
        return True

    async def _write_static_restore(self, prepared: PreparedStaticRecovery) -> object | None:
        generation = self._profile_generation
        foreground = self._control_arbiter.foreground_generation
        selector_revision = self._selector_revision
        segment_revision = self._field_revisions.get("segment_colors", 0)
        attempts = self.control_write_attempts
        static_attempts = self._static_write_attempts
        expected_segments = (tuple(self.segment_colors), tuple(self.segment_brightness))
        request = self._as_coordinator.control_write_request()
        transition = self._mode_transition
        token = self._notification_token
        bound = token is not None

        def guard() -> None:
            nonlocal token, bound
            prepared.check(self)
            if (
                generation != self._profile_generation
                or foreground != self._control_arbiter.foreground_generation
                or self._selector_revision != selector_revision
                and (self._static_write_attempts == static_attempts or self.color_mode is not ParsedMode.COLOUR)
                or self._field_revisions.get("segment_colors", 0) != segment_revision
                and (tuple(self.segment_colors), tuple(self.segment_brightness)) != expected_segments
            ):
                raise ValueError("Static restoration context changed; refresh and retry")
            if not bound:
                token, bound = self._notification_token, True
            elif token is not self._notification_token:
                raise ValueError("Static restoration subscription changed; refresh and retry")

        def attempted(index: int) -> None:
            nonlocal expected_segments
            brightness_written = self._recovery_brightness_known(prepared.state)
            field = "is_on" if index == 0 else "brightness_pct" if index == 1 and brightness_written else "rgb_color"
            with request.track(field):
                request.on_write()
            if transition is not None and self._static_write_attempts != static_attempts:
                transition.static_restore_started = True
            expected_segments = (tuple(self.segment_colors), tuple(self.segment_brightness))

        try:
            await self.async_write_effect_sequence(
                prepared.packets,
                intent=self._control_arbiter.current_task_intent or ControlIntent.USER,
                write_guard=guard,
                retry_allowed=lambda: self.control_write_attempts == attempts,
                packet_on_write=attempted,
                require_upload_ack=prepared.state.projector_appearance is not None,
                upload_ack_index=len(prepared.packets) - 2 if prepared.state.projector_appearance is not None else None,
            )
        except asyncio.CancelledError:
            request.mark_interrupted()
            self.async_set_updated_data(self.data or {})
            raise
        except Exception:
            request.mark_interrupted()
            self.async_set_updated_data(self.data or {})
            try:
                await request.reconcile()
            except Exception:
                _LOGGER.debug("Static restoration reconciliation failed", exc_info=True)
            raise
        request.complete(colour_requested=True)
        if prepared.state.projector_appearance is not None:
            from .projector_runtime import install_appearance

            install_appearance(self._as_coordinator, prepared.state.projector_appearance, observed=False)
        return token

    async def _restore_static_colour(
        self, state: PriorControlState, complete: bool, *, prepared: PreparedStaticRecovery | None = None
    ) -> bool:
        prepared = prepared or self._prepare_static_colour(state)
        if prepared is None:
            return False
        subscription = await self._write_static_restore(prepared)
        if state.projector_appearance is not None:
            from .projector_runtime import current_appearance, prepare_baseline

            await prepare_baseline(self._as_coordinator)
            return complete and self._retain_recovery_appearance(
                {
                    "is_on": True,
                    "color_mode": ParsedMode.COLOUR,
                    "projector_appearance": state.projector_appearance,
                    **({"brightness_pct": state.brightness_pct} if self._recovery_brightness_known(state) else {}),
                },
                prepared.generation,
                subscription,
                lambda: current_appearance(self._as_coordinator) == state.projector_appearance,
            )
        request = RefreshRequest(
            on=True if self.profile.can_read(ReadDomain.POWER) else None,
            brightness=state.brightness_pct
            if self.profile.can_read(ReadDomain.BRIGHTNESS) and self._recovery_brightness_known(state)
            else None,
            color_temp_kelvin=normalize_kelvin(state.color_temp_kelvin, self.profile)
            if state.color_temp_kelvin is not None and self.profile.static_readback_kelvin
            else None,
            rgb_color=state.rgb_color
            if state.color_temp_kelvin is None and self.profile.static_readback_echoes_color
            else None,
            zero_kelvin=state.color_temp_kelvin is None and self.profile.static_readback_zero_kelvin_is_rgb,
        )
        verified = not self.profile.state_readable or await self.refresh_state(request) is True
        return complete and verified and self._confirm_static_appearance(prepared, subscription, request)

    def _confirm_static_appearance(
        self,
        prepared: PreparedStaticRecovery,
        subscription: object | None,
        request: RefreshRequest,
        matches_layout: Callable[[], bool] | None = None,
    ) -> bool:
        expected = request.field_expectations(self.profile)
        expected.update(is_on=True, color_mode=ParsedMode.COLOUR)
        expected.update(self._native_recovery_values(prepared.state, prepared.native_writes))
        return self._retain_recovery_appearance(expected, prepared.generation, subscription, matches_layout)

    def _retain_recovery_appearance(
        self,
        expected: Mapping[str, Any],
        generation: int,
        subscription: object | None,
        matches_layout: Callable[[], bool] | None = None,
    ) -> bool:
        transition = self._mode_transition
        selector_revision = self._selector_revision

        def matches() -> bool:
            powering_off = transition is not None and transition.powering_off
            return (
                generation == self._profile_generation
                and subscription is self._notification_token
                and (expected.get("color_mode") is ParsedMode.COLOUR or selector_revision == self._selector_revision)
                and all(
                    getattr(self, field) == (False if field == "is_on" and powering_off else value)
                    for field, value in expected.items()
                )
                and (
                    expected.get("color_mode") is not ParsedMode.COLOUR
                    or self.active_mode == ("off" if powering_off else "colour")
                )
                and (matches_layout is None or matches_layout())
            )

        if not matches() or transition is not None and transition.superseded:
            return False
        if transition is not None:
            transition.observations_match = matches
        return True

    def _retain_verified_selector(
        self, expectations: Mapping[str, Any], generation: int, subscription: object | None
    ) -> bool:
        transition = self._mode_transition
        if (
            transition is None
            or transition.owner is not asyncio.current_task()
            or not (
                transition.verifying_resident_effect
                or transition.purpose in (ModeTransitionPurpose.SELECTION, ModeTransitionPurpose.PREVIEW)
            )
            or not expectations.keys() & {"scene_code", "diy_code", "music_mode", "video_mode"}
        ):
            return True
        return self._retain_recovery_appearance(expectations, generation, subscription)
