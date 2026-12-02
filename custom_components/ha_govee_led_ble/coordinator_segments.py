"""Segment observations, refresh, painting and brightness for the Govee BLE coordinator."""

import asyncio
import logging
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from .const import ModelProfile, ReadDomain, get_profile, same_control_profile
from .control_arbiter import ControlIntent, async_control_intent
from .coordinator_base import _CoordinatorBase
from .coordinator_refresh import RefreshRequest
from .coordinator_sources import async_restore_source_flags, segment_colour_matches
from .coordinator_status import ParsedMode
from .generated_protocol_adapter import build_power
from .light_commands import (
    SegmentColorGroup,
    build_segment_brightness_packets,
    build_segment_paint,
    kelvin_rendering_matches,
    parse_static_write,
)
from .native_profile_controls import ProfileWriter

_LOGGER = logging.getLogger(__name__)

_SEGMENT_READ_TIMEOUT = 2.0


@dataclass(frozen=True, slots=True)
class SegmentPaintRequest:
    groups: Iterable[SegmentColorGroup]
    preserve_power: bool = False
    write_guard: Callable[[], None] | None = None
    writer: ProfileWriter | None = None
    intent: ControlIntent = ControlIntent.USER
    on_write: Callable[[], None] | None = None

    def validate(self, profile: ModelProfile) -> None:
        if self.preserve_power and not profile.can_read(ReadDomain.POWER):
            raise RuntimeError("Power-preserving painting requires readable power")


class _SegmentMixin(_CoordinatorBase):
    def _init_segment_state(self) -> None:
        self.configured_strings: int | None = None
        self._configured_strings_confirmed = False
        self._mask_transaction: tuple[asyncio.Task[Any] | None, object | None, int] | None = None
        self._segment_query_generation: int | None = None
        self._segment_query_deadline: float | None = None
        self.segment_colors: list[tuple[int, int, int]] = [self.rgb_color] * self.profile.segment_count
        self.segment_brightness: list[int] = [100] * self.profile.segment_count
        self.segment_brightness_known = [False] * self.profile.segment_count
        self.segment_brightness_readable = False
        self.segment_state_source = "initial"
        self.segment_state_observed_at: str | None = None
        self._segment_groups_observed: set[int] = set()
        self._segment_query_colors: list[tuple[int, int, int]] | None = None
        self._segment_query_brightness: list[int] | None = None
        self._segment_query_incomplete = False

    def _discard_unconfirmed_source_colours(self, packets: list[bytes]) -> bool:
        mask = 0
        for packet in packets:
            static = parse_static_write(packet, self.model, profile=self.profile)
            if static is not None and (static.rgb is not None or static.kelvin is not None):
                selected = static.segment_mask if static.segment_mask is not None else self.profile.whole_device_mask
                mask |= selected
                for index in range(min(len(self.segment_kelvin), len(self.segment_colors))):
                    if not selected & (1 << index):
                        continue
                    confirmed = self.segment_state_source == "observed" and (
                        kelvin_rendering_matches(self.segment_colors[index], static.kelvin, self.profile)
                        if static.kelvin is not None
                        else self.segment_colors[index] == static.rgb
                    )
                    intent = self.segment_kelvin[index]
                    confirmed |= (
                        self.segment_state_source == "observed"
                        and intent is not None
                        and (not intent or kelvin_rendering_matches(self.segment_colors[index], intent, self.profile))
                        and any(
                            index + 1 in source.segments
                            and getattr(self, f"{source.key}_kelvin", None) == intent
                            and self.source_field_fresh(f"{source.key}_kelvin")
                            for source in self.profile.light_sources
                        )
                    )
                    if not confirmed:
                        self.segment_kelvin[index] = None
                        self._static_rgb_known = False
                    self._expected_state.pop(f"segment_colour_{index}", None)
        affected = False
        for source in self.profile.light_sources:
            if not any(mask & (1 << (index - 1)) for index in source.segments):
                continue
            affected = True
            self._expected_state.pop(f"source_kelvin_{source.key}", None)
            if self.segment_state_source != "observed" and not self._unconfirmed_state_fields.intersection(
                {"color", "color_mode"}
            ):
                self._unconfirmed_state_fields.add(f"source_colour_{source.key}")
        return affected

    @property
    def _segment_group_count(self) -> int:
        return self.profile.segment_group_count

    def mark_segment_state_optimistic(
        self,
        *,
        colours: list[tuple[int, int, int]] | None = None,
        brightness: list[int] | None = None,
    ) -> None:
        if colours is not None:
            self.segment_colors = colours
            if self.rgb_color_source == "observed":
                self.rgb_color_source = "retained"
            if self.color_temp_kelvin_source == "observed":
                self.color_temp_kelvin_source = "retained"
        if brightness is not None:
            self.segment_brightness = brightness
        self.segment_state_source = "optimistic"
        self.segment_state_observed_at = None
        self._segment_groups_observed.clear()
        self._segment_query_colors = None
        self._segment_query_brightness = None

    def mark_segment_state_restored(
        self,
        colours: list[tuple[int, int, int]],
        brightness: list[int],
    ) -> None:
        self._static_rgb_known = False
        self.segment_colors = colours
        self.segment_brightness = brightness
        self.segment_state_source = "restored"
        self.segment_state_observed_at = None
        self._segment_groups_observed.clear()
        self._segment_query_colors = None
        self._segment_query_brightness = None

    def _segment_collection_expired(self) -> bool:
        return self._segment_query_incomplete and (
            self._segment_query_deadline is None or time.monotonic() >= self._segment_query_deadline
        )

    def _apply_segment_group(self, generated: Any) -> tuple[str, ...]:
        if self._bulk_mode_unqualified:
            return ()
        if self._segment_query_incomplete and self._segment_query_generation != self._profile_generation:
            raise ValueError("Segment collection belongs to an invalidated profile")
        if self._segment_collection_expired():
            raise ValueError("Segment collection is no longer current")
        if (
            self.profile.configured_string_counts
            and (not self._configured_strings_confirmed or self._segment_query_generation != self._profile_generation)
        ) or (
            self.profile.segment_count_ic_divisor is not None
            and self._segment_query_generation not in (None, self._profile_generation)
        ):
            raise ValueError("segment page has no current configured layout")
        group = getattr(generated.body, "group", None)
        records = getattr(generated.body, "segments", None)
        count = getattr(generated.body, "num_segments", None)
        group_size = self.profile.segment_group_size
        if type(group) is not int or not 1 <= group <= self._segment_group_count:
            raise ValueError("invalid segment group for model")
        offset = (group - 1) * group_size
        expected_count = min(group_size, self.profile.segment_count - offset)
        if (
            type(count) is int
            and isinstance(records, list)
            and len(records) == count
            and expected_count < count <= group_size
            and self.profile.segment_count
            < (get_profile(self.model).segment_count_capacity or get_profile(self.model).segment_count)
        ):
            records = records[:expected_count]
            count = expected_count
        if type(count) is not int or count != expected_count or not isinstance(records, list) or len(records) != count:
            raise ValueError("segment record count does not match model page")
        # Convert the entire page before touching an in-progress observation.
        try:
            page_colours = [(int(r.colour.red), int(r.colour.green), int(r.colour.blue)) for r in records]
            brightness_fields = [hasattr(record, "brightness") for record in records]
            if any(brightness_fields) and not all(brightness_fields):
                raise ValueError("inconsistent segment brightness fields")
            page_brightness = [int(r.brightness) for r in records] if all(brightness_fields) else None
        except (AttributeError, TypeError, ValueError) as err:
            raise ValueError("malformed segment record") from err
        colours = self._segment_query_colors
        brightness = self._segment_query_brightness
        if colours is None or brightness is None:
            colours = list(self.segment_colors)
            brightness = list(self.segment_brightness)
            self._segment_query_colors = colours
            self._segment_query_brightness = brightness
        colours[offset : offset + count] = page_colours
        if page_brightness is not None:
            brightness[offset : offset + count] = page_brightness
        self._segment_groups_observed.add(group)
        if len(self._segment_groups_observed) != self._segment_group_count:
            return ()
        return self._apply_segment_palette(colours, brightness if page_brightness is not None else None)

    def _apply_segment_palette(
        self, colours: list[tuple[int, int, int]], brightness: list[int] | None = None
    ) -> tuple[str, ...]:
        if len(colours) != self.profile.segment_count or (
            brightness is not None and len(brightness) != self.profile.segment_count
        ):
            raise ValueError("Observed segment palette does not match the profile")
        self._segment_query_colors = None
        self._segment_query_brightness = None
        self._segment_groups_observed.clear()
        if len(self.segment_kelvin) != self.profile.segment_count:
            self.segment_kelvin = [None] * self.profile.segment_count
        authoritative_kelvin = (
            self.profile.kelvin_readback_ignores_segment_rgb
            and self.profile.static_readback_kelvin
            and not self.profile.supports_segment_color_temperature
            and self.color_mode is ParsedMode.COLOUR
            and self.color_temp_kelvin_source == "observed"
            and self.source_field_fresh("color_mode")
            and self.source_field_fresh("color_temp_kelvin")
        )
        if authoritative_kelvin:
            if self.color_temp_kelvin is not None:
                self.segment_kelvin = [self.color_temp_kelvin] * self.profile.segment_count
            elif self.profile.static_readback_zero_kelvin_is_rgb:
                self.segment_kelvin = [0] * self.profile.segment_count
        elif self.color_mode is ParsedMode.COLOUR:
            for index, (previous, rendered) in enumerate(zip(self.segment_colors, colours, strict=True)):
                intent = self.segment_kelvin[index]
                expectation = self._expected_state.get(f"segment_colour_{index}")
                if expectation is not None:
                    expected, deadline = expectation
                    if (
                        segment_colour_matches(self._as_coordinator, index, rendered, expected)
                        or time.monotonic() < deadline
                    ):
                        continue
                    self._expected_state.pop(f"segment_colour_{index}", None)
                if (
                    intent == 0
                    and (previous != rendered or expectation is not None)
                    or intent is not None
                    and intent > 0
                    and not segment_colour_matches(self._as_coordinator, index, rendered, intent)
                ):
                    self.segment_kelvin[index] = None
            if (
                not self.profile.supports_segment_color_temperature
                and not any(source.segments for source in self.profile.light_sources)
                and any(intent is not None and intent > 0 for intent in self.segment_kelvin)
                and len(set(self.segment_kelvin)) != 1
            ):
                self.segment_kelvin = [
                    None if intent is not None and intent > 0 else intent for intent in self.segment_kelvin
                ]
        matched_colours = self.segment_colors == colours
        pending_mismatch = any(
            not segment_colour_matches(self._as_coordinator, index, colours[index], expected[0])
            for index in range(len(colours))
            if (expected := self._expected_state.get(f"segment_colour_{index}")) is not None
        )
        if self._static_rgb_known and not matched_colours:
            self._static_rgb_known = False
        elif (
            self.color_mode is ParsedMode.COLOUR
            and matched_colours
            and not pending_mismatch
            and self.profile.supports_segments
            and len(self.segment_kelvin) == self.profile.segment_count
            and all(intent == 0 for intent in self.segment_kelvin)
        ):
            self._static_rgb_known = True
        self.segment_colors = colours
        if brightness is not None:
            self.segment_brightness = brightness
            self.segment_brightness_known = [True] * self.profile.segment_count
        self.segment_brightness_readable = brightness is not None
        self.segment_state_source = "observed"
        for source in self.profile.light_sources:
            self._unconfirmed_state_fields.discard(f"source_colour_{source.key}")
        self.segment_state_observed_at = datetime.now().astimezone().isoformat()
        observed = ["segment_colors"]
        if brightness is not None:
            observed.append("segment_brightness")
        return (*observed, *self._project_segment_palette())

    def _project_segment_palette(self) -> tuple[str, ...]:
        if self.color_mode is not ParsedMode.COLOUR:
            return ()
        uniform = len(set(self.segment_colors)) == 1
        if not uniform and self.color_temp_kelvin_source != "observed":
            self.color_temp_kelvin = None
            self.color_temp_kelvin_source = "initial"
        # Direct static readback outranks rendered segments; a matching white point
        # can retain last-known Kelvin but never proves a fresh Kelvin measurement.
        if (
            uniform
            and self.rgb_color_source != "observed"
            and (self.color_temp_kelvin is None or self.color_temp_kelvin_source != "observed")
        ):
            rendered = self.segment_colors[0]
            kelvin = self.color_temp_kelvin
            if (
                kelvin is not None
                and self._pending_kelvin != kelvin
                and not kelvin_rendering_matches(rendered, kelvin, self.profile)
            ):
                kelvin = None
            if self._accept_expected_values({"rgb_color": rendered, "color_temp_kelvin": kelvin}):
                self.rgb_color = rendered
                self.rgb_color_source = "segment"
                if kelvin is None and self.color_temp_kelvin_source != "observed":
                    self.color_temp_kelvin = None
                    self.color_temp_kelvin_source = "initial"
                return ("rgb_color",)
        return ()

    async def async_refresh_segments(self, *, timeout: float = _SEGMENT_READ_TIMEOUT) -> bool:
        if (
            not self.profile.state_readable
            or not self.profile.supports_segments
            or not self.profile.can_read(ReadDomain.SEGMENTS)
        ):
            return False
        async with async_control_intent(self, ControlIntent.USER):
            async with self._lock:
                with self._reserve_geometry_read():
                    token = self._notification_token
                    if (
                        token is not None
                        and self._configured_strings_ambiguous_token is token
                        and not self._has_mask_transaction()
                    ):
                        await self._disconnect_locked(planned_release=True)
                    client = await self._ensure_connected()
                    baseline = self._field_revisions.get("segment_colors", 0)
                    ok = await self._send_state_queries(
                        query_power=True,
                        query_brightness=False,
                        query_color_mode=False,
                        query_segments=True,
                        required_domains=frozenset({ReadDomain.SEGMENTS}),
                        deadline=time.monotonic() + timeout,
                    )
            return (
                ok
                and self._client is client
                and client.is_connected
                and not self._segment_query_incomplete
                and self._field_revisions.get("segment_colors", 0) > baseline
            )

    async def async_set_segment_kelvin(
        self,
        packet: bytes,
        *,
        requested_kelvin: int,
        write_guard: Callable[[], None] | None = None,
        on_write: Callable[[], None] | None = None,
    ) -> None:
        """Confirm settled rendering on the original subscription, without replaying the write."""
        profile = self.profile
        static = parse_static_write(packet, self.model, profile=profile)
        if static is None or static.kelvin is None or static.segment_mask is None:
            raise ValueError("Expected a masked Kelvin command")
        selected = {index for index in range(profile.segment_count) if static.segment_mask & (1 << index)}
        if not selected or static.segment_mask & ~profile.whole_device_mask:
            raise ValueError("Kelvin mask is outside the current geometry")
        if not profile.can_read(ReadDomain.SEGMENTS):
            await self.send_command(packet, write_guard=write_guard, on_write=on_write)
            return

        sent_kelvin = static.kelvin

        def rendering_matches(colors: set[tuple[int, int, int]]) -> bool:
            return len(colors) == 1 and kelvin_rendering_matches(next(iter(colors)), sent_kelvin, profile)

        started = time.monotonic()
        rounds = 0
        outcome = "failed"
        attempts = self._static_write_attempts
        write_generation = self._mode_write_generation + 1
        async with async_control_intent(self, ControlIntent.USER):
            if not await self.async_refresh_segments():
                raise RuntimeError("Failed to read segments before colour temperature write")
            client = self._client
            if client is None:
                raise RuntimeError("Kelvin transaction lost its connection")
            token = self._notification_token
            generation = self._profile_generation
            authorization = self._authorization_generation
            async with self._lock:

                def guard() -> None:
                    nonlocal outcome
                    if write_guard is not None:
                        write_guard()
                    if (
                        self._client is not client
                        or not client.is_connected
                        or self._notification_token is not token
                        or not same_control_profile(self.profile, profile)
                        or self._profile_generation != generation
                        or self._authorization_generation != authorization
                    ):
                        outcome = "context_changed"
                        raise RuntimeError("Kelvin transaction connection or geometry changed")

                async def read_pages(deadline: float, *, mode: bool = False) -> None:
                    nonlocal outcome
                    guard()
                    baseline = {"color_mode": self._field_revisions.get("color_mode", 0)} if mode else {}
                    if not await self._send_state_queries(
                        query_power=False,
                        query_brightness=False,
                        query_color_mode=mode,
                        query_segments=True,
                        required_domains=frozenset({ReadDomain.SEGMENTS}),
                        deadline=deadline,
                    ) or (baseline and not await self._wait_for_revisions(baseline, {}, deadline)):
                        outcome = "incomplete_read"
                        raise RuntimeError("Failed to read complete Kelvin confirmation")
                    guard()

                try:
                    ignores_segment_rgb = (
                        profile.kelvin_readback_ignores_segment_rgb
                        and static.whole_strip
                        and profile.static_readback_kelvin
                    )
                    if (
                        ignores_segment_rgb
                        and profile.supports_segment_brightness
                        and not self.segment_brightness_readable
                    ):
                        outcome = "incomplete_read"
                        raise RuntimeError("Failed to read segment brightness before colour temperature write")
                    before_colors = list(self.segment_colors)
                    before_brightness = list(self.segment_brightness)
                    self._pending_kelvin = static.kelvin if static.whole_strip else None
                    guard()
                    attempts = self._static_write_attempts
                    deadline = time.monotonic() + 5.0
                    async with asyncio.timeout_at(deadline):
                        try:
                            await self._async_write_packet(
                                client,
                                packet,
                                arm_expected=True,
                                before_write=guard,
                                cleanup_deadline=deadline,
                                on_write=on_write,
                            )
                        except Exception:
                            outcome = "write_failed"
                            if self._static_write_attempts != attempts:
                                try:
                                    async with asyncio.timeout(_SEGMENT_READ_TIMEOUT):
                                        await read_pages(min(deadline, time.monotonic() + _SEGMENT_READ_TIMEOUT))
                                except Exception:
                                    _LOGGER.debug("Failed Kelvin write reconciliation did not complete", exc_info=True)
                            raise
                        self._renew_foreground_lease()
                        while True:
                            kelvin_revision = self._field_revisions.get("color_temp_kelvin", 0)
                            brightness_revision = self._field_revisions.get("segment_brightness", 0)
                            checks_mode = profile.kelvin_verification_reads_colour_mode or ignores_segment_rgb
                            await read_pages(deadline, mode=checks_mode)
                            rounds += 1
                            selected_colors = {self.segment_colors[index] for index in selected}
                            preserved = (
                                self.segment_brightness == before_brightness
                                and (
                                    not ignores_segment_rgb
                                    or not profile.supports_segment_brightness
                                    or (
                                        self.segment_brightness_readable
                                        and self._field_revisions.get("segment_brightness", 0) > brightness_revision
                                    )
                                )
                                and all(
                                    color == before_colors[index]
                                    for index, color in enumerate(self.segment_colors)
                                    if index not in selected
                                )
                            )
                            if ignores_segment_rgb:
                                matches = (
                                    self.color_temp_kelvin_source == "observed"
                                    and self._field_revisions.get("color_temp_kelvin", 0) > kelvin_revision
                                    and self.color_temp_kelvin == static.kelvin
                                )
                            else:
                                matches = rendering_matches(selected_colors)
                                if (
                                    profile.kelvin_renders_device_white
                                    and static.whole_strip
                                    and profile.static_readback_kelvin
                                ):
                                    matches = matches and (
                                        self.color_temp_kelvin_source == "observed"
                                        and self._field_revisions.get("color_temp_kelvin", 0) > kelvin_revision
                                        and self.color_temp_kelvin == static.kelvin
                                    )
                            mode_matches = not checks_mode or self.color_mode is ParsedMode.COLOUR
                            if preserved and matches and mode_matches:
                                if static.whole_strip and not profile.static_readback_kelvin:
                                    self.color_temp_kelvin = static.kelvin
                                    self.color_temp_kelvin_source = "retained"
                                outcome = (
                                    "confirmed_rendering"
                                    if not profile.static_readback_kelvin or not static.whole_strip
                                    else "confirmed"
                                )
                                return
                            outcome = "preservation_mismatch" if not preserved else "render_or_mode_mismatch"
                            await asyncio.sleep(0.25)
                except asyncio.CancelledError:
                    outcome = "cancelled"
                    raise
                finally:
                    self._pending_kelvin = None
                    if (
                        outcome not in {"confirmed", "confirmed_rendering"}
                        and self._static_write_attempts != attempts
                        and same_control_profile(self.profile, profile)
                        and self._profile_generation == generation
                        and self._mode_write_generation == write_generation
                    ):
                        if ignores_segment_rgb:
                            self._expected_state.pop("color_temp_kelvin", None)
                        affected_sources = self._discard_unconfirmed_source_colours([packet])
                        task = asyncio.current_task()
                        if outcome != "cancelled" and affected_sources and task is not None and not task.cancelling():
                            try:
                                async with asyncio.timeout(_SEGMENT_READ_TIMEOUT):
                                    await read_pages(time.monotonic() + _SEGMENT_READ_TIMEOUT, mode=True)
                            except Exception:
                                _LOGGER.debug("Unconfirmed Kelvin reconciliation did not complete", exc_info=True)
                    if (
                        outcome not in {"confirmed", "confirmed_rendering"}
                        and static.whole_strip
                        and (
                            not (profile.kelvin_renders_device_white or profile.kelvin_readback_ignores_segment_rgb)
                            or not profile.static_readback_kelvin
                        )
                        and same_control_profile(self.profile, profile)
                        and self.segment_state_source == "observed"
                        and self.color_temp_kelvin_source != "observed"
                        and not rendering_matches(set(self.segment_colors))
                    ):
                        self._expected_state.pop("color_temp_kelvin", None)
                        self.color_temp_kelvin = None
                        self.color_temp_kelvin_source = "initial"
                        self.async_set_updated_data(self.data or {})
                    _LOGGER.debug(
                        "Kelvin verification model=%s requested=%s sent=%s mask=%x segments=%s checks_mode=%s "
                        "rounds=%s elapsed=%.3f outcome=%s",
                        self.model,
                        requested_kelvin,
                        static.kelvin,
                        static.segment_mask,
                        profile.segment_count,
                        profile.kelvin_verification_reads_colour_mode,
                        rounds,
                        time.monotonic() - started,
                        outcome,
                    )

    async def async_paint_segments(self, request: SegmentPaintRequest) -> None:
        request.validate(self.profile)
        async with self.async_mask_transaction():
            resolved: list[SegmentColorGroup] = [(list(segments), rgb) for segments, rgb in request.groups]
            await self._async_write_segment_batch(
                build_segment_paint(resolved, self.model, profile=self.profile),
                {segment - 1: rgb for segments, rgb in resolved for segment in segments},
                {},
                "paint",
                write_guard=request.write_guard,
                writer=request.writer,
                intent=request.intent,
                on_write=request.on_write,
                preserve_power=request.preserve_power,
            )

    async def async_set_segment_brightness(
        self, segments: list[int], brightness: int, *, write_guard: Callable[[], None] | None = None
    ) -> None:
        async with self.async_mask_transaction():
            segments = list(segments)
            value = max(0, min(100, brightness))
            await self._async_write_segment_batch(
                build_segment_brightness_packets(segments, value, self.model, profile=self.profile),
                {},
                {segment - 1: value for segment in segments},
                "brightness",
                write_guard=write_guard,
            )

    async def _async_write_segment_batch(
        self,
        packets: list[bytes],
        expected_colors: dict[int, tuple[int, int, int]],
        expected_brightness: dict[int, int],
        operation: str,
        *,
        write_guard: Callable[[], None] | None,
        writer: ProfileWriter | None = None,
        intent: ControlIntent = ControlIntent.USER,
        on_write: Callable[[], None] | None = None,
        preserve_power: bool = False,
    ) -> None:
        expected_sizes: tuple[int, int] | None = None
        attempted = False
        attempted_packets: list[bytes] = []
        profile = self.profile
        generation = self._profile_generation
        write_generation = self._mode_write_generation
        power: bool | None = None
        source_power: dict[str, bool] = {}
        power_request: RefreshRequest | None = None
        power_client = None
        power_token = None
        failed = False
        colour_batch = bool(expected_colors)

        def power_owned(*, allow_retired: bool = False) -> bool:
            return (
                same_control_profile(self.profile, profile)
                and self._profile_generation == generation
                and self._control_arbiter.foreground_generation == foreground_generation
                and (
                    self._client is power_client
                    and self._notification_token is power_token
                    or allow_retired
                    and self._client is None
                    and self._notification_token is None
                )
            )

        def power_guard() -> None:
            if write_guard is not None:
                write_guard()
            if power is not None and not power_owned():
                raise RuntimeError("Power preservation ownership changed")

        def uncertain_power() -> None:
            if power_owned(allow_retired=True):
                self._unconfirmed_state_fields.add("is_on")
                self._power_known = False

        def on_batch_write() -> None:
            if on_write is not None:
                on_write()
            if colour_batch and self.profile.can_read(ReadDomain.POWER) and power_owned():
                # Native painting can change power without an explicit power command.
                self._expected_state.pop("is_on", None)
                uncertain_power()

        def before_write() -> None:
            nonlocal attempted, expected_colors, expected_brightness, expected_sizes, power_client, power_token
            power_guard()
            if power is None:
                power_client = self._client
                power_token = self._notification_token
            if power is not None and not attempted:
                if self.is_on is not power or source_power and self._fresh_source_power() != source_power:
                    raise RuntimeError("Power changed before segment painting")
            # Only a new complete observation can establish preserved values.
            if (
                not attempted
                and self.segment_state_source == "observed"
                and self._field_revisions.get("segment_colors", 0) > segment_revision
            ):
                expected_colors = dict(enumerate(self.segment_colors)) | expected_colors
                expected_brightness = dict(enumerate(self.segment_brightness)) | expected_brightness
                expected_sizes = (len(self.segment_colors), len(self.segment_brightness))
            attempted = True

        async with async_control_intent(self, intent):
            foreground_generation = self._control_arbiter.foreground_generation
            if preserve_power:
                controls = frozenset(
                    source.control
                    for source in self.profile.light_sources
                    if source.control in self.profile.boolean_controls
                )
                power_request = RefreshRequest(
                    required_domains=frozenset({ReadDomain.POWER}),
                    query_native_settings=controls,
                    query_segments=False,
                )
                if not await self.refresh_state(power_request):
                    raise RuntimeError("Cannot observe power before segment painting")
                if type(self.is_on) is not bool:
                    raise RuntimeError("Cannot preserve unknown power during segment painting")
                power = self.is_on
                if controls:
                    flags = self._fresh_source_power()
                    if flags is None:
                        raise RuntimeError("Cannot preserve unknown source power during segment painting")
                    source_power = flags
                profile = self.profile
                generation = self._profile_generation
                power_client = self._client
                power_token = self._notification_token
            segment_revision = self._field_revisions.get("segment_colors", 0)
            batch_start = self._static_write_attempts
            try:
                for packet in packets:
                    packet_start = self._static_write_attempts
                    try:
                        callback = on_batch_write if colour_batch else on_write
                        options: dict[str, Any] = {"on_write": callback} if callback is not None else {}
                        if writer is None:
                            await self.send_command(packet, write_guard=before_write, **options)
                        else:
                            await writer(packet, write_guard=before_write, **options)
                    except Exception:
                        # Control ownership excludes other static writers; send_command
                        # reconciles its own attempted packet, but not earlier chunks.
                        if self._static_write_attempts > batch_start and self._static_write_attempts == packet_start:
                            try:
                                async with asyncio.timeout(_SEGMENT_READ_TIMEOUT):
                                    await self.async_refresh_segments()
                            except Exception:
                                _LOGGER.debug("Partial segment %s reconciliation failed", operation, exc_info=True)
                        raise
                    finally:
                        if self._static_write_attempts != packet_start:
                            attempted_packets.append(packet)
                            write_generation = self._mode_write_generation
                if self.profile.can_read(ReadDomain.SEGMENTS):
                    power_revision = self._field_revisions.get("is_on", 0)
                    mode_confirmed = True
                    if (
                        colour_batch
                        and self.profile.kelvin_readback_ignores_segment_rgb
                        and self.profile.static_readback_kelvin
                        and self.profile.static_readback_zero_kelvin_is_rgb
                        and bool(self.profile.read_domains & {ReadDomain.COLOUR_MODE, ReadDomain.MODE})
                    ):
                        mode_confirmed = (
                            await self.refresh_state(
                                RefreshRequest(
                                    zero_kelvin=True,
                                    query_native_settings=False,
                                    query_segments=False,
                                    required_domains=self.profile.read_domains
                                    & {ReadDomain.COLOUR_MODE, ReadDomain.MODE},
                                )
                            )
                            is True
                        )
                    confirmed = await self.async_refresh_segments()
                    if (
                        not preserve_power
                        and attempted
                        and self.profile.can_read(ReadDomain.POWER)
                        and self._field_revisions.get("is_on", 0) <= power_revision
                    ):
                        uncertain_power()
                    if (
                        not mode_confirmed
                        or not confirmed
                        or (
                            expected_sizes is not None
                            and expected_sizes != (len(self.segment_colors), len(self.segment_brightness))
                        )
                        or any(
                            index >= len(self.segment_colors) or self.segment_colors[index] != rgb
                            for index, rgb in expected_colors.items()
                        )
                        or any(
                            index >= len(self.segment_brightness) or self.segment_brightness[index] != value
                            for index, value in expected_brightness.items()
                        )
                    ):
                        raise RuntimeError(f"Failed to confirm segment {operation}")
                elif not preserve_power and attempted and self.profile.can_read(ReadDomain.POWER):
                    if not await self.refresh_state(
                        RefreshRequest(
                            required_domains=frozenset({ReadDomain.POWER}),
                            query_native_settings=False,
                            query_segments=False,
                        )
                    ):
                        uncertain_power()
            except BaseException as error:
                failed = True
                if (
                    attempted_packets
                    and same_control_profile(self.profile, profile)
                    and self._profile_generation == generation
                    and self._mode_write_generation == write_generation
                ):
                    affected_sources = self._discard_unconfirmed_source_colours(attempted_packets)
                    task = asyncio.current_task()
                    if (
                        affected_sources
                        and not isinstance(error, asyncio.CancelledError)
                        and task is not None
                        and not task.cancelling()
                    ):
                        try:
                            async with asyncio.timeout(_SEGMENT_READ_TIMEOUT):
                                await self.refresh_state(RefreshRequest(refresh_all=True, query_segments=True))
                        except Exception:
                            _LOGGER.debug("Unconfirmed source colour reconciliation failed", exc_info=True)
                raise
            finally:
                try:
                    if power is not None and self._static_write_attempts > batch_start:
                        try:
                            power_guard()
                            if power_request is not None and not await self.refresh_state(power_request):
                                raise RuntimeError("Cannot observe power after segment painting")
                            power_guard()
                            if source_power and not await async_restore_source_flags(
                                self._as_coordinator, source_power, write_guard=power_guard
                            ):
                                raise RuntimeError("Failed to restore source power after segment painting")
                            if self.is_on is not power:
                                await self.send_command(build_power(power), write_guard=power_guard)
                                if not await self.refresh_state(
                                    RefreshRequest(
                                        on=power,
                                        required_domains=frozenset({ReadDomain.POWER}),
                                        query_native_settings=frozenset(source_power),
                                        query_segments=False,
                                    )
                                ):
                                    raise RuntimeError("Failed to restore power after segment painting")
                            power_guard()
                            if source_power and self._fresh_source_power() != source_power:
                                raise RuntimeError("Failed to restore source power after segment painting")
                        except BaseException as error:
                            uncertain_power()
                            if not failed:
                                raise
                            _LOGGER.debug(
                                "Power restoration failed after segment %s for Govee %s (%s)",
                                operation,
                                self.model,
                                type(error).__name__,
                            )
                finally:
                    if attempted:
                        self.async_set_updated_data(self.data or {})
