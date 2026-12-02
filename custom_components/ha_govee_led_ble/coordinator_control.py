"""Revision-aware rollback of optimistic coordinator control state."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Generator, Mapping
from contextlib import contextmanager
from copy import copy
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from bleak.exc import BleakError

from .const import BrightnessEvidence, ModelProfile, ReadDomain, same_control_profile
from .control_arbiter import ControlIntent, async_control_intent
from .generated_protocol_adapter import build_brightness_query, build_power_query

if TYPE_CHECKING:
    from .coordinator_base import _CoordinatorBase
    from .native_profile_controls import ProfileWriter

_LOGGER = logging.getLogger(__name__)

_CONTROL_STATE_FIELDS = (
    "is_on",
    "brightness_pct",
    "rgb_color",
    "color_temp_kelvin",
    "effect",
    "video_saturation",
    "video_mode_saturation_byte",
    "rgb_color_source",
    "color_temp_kelvin_source",
    "color_temp_unknown",
    "segment_colors",
    "video_full_screen",
    "video_sound_effects",
    "video_sound_effects_softness",
    "video_sensitivity",
    "video_hdmi_input",
    "hdmi_box_light",
    "hdmi_box_brightness",
    "hdmi_box_automatic",
    "hdmi_box_effect",
    "video_color_calibration",
    "white_brightness",
    "music_sensitivity",
    "_music_calm",
    "music_color",
    "diy_code",
    "music_mode",
    "video_mode",
    "color_mode",
    "_scene_code",
    "segment_brightness",
    "segment_state_source",
    "segment_state_observed_at",
    "_segment_groups_observed",
    "_segment_query_colors",
    "_segment_query_brightness",
)


@dataclass(frozen=True, slots=True)
class ControlStateSnapshot:
    values: dict[str, Any]
    profile_generation: int
    revisions: dict[str, int]
    segment_revision: int
    static_attempts: int


class ControlStateCheckpoint:
    def __init__(self, coordinator: _CoordinatorBase) -> None:
        self._coordinator = coordinator
        self._snapshots: list[ControlStateSnapshot] = []
        self.checkpoint()

    @property
    def current(self) -> ControlStateSnapshot:
        return self._snapshots[-1]

    def checkpoint(self) -> ControlStateSnapshot:
        coordinator = self._coordinator
        snapshot = ControlStateSnapshot(
            {field: copy(getattr(coordinator, field)) for field in _CONTROL_STATE_FIELDS},
            coordinator._profile_generation,
            dict(coordinator._field_revisions),
            coordinator._domain_revisions.get(ReadDomain.SEGMENTS, 0),
            coordinator._static_write_attempts,
        )
        self._snapshots.append(snapshot)
        return snapshot

    def mode_observed(self, snapshot: ControlStateSnapshot) -> bool:
        return self._coordinator._field_revisions.get("color_mode", 0) != snapshot.revisions.get("color_mode", 0)

    def _restorable_values(self, snapshot: ControlStateSnapshot) -> dict[str, Any]:
        coordinator = self._coordinator
        if coordinator._profile_generation != snapshot.profile_generation:
            return {}
        mode_updated = self.mode_observed(snapshot)
        colour_updated = any(
            coordinator._field_revisions.get(field, 0) != snapshot.revisions.get(field, 0)
            for field in ("rgb_color", "color_temp_kelvin")
        )
        segments_updated = coordinator._field_revisions.get("segment_colors", 0) != snapshot.revisions.get(
            "segment_colors", 0
        )
        segment_page_received = coordinator._domain_revisions.get(ReadDomain.SEGMENTS, 0) != snapshot.segment_revision
        values: dict[str, Any] = {}
        for field, value in snapshot.values.items():
            if coordinator._static_write_attempts != snapshot.static_attempts and (
                field.startswith(("segment_", "_segment_")) or field in {"rgb_color_source", "color_temp_kelvin_source"}
            ):
                continue
            if field.startswith("_segment_"):
                if segment_page_received:
                    continue
            elif field.startswith("segment_"):
                if segments_updated:
                    continue
            elif field not in {"is_on", "brightness_pct"} and mode_updated:
                continue
            if (colour_updated or segments_updated) and field in {
                "rgb_color",
                "color_temp_kelvin",
                "rgb_color_source",
                "color_temp_kelvin_source",
                "color_temp_unknown",
            }:
                continue
            revision_field = "music_calm" if field == "_music_calm" else field
            if revision_field in {"is_on", "brightness_pct", "music_calm"} and coordinator._field_revisions.get(
                revision_field, 0
            ) != snapshot.revisions.get(revision_field, 0):
                continue
            values[field] = value
        return values

    def restore(self) -> None:
        values: dict[str, Any] = {}
        for snapshot in reversed(self._snapshots):
            values.update(self._restorable_values(snapshot))
        for field, value in values.items():
            if value != getattr(self._coordinator, field):
                if field in {"is_on", "brightness_pct"}:
                    known = "_power_known" if field == "is_on" else "_brightness_pct_known"
                    setattr(self._coordinator, known, False)
                    if field == "brightness_pct":
                        self._coordinator._brightness_pct_evidence = BrightnessEvidence.UNKNOWN
                elif field in {"rgb_color", "color_temp_kelvin"}:
                    self._coordinator._static_colour_known = False
                    self._coordinator._static_rgb_known = False
            setattr(self._coordinator, field, value)


class ControlWriteRequest:
    def __init__(
        self,
        coordinator: _CoordinatorBase,
        *,
        identity_guard: Callable[[], None] | None = None,
        effect_guard: Callable[[], None] | None = None,
    ) -> None:
        self._coordinator = coordinator
        self._identity_guard = identity_guard
        self._effect_guard = effect_guard
        self._client, self._token = coordinator._client, coordinator._notification_token
        self._generation = coordinator._profile_generation
        self._attempted_fields: dict[str, dict[str, int]] = {}
        self._tracked_field: str | None = None
        self.phase = "power"

    @property
    def has_attempted_writes(self) -> bool:
        return bool(self._attempted_fields)

    @property
    def needs_power_on(self) -> bool:
        coordinator = self._coordinator
        return (
            not coordinator.is_on
            or "is_on" in coordinator._unconfirmed_state_fields
            or not coordinator.profile.can_read(ReadDomain.POWER)
            and not coordinator._power_known
        )

    def before_write(self) -> None:
        if self._identity_guard is not None:
            self._identity_guard()
        if self._effect_guard is not None:
            self._effect_guard()

    def on_write(self) -> None:
        if self._tracked_field is not None:
            self._client, self._token = self._coordinator._client, self._coordinator._notification_token
            self._generation = self._coordinator._profile_generation
            self._attempted_fields[self._tracked_field] = dict(self._coordinator._field_revisions)

    @contextmanager
    def track(self, field: str) -> Generator[None]:
        self._tracked_field = field
        try:
            yield
        finally:
            self._tracked_field = None

    async def send(self, packet: bytes) -> None:
        if self._effect_guard is not None:
            await async_send_guarded_command(
                self._coordinator, packet, write_guard=self.before_write, on_write=self.on_write
            )
        else:
            await self._coordinator.send_command(packet, write_guard=self.before_write, on_write=self.on_write)

    def mark_interrupted(self) -> None:
        coordinator = self._coordinator
        for field, revisions in self._attempted_fields.items():
            uncertain = "color" if field in {"rgb_color", "color_temp_kelvin"} else field
            observed = (
                ("rgb_color", "color_temp_kelvin", "color_mode", "segment_colors") if uncertain == "color" else (field,)
            )
            if all(coordinator._field_revisions.get(key, 0) <= revisions.get(key, 0) for key in observed):
                coordinator._unconfirmed_state_fields.add(uncertain)
                if uncertain == "color":
                    coordinator._failed_static_color_write = True
                for expected in ("color_mode", "rgb_color", "color_temp_kelvin") if uncertain == "color" else (field,):
                    coordinator._expected_state.pop(expected, None)

    async def reconcile(self) -> None:
        coordinator, client = self._coordinator, self._client
        queries = [
            (field, query)
            for field, domain, query in (
                ("is_on", ReadDomain.POWER, build_power_query),
                ("brightness_pct", ReadDomain.BRIGHTNESS, build_brightness_query),
            )
            if field in self._attempted_fields
            and field in coordinator._unconfirmed_state_fields
            and coordinator.profile.can_read(domain)
        ]
        if not queries or client is None:
            return

        def guard() -> None:
            if (
                coordinator._client is not client
                or not client.is_connected
                or coordinator._notification_token is not self._token
                or coordinator._profile_generation != self._generation
                or (coordinator._encryption is not None and not coordinator._encryption.ready)
            ):
                raise ValueError("Interrupted control context changed")

        try:
            async with coordinator._lock:
                for field, query in queries:
                    guard()
                    if not await coordinator._async_read_setting_fields(
                        client,
                        query(coordinator.model, profile=coordinator.profile),
                        (field,),
                        deadline=time.monotonic() + 2.0,
                        write_guard=guard,
                    ):
                        break
        except BleakError, ValueError, TimeoutError:
            _LOGGER.debug("Could not reconcile interrupted Govee %s request", coordinator.model, exc_info=True)
        coordinator.async_set_updated_data(coordinator.data or {})

    def complete(self, *, colour_requested: bool) -> None:
        if colour_requested:
            self._coordinator._failed_static_color_write = False


async def async_send_guarded_command(
    coordinator: _CoordinatorBase,
    packet: bytes,
    *,
    write_guard: Callable[[], None] | None = None,
    prepared_profile: ModelProfile | None = None,
    writer: ProfileWriter | None = None,
    state_values: Mapping[str, Any] | None = None,
    expected_values: Mapping[str, Any] | None = None,
    on_write: Callable[[], None] | None = None,
    arm_packet_expectations: bool = True,
) -> None:
    profile = coordinator.profile if prepared_profile is None else prepared_profile
    if coordinator._client is None or not coordinator._client.is_connected:
        current_intent = coordinator._control_arbiter.current_task_intent
        async with async_control_intent(coordinator, current_intent or ControlIntent.USER):
            async with coordinator._lock:
                await coordinator._ensure_connected()
    client, token = coordinator._client, coordinator._notification_token
    generation = coordinator._authorization_generation

    def check() -> None:
        if (
            not same_control_profile(coordinator.profile, profile)
            or coordinator._client is not client
            or coordinator._notification_token is not token
            or coordinator._authorization_generation != generation
        ):
            raise ValueError("Control profile, identity or subscription changed before write; refresh and retry")
        if write_guard is not None:
            write_guard()

    check()
    if writer is None:

        def commit(_index: int) -> None:
            if on_write is not None:
                on_write()

        sequence_expectation_options: dict[str, Any] = (
            {} if arm_packet_expectations else {"arm_packet_expectations": False}
        )
        await coordinator.async_write_effect_sequence(
            (packet,),
            intent=coordinator._control_arbiter.current_task_intent or ControlIntent.USER,
            write_guard=check,
            state_values=state_values,
            expected_values=expected_values,
            packet_on_write=commit if on_write is not None else None,
            **sequence_expectation_options,
        )
    else:
        writer_options: dict[str, Any] = {"on_write": on_write} if on_write is not None else {}
        if arm_packet_expectations:
            await writer(
                packet,
                write_guard=check,
                state_values=state_values,
                expected_values=expected_values,
                **writer_options,
            )
        else:
            await writer(
                packet,
                write_guard=check,
                state_values=state_values,
                expected_values=expected_values,
                arm_packet_expectations=False,
                **writer_options,
            )
