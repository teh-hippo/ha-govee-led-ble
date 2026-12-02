"""Notification decoding and expected-state tracking for the Govee BLE coordinator."""

import asyncio
import logging
import time
from typing import Any

from bleak import BleakClient

from .const import (
    NATIVE_ZONE_CONTROLS,
    PERCENT_BRIGHTNESS_STATUS_GRAMMARS,
    ReadDomain,
    get_profile,
    profile_with_physical_ic_count,
)
from .coordinator_base import _CoordinatorBase
from .coordinator_expectations import effect_expectation_matches, expectations_from_packet
from .coordinator_status import (
    ParsedColorModeResponse,
    ParsedMode,
    ParsedStatusEnvelope,
    StatusDomain,
    decode_status_frame_result,
    parse_color_mode,
    status_is_authorized,
)
from .dreamview import dreamview_parser
from .generated_protocol_adapter import (
    BulkStatusCollector,
    build_bulk_status_query,
    is_bulk_status_frame,
    parse_boolean_control,
    parse_command_ack_result,
    parse_command_result,
    parse_native_camera_control,
    parse_physical_ic_count,
    parse_video_device_info_status,
    parse_zone_notification,
    source_readback,
    table_kelvin_rgb,
    upload_ack_success,
    video_parameters_from_brightness,
)
from .installation_controls import installation_control_status
from .low_blue_light import parse_setting as parse_low_blue_light_setting
from .low_blue_light import setting_state as low_blue_light_state
from .music_semantics import (
    music_body_params_for_mode,
)
from .protocol_core import decode_wire_brightness
from .protocol_semantics import ParsedProtocolStatus
from .video_applicability import VideoSaturationRoute, video_saturation_route

_LOGGER = logging.getLogger(__name__)

EXPECTED_STATE_TTL = 2.0
_COMMAND_ECHO_PREFIX = b"\x33"
_STATUS_PREFIX = 0xAA
_STATIC_SOURCE_ATTRS = {"rgb_color": "rgb_color_source", "color_temp_kelvin": "color_temp_kelvin_source"}
_COLOR_MODE_FIELDS = (
    "diy_companion",
    "video_full_screen",
    "video_parameters",
    "video_saturation",
    "video_sound_effects",
    "video_sound_effects_softness",
    "music_sensitivity",
    "music_calm",
    "music_color",
    "music_fixed_colour",
    "music_left_colour",
    "music_right_colour",
    "white_brightness",
)
_COLOR_EXPECTATION_FIELDS = frozenset(
    (
        "color_mode",
        "effect",
        "scene_code",
        "unknown_scene_code",
        "rgb_color",
        "color_temp_kelvin",
        "music_mode",
        "video_mode",
        *_COLOR_MODE_FIELDS,
    )
)

_OPTIONAL_CONTROL_DOMAINS = frozenset({ReadDomain.INSTALLATION_DIRECTION, ReadDomain.CAMERA_HEALTH})


def _bulk_version(version: Any) -> str | None:
    parts = (int(version.major), int(version.minor), int(version.patch))
    return f"{parts[0]}.{parts[1]:02d}.{parts[2]:02d}" if any(parts) else None


class _NotificationMixin(_CoordinatorBase):
    """Decodes status notifications and reconciles them with recently written values."""

    def _notification_authority_profile(self) -> Any:
        return self._authorization_profile() if get_profile(self.model).requires_pact_confirmation else self.profile

    def _init_observation_state(self) -> None:
        self._bulk_collector: BulkStatusCollector | None = None
        self._configured_strings_ambiguous_token: object | None = None
        self._geometry_read_reservations: dict[asyncio.Task[Any], bool] = {}
        self._bulk_query_deadline: float | None = None
        self._bulk_mode_unqualified = False
        self._bulk_query_incomplete = False
        self.packet_log: list[dict[str, Any]] = []
        self._expected_state: dict[str, tuple[Any, float]] = {}
        self._notify_started_monotonic: float | None = None
        self._last_rx_monotonic: float | None = None
        self._domain_revisions: dict[StatusDomain, int] = {}
        self._field_revisions: dict[str, int] = {}
        self._field_received_at: dict[str, float] = {}
        self._domain_received_at: dict[StatusDomain, float] = {}
        self._revision_event = asyncio.Event()
        self.projector_appearance = None
        self.projector_appearance_observed = False
        self.projector_mode_active = False
        self._projector_token = None
        self._projector_generation = -1
        self._projector_profile = None
        self._projector_reply = None
        self._projector_collector = None

    def _arm_expected(self, packet: bytes, *, expectations: dict[str, Any] | None = None) -> None:
        expectations = (
            expectations
            if expectations is not None
            else expectations_from_packet(
                packet,
                self.model,
                static_echoes_color=self.profile.static_readback_echoes_color,
                profile=self.profile,
                identity=self,
            )
        )
        if "color_mode" in expectations:
            if self.profile.command_grammar_has("diy_companion_required"):
                self._field_received_at.pop("diy_companion", None)
            if expectations["color_mode"][0] is not ParsedMode.COLOUR:
                self.projector_appearance = None
                self.projector_appearance_observed = False
                self.projector_mode_active = False
                self._static_colour_known = False
                self.segment_kelvin = [None] * self.profile.segment_count
                self.segment_brightness_known = [False] * self.profile.segment_count
                for field in tuple(self._expected_state):
                    if field.startswith("segment_colour_"):
                        self._expected_state.pop(field, None)
                for source in self.profile.light_sources:
                    self._expected_state.pop(f"source_kelvin_{source.key}", None)
                if self.rgb_color_source == "observed":
                    self.rgb_color_source = "retained"
                if self.color_temp_kelvin_source == "observed":
                    self.color_temp_kelvin_source = "retained"
            for field in _COLOR_EXPECTATION_FIELDS:
                self._expected_state.pop(field, None)
        self._arm_expected_values(expectations)

    def _arm_expected_values(self, expectations: dict[str, Any]) -> None:
        """Protect optimistic fields from reordered replies until their verification window ends."""
        deadline = time.monotonic() + EXPECTED_STATE_TTL
        for field, value in expectations.items():
            self._expected_state[field] = (value, deadline)

    def _accept_expected_values(self, values: dict[str, Any]) -> bool:
        """Accept a composite reply atomically; one stale sibling rejects the whole group."""
        return all(self._accept_expected(field, value) for field, value in values.items())

    def _accept_expected(self, field: str, value: Any) -> bool:
        """Consult the optimistic window for `field`.

        Returns True when the reply agrees or the deadline has passed; returns False to
        drop a stale reply that still disagrees in-window. Matching expectations remain
        authoritative until the deadline so a later reordered reply cannot overwrite them.
        """
        expectation = self._expected_state.get(field)
        if expectation is None:
            return True
        expected, deadline = expectation
        if time.monotonic() >= deadline:
            del self._expected_state[field]
            return True
        if effect_expectation_matches(field, value, expected):
            return True
        _LOGGER.debug("Ignoring stale %s for %s: %r (expecting %r)", field, self.address, value, expected)
        return False

    def _select_color_mode(self, parsed: ParsedColorModeResponse, *, scene_effect: str | None = None) -> None:
        if parsed.mode is not ParsedMode.SCENE or parsed.scene_code != self._scene_code:
            self._clear_retained_scene_body()
        self._scene_code = parsed.scene_code if parsed.mode is ParsedMode.SCENE else None
        self.effect = scene_effect if parsed.mode is ParsedMode.SCENE else None
        self.diy_code = parsed.diy_code if parsed.mode is ParsedMode.DIY else None
        self.music_mode = (
            parsed.music_mode or (self.music_mode if self.profile.music_readback_ambiguous else "off")
            if parsed.mode is ParsedMode.MUSIC
            else "off"
        )
        self.video_mode = (parsed.video_mode or "off") if parsed.mode is ParsedMode.VIDEO else "off"

    def _apply_color_mode_payload(
        self,
        parsed: ParsedColorModeResponse,
    ) -> tuple[str, ...]:
        gradual_present = self.profile.static_readback_gradual and (
            parsed.static_fields is None or "static_gradual" in parsed.static_fields
        )
        if parsed.mode is ParsedMode.COLOUR and gradual_present and parsed.multi_effect_flag not in (0, 1):
            raise ValueError("invalid static gradual flag")
        if parsed.mode is ParsedMode.DIY:
            mode_detail = parsed.diy_code
        elif parsed.mode is ParsedMode.COLOUR and self.profile.static_readback_echoes_color:
            mode_detail = None if parsed.native_projector else parsed.raw_mode
        else:
            mode_detail = None
        observed_color_mode = parsed.mode, mode_detail
        mode_values: dict[str, Any] = {"color_mode": observed_color_mode}
        if parsed.mode is ParsedMode.DIY and parsed.diy_companion is not None:
            mode_values["diy_companion"] = parsed.diy_companion
        if not self._accept_expected_values(mode_values):
            return ()
        if self.profile.projector_grammar is not None:
            self.projector_mode_active = parsed.native_projector and parsed.mode is ParsedMode.COLOUR
            if not self.projector_mode_active:
                self.projector_appearance = None
                self.projector_appearance_observed = False
        transition = self._mode_transition
        if transition is not None and transition.static_restore_started and parsed.mode is not ParsedMode.COLOUR:
            transition.superseded = True
        if (
            parsed.mode is ParsedMode.DIY
            and self._pre_mode_snapshot is None
            and self._incomplete_static_exit is None
            and transition is None
            and self.static_mode_confirmed()
            and self._power_known
            and (not self._recovery_brightness_supported() or self._brightness_pct_known)
        ):
            snapshot = self.capture_effect_control_state()
            if snapshot.static_colour_observed and self._prepare_static_colour(snapshot) is not None:
                self._pre_mode_snapshot = snapshot
                self._pre_mode_profile = self.profile
                self._pre_mode_needs_qualification = True
        self._observed_color_mode = parsed.mode
        self._observed_mode_write_generation = self._mode_write_generation
        self._observed_mode_profile_generation = self._profile_generation
        if (
            parsed.mode is ParsedMode.COLOUR
            and self.color_mode is not ParsedMode.COLOUR
            and (self._mode_transition is None or not self._mode_transition.captured)
        ):
            self._discard_static_baseline(keep_incomplete_exit=True)
        if parsed.mode is not ParsedMode.COLOUR or self.color_mode is not ParsedMode.COLOUR:
            if parsed.mode is not ParsedMode.COLOUR:
                self._static_colour_known = False
                self.segment_kelvin = [None] * self.profile.segment_count
                self.segment_brightness_known = [False] * self.profile.segment_count
                for source in self.profile.light_sources:
                    self._expected_state.pop(f"source_kelvin_{source.key}", None)
            self._static_rgb_known = False
            # Direct authority belongs to one uninterrupted static-mode interval.
            # Keep the values as last-known knowledge, not current readback evidence.
            if self.rgb_color_source == "observed":
                self.rgb_color_source = "retained"
            if self.color_temp_kelvin_source == "observed":
                self.color_temp_kelvin_source = "retained"
        self.color_mode = parsed.mode
        if parsed.mode is not ParsedMode.SCENE:
            self._scene_code = None
        # Track the device's scene independently from Home Assistant's configured effect-list projection.
        scene_effect = parsed.effect if parsed.effect in self.scene_name_set else None
        # A scene we cannot name still leaves the light running something, and effect has to stay
        # None because HA rejects one outside effect_list.
        unknown_scene_code = parsed.scene_code if scene_effect is None else None
        observed: list[str] = ["color_mode"]
        if self.profile.projector_grammar is not None:
            observed.append("projector_mode_active")
        if parsed.source_values is not None and self._accept_expected_values(parsed.source_values):
            for source_field, source_value in parsed.source_values.items():
                setattr(self, source_field, source_value)
            observed.extend(parsed.source_values)
        accept_parameters = True
        # Readback mirror of _enter_static_mode: committing one mode clears the others.
        if parsed.mode is ParsedMode.MUSIC:
            if parsed.music_mode is None:
                self._select_color_mode(parsed)
                observed.extend(("effect", "diy_code"))
                accept_parameters = self.profile.music_readback_ambiguous
            elif self._accept_expected("music_mode", parsed.music_mode):
                if parsed.music_mode != self.music_mode:
                    self._music_palette = self._music_body = None
                self._select_color_mode(parsed)
                observed.append("music_mode")
            else:
                accept_parameters = False
        elif parsed.mode is ParsedMode.VIDEO:
            if parsed.video_mode is not None and self._accept_expected("video_mode", parsed.video_mode):
                self._select_color_mode(parsed)
                observed.append("video_mode")
            else:
                accept_parameters = False
        elif parsed.mode is ParsedMode.DIY:
            if self._accept_expected("effect", None):
                self._select_color_mode(parsed)
                observed.extend(("effect", "diy_code"))
            else:
                accept_parameters = False
        elif parsed.mode is ParsedMode.SCENE:
            values = {
                "effect": scene_effect,
                "scene_code": parsed.scene_code,
                "unknown_scene_code": unknown_scene_code,
            }
            if self._accept_expected_values(values):
                self._select_color_mode(parsed, scene_effect=scene_effect)
                observed.extend(values)
        elif parsed.mode is ParsedMode.COLOUR:
            if self._accept_expected("effect", None):
                self._select_color_mode(parsed)
                observed.append("effect")
        else:
            self._select_color_mode(parsed)
            observed.append("effect")
        if self.music_mode == "off":
            self._music_palette = self._music_body = None
        if accept_parameters:
            if parsed.mode is ParsedMode.MUSIC and parsed.music_color_present and parsed.music_color is None:
                if self._accept_expected("music_color", None):
                    self.music_color = None
                    observed.append("music_color")
            for attr in _COLOR_MODE_FIELDS:
                if attr == "music_color" and not parsed.music_color_present:
                    continue
                if (
                    attr == "video_saturation"
                    and video_saturation_route(self.profile, self) is VideoSaturationRoute.REGISTER
                ):
                    if (value := parsed.video_saturation) is not None and self._accept_expected(
                        "video_mode_saturation_byte", value
                    ):
                        self.video_mode_saturation_byte = value
                        observed.append("video_mode_saturation_byte")
                    continue
                if (value := getattr(parsed, attr)) is not None:
                    if self._accept_expected(attr, value):
                        setattr(self, attr, value)
                        observed.append(attr)
        if parsed.mode is ParsedMode.COLOUR:
            if parsed.segment_colors is not None and (
                not self._segment_layout_confirmed() or self._segment_collection_expired()
            ):
                return tuple(observed)
            if parsed.left_bar_kelvin is not None and parsed.right_bar_kelvin is not None:
                self.left_bar_kelvin, self.right_bar_kelvin = parsed.left_bar_kelvin, parsed.right_bar_kelvin
                if parsed.left_bar_kelvin or parsed.right_bar_kelvin:
                    self._static_rgb_known = False
                if parsed.left_bar_kelvin != parsed.right_bar_kelvin:
                    self.color_temp_kelvin = None
                    self.color_temp_kelvin_source = "initial"
                observed.extend(("left_bar_kelvin", "right_bar_kelvin"))
            if gradual_present:
                # AA05 describes the colour mode; only AAA3 confirms a setting write.
                self.static_gradual = bool(parsed.multi_effect_flag)
                observed.append("static_gradual")
            if (
                parsed.zero_kelvin_reported
                and self.profile.segment_colour_mode_ambiguous
                and not self.profile.static_readback_zero_kelvin_is_rgb
                and self.color_temp_kelvin_source == "observed"
                and self._accept_expected("color_temp_kelvin", None)
            ):
                self.color_temp_kelvin_source = "retained"
                if (
                    self.segment_state_source == "observed"
                    and self.source_field_fresh("segment_colors")
                    and self._field_revisions.get("segment_colors", 0) > self._kelvin_observed_segment_revision
                ):
                    observed.extend(self._project_segment_palette())
            if self.profile.status_grammar_has("gradient_status"):
                self.gradient = parsed.gradient
                observed.append("gradient")
            static_values: dict[str, Any] = {}
            if parsed.color_temp_unknown:
                if self._accept_expected_values({"rgb_color": None, "color_temp_kelvin": None}):
                    self.color_temp_unknown = True
                    self.color_temp_kelvin = None
                    self.color_temp_kelvin_source = "observed"
                    self.rgb_color_source = "retained"
                    self._static_rgb_known = False
                    observed.extend(("rgb_color", "color_temp_kelvin"))
                return tuple(observed)
            if parsed.rgb_color is not None and (
                self.profile.static_readback_echoes_color
                if parsed.static_fields is None
                else "rgb_color" in parsed.static_fields
            ):
                static_values["rgb_color"] = parsed.rgb_color
            if (
                (self.profile.static_readback_kelvin or self.profile.static_readback_nonzero_kelvin)
                and (parsed.static_fields is None or "color_temp_kelvin" in parsed.static_fields)
                and (
                    parsed.color_temp_kelvin is not None
                    or self.profile.static_readback_kelvin
                    and self.profile.static_readback_zero_kelvin_is_rgb
                )
                and not (
                    parsed.left_bar_kelvin is not None
                    and parsed.right_bar_kelvin is not None
                    and parsed.left_bar_kelvin != parsed.right_bar_kelvin
                )
            ):
                static_values["color_temp_kelvin"] = parsed.color_temp_kelvin
            accepted_values = dict(static_values)
            if "rgb_color" in static_values and "color_temp_kelvin" not in static_values:
                kelvin = self.color_temp_kelvin
                if kelvin is None or static_values["rgb_color"] != table_kelvin_rgb(kelvin):
                    accepted_values["color_temp_kelvin"] = None
            if self._accept_expected_values(accepted_values):
                if static_values:
                    self.color_temp_unknown = False
                if static_values.get("color_temp_kelvin") is not None:
                    self._static_rgb_known = False
                    self._kelvin_observed_segment_revision = self._field_revisions.get("segment_colors", 0)
                    if self.profile.kelvin_readback_ignores_segment_rgb:
                        for index in range(self.profile.segment_count):
                            self._expected_state.pop(f"segment_colour_{index}", None)
                    whole_kelvin_segments = not any(source.segments for source in self.profile.light_sources) or (
                        self.profile.kelvin_readback_ignores_segment_rgb
                        and not self.profile.supports_segment_color_temperature
                        and not any(
                            source.native_control or source.kelvin_hint_source is not None
                            for source in self.profile.light_sources
                        )
                    )
                    if self.profile.supports_segments and whole_kelvin_segments:
                        if not self.profile.supports_segment_color_temperature:
                            self.segment_kelvin = [static_values["color_temp_kelvin"]] * self.profile.segment_count
                        elif len(self.segment_kelvin) == self.profile.segment_count:
                            self.segment_kelvin = [None if intent == 0 else intent for intent in self.segment_kelvin]
                elif (
                    "color_temp_kelvin" in static_values
                    and static_values["color_temp_kelvin"] is None
                    and self.profile.static_readback_zero_kelvin_is_rgb
                    and self.profile.kelvin_readback_ignores_segment_rgb
                    and self.profile.supports_segments
                    and not self.profile.supports_segment_color_temperature
                ):
                    self.segment_kelvin = [0] * self.profile.segment_count
                    self._pending_kelvin_exit = False
                if (
                    static_values.get("color_temp_kelvin") is not None
                    and "rgb_color" not in static_values
                    and self.rgb_color_source == "observed"
                ):
                    self.rgb_color_source = "retained"
                for attr, value in accepted_values.items():
                    setattr(self, attr, value)
                    setattr(self, _STATIC_SOURCE_ATTRS[attr], "observed" if attr in static_values else "initial")
                if static_values.get("color_temp_kelvin") is not None or "rgb_color" in static_values:
                    self._static_colour_known = True
                if (
                    "rgb_color" in static_values
                    and "color_temp_kelvin" not in static_values
                    and self.color_temp_kelvin_source == "observed"
                ):
                    self.color_temp_kelvin_source = "retained"
                observed.extend(static_values)
            if parsed.segment_colors is not None:
                observed.extend(self._apply_segment_palette(list(parsed.segment_colors)))
            for source in self.profile.light_sources:
                field = f"{source.control.removesuffix('_enabled')}_kelvin"
                reported = (parsed.source_values or {}).get(field, getattr(parsed, field, None))
                if type(reported) is not int or not self._accept_expected(f"source_kelvin_{source.key}", reported):
                    continue
                if len(self.segment_kelvin) != self.profile.segment_count:
                    self.segment_kelvin = [None] * self.profile.segment_count
                for index in source.segments:
                    if index <= len(self.segment_kelvin):
                        self.segment_kelvin[index - 1] = reported
        return tuple(observed)

    def _handle_bulk_notification(self, frame: bytes) -> bool:
        authority = self._notification_authority_profile()
        if not is_bulk_status_frame(frame, authority):
            return False
        collector = self._bulk_collector
        if collector is None:
            self._record_packet(
                "rx",
                frame,
                outcome="rejected",
                reason="unsolicited_bulk_status",
                parser=f"{(self.profile.bulk_status_grammar or '').lower()}_bulk",
            )
            return True
        if self._bulk_query_deadline is not None and time.monotonic() >= self._bulk_query_deadline:
            self._bulk_collector = None
            self._record_packet(
                "rx",
                frame,
                outcome="rejected",
                reason="expired_bulk_status",
                parser=f"{(self.profile.bulk_status_grammar or '').lower()}_bulk",
            )
            return True
        result = collector.feed(frame)
        if result.parsed is None:
            if collector.complete:
                self._revision_event.set()
            self._record_packet(
                "rx",
                frame,
                outcome="rejected" if result.rejection else "parsed",
                reason=result.rejection.value if result.rejection else "bulk_status_fragment",
                parser=result.parser,
            )
            return True
        try:
            records = result.parsed.records
            if authority.bulk_status_grammar_has("bulk_identity"):
                power = next((record for record in records if getattr(record.domain, "name", None) == "power"), None)
                zones = next(
                    (record for record in records if getattr(record.domain, "name", None) == "zone_enable"), None
                )
                if power is not None and zones is not None and bool(power.body.is_on) != zones.body.master_enabled:
                    raise ValueError("Bulk master power observations disagree")
            decode_generation = self._profile_generation
            parsed_modes: dict[int, ParsedColorModeResponse] = {}
            unqualified_mode = False
            for record in records:
                domain = getattr(record.domain, "name", None)
                if domain == "colour_mode":
                    parsed_modes[id(record)] = parse_color_mode(record, self.model, profile=authority)
                elif domain == "power" and record.body.is_on not in (0, 1):
                    raise ValueError("Bulk power flag is invalid")
                elif domain == "brightness" and not 0 <= record.body.percent <= 100:
                    raise ValueError("Bulk brightness is outside percentage bounds")
                elif domain == "gradual" and record.body.flag not in (0, 1):
                    raise ValueError("Bulk gradual flag is invalid")
                elif domain == "power_on_behaviour" and getattr(record.body.state, "name", None) is None:
                    raise ValueError("Bulk power-on behaviour is unknown")
            independent_mode = not authority.bulk_status_grammar_has("bulk_compact") and authority.can_read(
                ReadDomain.COLOUR_MODE
            )
            opaque_mode = independent_mode and any(mode.mode is ParsedMode.UNKNOWN for mode in parsed_modes.values())
            for record in records:
                domain = getattr(record.domain, "name", None)
                if domain == "colour_mode" and authority.supports_color_mode_readback:
                    parsed_mode = (
                        parsed_modes[id(record)]
                        if decode_generation == self._profile_generation
                        else parse_color_mode(record, self.model, profile=authority)
                    )
                    if independent_mode and parsed_mode.mode is ParsedMode.UNKNOWN:
                        # This record cannot replace the independent selector or erase retained colour intent.
                        unqualified_mode |= self._accept_expected("color_mode", (ParsedMode.UNKNOWN, None))
                    else:
                        observed = self._apply_color_mode_payload(parsed_mode)
                        if "color_mode" in observed:
                            unqualified_mode = False
                        self._mark_received(StatusDomain.COLOUR_MODE, *observed)
                elif domain == "power" and authority.can_read(ReadDomain.POWER):
                    value = bool(record.body.is_on)
                    if self._accept_expected("is_on", value):
                        self.is_on = value
                        self._mark_received(StatusDomain.POWER, "is_on")
                elif domain == "brightness" and authority.can_read(ReadDomain.BRIGHTNESS):
                    percent = int(record.body.percent)
                    if self._accept_expected("brightness_pct", percent):
                        self.brightness_pct = percent
                        self._mark_received(StatusDomain.BRIGHTNESS, "brightness_pct")
                elif domain == "identity" and self.profile.bulk_status_grammar_has("bulk_identity"):
                    identity = record.body
                    selector = getattr(identity.selector, "name", None)
                    fields = (
                        (
                            (ReadDomain.FIRMWARE, "fw_version", identity.detail.firmware),
                            (ReadDomain.HARDWARE, "hw_version", identity.detail.hardware),
                        )
                        if selector == "main"
                        else (
                            (ReadDomain.WIRELESS_FIRMWARE, "wireless_firmware_version", identity.detail.firmware),
                            (ReadDomain.WIRELESS_HARDWARE, "wireless_hardware_version", identity.detail.hardware),
                        )
                        if selector == "wireless"
                        else ()
                    )
                    for read_domain, field, version in fields:
                        if authority.can_read(read_domain):
                            observed = (field,) if self._observe_identity_field(field, _bulk_version(version)) else ()
                            self._mark_received(read_domain, *observed)
                elif domain == "zone_enable":
                    zone_values: dict[str, bool] = {
                        name: bool(getattr(record.body, name))
                        for name in NATIVE_ZONE_CONTROLS
                        if name in authority.boolean_controls and hasattr(record.body, name)
                    }
                    self.boolean_control_state.update(zone_values)
                    self._mark_received(StatusDomain.OTHER, *(f"boolean_{name}" for name in zone_values))
                    if authority.bulk_status_grammar_has("bulk_identity"):
                        value = bool(record.body.master_enabled)
                        if authority.can_read(ReadDomain.POWER) and self._accept_expected("is_on", value):
                            self.is_on = value
                            self._mark_received(StatusDomain.POWER, "is_on")
                elif domain == "gradual" and "gradual" in authority.boolean_controls:
                    self.boolean_control_state["gradual"] = bool(record.body.flag)
                    self.static_gradual = bool(record.body.flag)
                    self._mark_received(StatusDomain.OTHER, "boolean_gradual", "static_gradual")
                elif domain == "segments" and not opaque_mode and authority.can_read(ReadDomain.SEGMENTS):
                    self._mark_received(StatusDomain.SEGMENTS, *self._apply_segment_group(record))
                elif domain == "power_on_behaviour" and authority.supports_power_on_behaviour:
                    self.power_on_behaviour = record.body.state.name
                    self._mark_received(StatusDomain.OTHER, "power_on_behaviour")
            self._bulk_query_incomplete = False
            self._bulk_collector = None
            if unqualified_mode:
                self._bulk_mode_unqualified = True
                if self._mode_transition is None or not self._mode_transition.captured:
                    self._field_received_at.pop("segment_colors", None)
                    self._field_received_at.pop("segment_brightness", None)
            self._mark_received(
                StatusDomain.OTHER, "bulk_status", *(("unqualified_bulk_mode",) if unqualified_mode else ())
            )
            self._record_packet("rx", frame, outcome="parsed", reason="bulk_status_fragment", parser=result.parser)
            self.async_set_updated_data(self.data or {})
        except ValueError:
            collector.failed = True
            self._revision_event.set()
            self._record_packet("rx", frame, outcome="rejected", reason="semantic_rejected", parser=result.parser)
            _LOGGER.debug("Rejected complete bulk status for %s", self.model, exc_info=True)
        return True

    async def _async_read_bulk_status(
        self,
        client: BleakClient,
        *,
        deadline: float,
        domains: tuple[str, ...] | None = None,
        query: bytes | None = None,
        allow_complete_rejection: bool = False,
        qualify_mode: bool = False,
    ) -> bool:
        if self._bulk_query_incomplete:
            return False
        self._reconcile_authorization()
        packet = query if query is not None else build_bulk_status_query(self._authorization_profile(), domains=domains)
        collector = BulkStatusCollector(self.profile.bulk_status_grammar or "H60A")
        baseline = {"bulk_status": self._field_revisions.get("bulk_status", 0)}
        mode_hint_revision = self._field_revisions.get("unqualified_bulk_mode", 0)
        generation, token = self._profile_generation, self._notification_token
        attempted = succeeded = False

        def discarded_reply() -> bool:
            return allow_complete_rejection and collector.complete and collector.failed

        def before_write() -> None:
            nonlocal attempted
            attempted = True
            self._bulk_collector = collector
            self._bulk_query_deadline = deadline
            self._bulk_query_incomplete = True

        try:
            await self._async_write_packet(client, packet, before_write=before_write, cleanup_deadline=deadline)
            received = await self._wait_for_revisions(baseline, {}, deadline, stop=discarded_reply)
            succeeded = (
                (received and not self._bulk_query_incomplete or discarded_reply())
                and generation == self._profile_generation
                and self._client is client
                and client.is_connected
                and self._notification_token is token
            )
        finally:
            if attempted and self._client is client and self._notification_token is token:
                self._bulk_collector = None
                self._bulk_query_deadline = None
                # Only an isolated optional read can discard a fully drained, rejected reply.
                self._bulk_query_incomplete = not succeeded
        if not succeeded or self._field_revisions.get("unqualified_bulk_mode", 0) <= mode_hint_revision:
            return succeeded
        return await self._async_qualify_bulk_mode(client, deadline=deadline, required=qualify_mode)

    async def _async_qualify_bulk_mode(self, client: BleakClient, *, deadline: float, required: bool) -> bool:
        from .generated_protocol_adapter import build_colour_mode_query

        transition = self._mode_transition
        captured = transition is not None and transition.captured and transition.purpose is not None
        token, generation, authorization = (
            self._notification_token,
            self._profile_generation,
            self._authorization_generation,
        )

        def same_subscription() -> bool:
            return (
                self._client is client and self._notification_token is token and self._profile_generation == generation
            )

        try:
            if self._bulk_mode_unqualified and (required or captured):
                await self._async_read_setting_fields(
                    client,
                    build_colour_mode_query(self.model, profile=self._authorization_profile()),
                    ("color_mode",),
                    deadline=deadline,
                )
            if (
                not self._bulk_mode_unqualified
                and same_subscription()
                and authorization == self._authorization_generation
                and self._observed_color_mode not in (None, ParsedMode.UNKNOWN)
                and self.source_field_fresh("color_mode")
            ):
                if (
                    not required
                    and transition is not None
                    and transition.static_restore_started
                    and transition.current()
                    and self.color_mode is ParsedMode.COLOUR
                    and self.profile.can_read(ReadDomain.SEGMENTS)
                ):
                    return await self._send_state_queries(
                        query_power=False,
                        query_brightness=False,
                        query_color_mode=False,
                        query_segments=True,
                        query_native_settings=False,
                        deadline=deadline,
                    )
                return True
            return not (required or captured)
        finally:
            if self._bulk_mode_unqualified and same_subscription():
                self._observed_color_mode = ParsedMode.UNKNOWN
                self._field_received_at.pop("color_mode", None)
                if captured and transition is not None:
                    transition.superseded = True

    def _deliver_command_ack(self, ack: Any) -> None:
        """Resolve any pending setting or upload ACK future this reply answers."""
        setting = self._setting_ack
        if setting is not None:
            client, token, opcode, future = setting
            if (
                not ack.parsed.is_upload
                and int(ack.parsed.opcode) == opcode
                and self._client is client
                and client.is_connected
                and self._notification_token is token
                and not future.done()
            ):
                future.set_result(bool(ack.parsed.is_success))
        pending = self._upload_ack
        if pending is not None:
            ack_success = upload_ack_success(ack.parsed, pending.subtype, pending.mode, protocol=pending.protocol)
            if ack_success is None:
                upload = getattr(ack.parsed, "upload", None)
                _LOGGER.debug(
                    "Effect upload ACK ignored model=%s expected_protocol=%02X expected_subtype=%02X "
                    "expected_mode=%s received_protocol=%s received_subtype=%s",
                    self.model,
                    pending.protocol,
                    pending.subtype,
                    pending.mode,
                    getattr(ack.parsed, "header", getattr(ack.parsed, "protocol_id", None)),
                    getattr(upload, "opcode", getattr(ack.parsed, "opcode", None)),
                )
            if (
                ack_success is not None
                and self._client is pending.client
                and pending.client.is_connected
                and self._notification_token is pending.token
                and self._profile_generation == pending.profile_generation
                and not pending.future.done()
            ):
                self._revalidate_upload_ack()
                if not pending.future.done():
                    pending.future.set_result(ack_success)

    def _apply_display_setting(self, generated: Any, observed: tuple[str, ...]) -> tuple[str, ...]:
        """Apply a display-setting reply; ``observed`` is returned unchanged when it sets nothing."""
        if getattr(generated.body.setting, "name", None) == "sensitivity" and self.profile.supports_video_sensitivity:
            value = int(generated.body.payload.value)
            if not self.profile.video_sensitivity_min <= value <= self.profile.video_sensitivity_max:
                raise ValueError("video sensitivity is outside profile limits")
            if self._accept_expected("video_sensitivity", value):
                self.video_sensitivity = value
                observed = ("video_sensitivity",)
        if getattr(generated.body.setting, "name", None) == "hdmi_input" and self.profile.supports_hdmi_input:
            value = int(generated.body.payload.selected)
            if not 1 <= value <= self.profile.hdmi_input_count:
                raise ValueError("HDMI input is outside profile limits")
            hdmi_values: dict[str, Any] = {"video_hdmi_input": value}
            if generated.body.length == 2:
                mask = int(generated.body.payload.connected_mask)
                hdmi_values["video_hdmi_inputs_connected"] = (
                    bool(mask & (1 << 7)),
                    bool(mask & (1 << 6)),
                    bool(mask & (1 << 5)),
                    bool(mask & (1 << 4)),
                )
            if self._accept_expected_values(hdmi_values):
                self.video_hdmi_input = value
                if "video_hdmi_inputs_connected" in hdmi_values:
                    self.video_hdmi_inputs_connected = hdmi_values["video_hdmi_inputs_connected"]
                observed = tuple(hdmi_values)
        if (
            getattr(generated.body.setting, "name", None) == "colour_calibration"
            and self.profile.supports_video_color_calibration
        ):
            payload = generated.body.payload
            calibration_values: tuple[int, ...] = (int(payload.yellow), int(payload.blue), int(payload.purple))
            if generated.body.length == 4:
                calibration_values += (int(payload.red),)
            if any(
                not self.profile.video_color_calibration_min <= value <= self.profile.video_color_calibration_max
                for value in calibration_values
            ):
                raise ValueError("video colour calibration is outside profile limits")
            if self._accept_expected("video_color_calibration", calibration_values):
                self.video_color_calibration = calibration_values
                observed = ("video_color_calibration",)
        if (
            getattr(generated.body.setting, "name", None) == "saturation"
            and self.profile.supports_video_saturation
            and video_saturation_route(self.profile, self) is VideoSaturationRoute.REGISTER
        ):
            value = int(generated.body.payload.value)
            self.profile.validate_video_saturation(value)
            if self._accept_expected("video_saturation", value):
                self.video_saturation = value
                observed = ("video_saturation",)
        if (
            getattr(generated.body.setting, "name", None) == "whole_relative_brightness"
            and self.profile.supports_whole_relative_brightness
        ):
            value = int(generated.body.payload.value)
            if self._accept_expected("whole_relative_brightness", value):
                self.whole_relative_brightness = value
                observed = ("whole_relative_brightness",)
        if generated.body.setting == 6 and self.profile.video_white_balance_representation == "scalar":
            scalar_value = int(generated.body.payload.value)
            if self._accept_expected("white_balance_scalar", scalar_value):
                self.white_balance_scalar = scalar_value
                observed = ("white_balance_scalar",)
        if getattr(generated.body.setting, "name", None) == "hdr_contrast" and self.profile.supports_hdr_contrast:
            values = {
                "hdr_enabled": bool(generated.body.payload.is_enabled),
                "hdr_contrast": int(generated.body.payload.contrast),
            }
            if not self.profile.video_hdr_contrast_min <= values["hdr_contrast"] <= self.profile.video_hdr_contrast_max:
                raise ValueError("HDR contrast is outside profile limits")
            if self._accept_expected_values(values):
                for field, value in values.items():
                    setattr(self, field, value)
                observed = tuple(values)
        if generated.body.setting == 0 and self.profile.video_white_balance_representation == "position":
            payload = generated.body.payload
            values = {
                "white_balance_flag": int(payload.current_flag),
                "white_balance_red": int(payload.current_red),
                "white_balance_blue": int(payload.current_blue),
                "white_balance_default_flag": int(payload.reset_flag),
                "white_balance_default_red": int(payload.reset_red),
                "white_balance_default_blue": int(payload.reset_blue),
            }
            if self._accept_expected_values(values):
                for field, value in values.items():
                    setattr(self, field, value)
                observed = tuple(values)
        else:
            blank_screen = (
                bool(generated.body.payload.is_enabled)
                if getattr(generated.body.setting, "name", None) == "blank_screen"
                else None
            )
            if blank_screen is not None:
                payload = generated.body.payload
                values = (
                    {
                        "blank_screen": blank_screen,
                        "blank_screen_duration_seconds": int(payload.duration_seconds),
                    }
                    if self.profile.blank_screen_representation == "hdmi"
                    else {
                        "blank_screen": blank_screen,
                        "blank_screen_detection": int(payload.detection),
                        "blank_screen_low_brightness_duration_seconds": int(payload.low_brightness_duration_seconds),
                        "blank_screen_same_tone_duration_seconds": int(payload.same_tone_duration_seconds),
                    }
                )
                # A filtered reply is not fresh state, but still invalidates recovery's write guard.
                self._blank_screen_notification_revision += 1
                policy_accepted = False
                # Legacy toggle writes retain live policy, even when the
                # enable echo is stale. Full policy writes remain atomic.
                if self.profile.status_grammar_has("blank_screen_legacy_echo") and not any(
                    field in self._expected_state for field in values if field != "blank_screen"
                ):
                    for field, setting_value in values.items():
                        if field != "blank_screen":
                            setattr(self, field, setting_value)
                    policy_accepted = True
                if self._accept_expected_values(values):
                    for field, setting_value in values.items():
                        setattr(self, field, setting_value)
                    observed = tuple(values)
                    policy_accepted = True
                if policy_accepted:
                    self._blank_screen_policy_revision = self._blank_screen_notification_revision
        if getattr(generated.body.setting, "name", None) == "black_border" and self.profile.supports_black_border:
            border = bool(
                getattr(
                    generated.body.payload,
                    "is_enabled",
                    getattr(generated.body.payload, "value", 0),
                )
            )
            if self._accept_expected("black_border", border):
                self.black_border = border
                observed = ("black_border",)
        return observed

    def _apply_physical_ic_count(self, generated: Any) -> None:
        """Adopt a reported physical IC count, resizing segment state and seeding music defaults."""
        count = parse_physical_ic_count(generated)
        if count is None:
            raise ValueError("Physical IC count is unavailable")
        updated = profile_with_physical_ic_count(
            self.profile,
            count,
            segment_count_ceiling=get_profile(self.model).segment_count_capacity
            or get_profile(self.model).segment_count,
        )
        if (
            self._pre_mode_profile is not None
            and self._pre_mode_profile.physical_ic_count is not None
            and self._pre_mode_profile.physical_ic_count != count
        ):
            self._discard_static_baseline()
        self._observed_physical_ic_count = count
        if self._client is not None and self._client.is_connected:
            self._physical_ic_count_confirmed = True
        if self.profile.configured_string_counts and self.profile.configured_string_ic_count:
            divisor = self.profile.configured_string_ic_count
            strings = count // divisor if count % divisor == 0 else None
            self.configured_strings = strings if strings in self.profile.configured_string_counts else None
        if updated != self.profile:
            topology_changed = updated.segment_count != self.profile.segment_count
            self.profile = updated
            if topology_changed:
                self._advance_profile_generation()
                self._segment_query_generation = None
                self._expected_state.clear()
                self.segment_colors = [(255, 255, 255)] * updated.segment_count
                self.segment_brightness = [100] * updated.segment_count
                self.segment_state_source = "initial"
                self.segment_state_observed_at = None
                self.segment_brightness_readable = False
                self._segment_groups_observed.clear()
                self._segment_query_colors = self._segment_query_brightness = None
        for variant in self.profile.music_variants:
            for spec in music_body_params_for_mode(variant.mode_code, self.profile):
                if spec.key not in self._initialized_music_parameters:
                    setattr(self, spec.key, spec.default)
                    self._initialized_music_parameters.add(spec.key)
        if self._pre_mode_needs_qualification:
            self._static_history_profile_current()

    def _handle_low_blue_light_notification(self, frame: bytes) -> bool:
        authority = self._notification_authority_profile()
        if not authority.setting_grammar_has("low_blue_light"):
            return False
        low_blue_light = parse_low_blue_light_setting(frame, authority)
        if low_blue_light.parsed is not None:
            if not authority.supports_low_blue_light or not self.identity_fields_confirmed(frozenset({"fw_version"})):
                self._record_packet(
                    "rx", frame, outcome="rejected", reason="unauthorised_setting", parser=low_blue_light.parser
                )
                return True
            self.low_blue_light = low_blue_light_state(low_blue_light.parsed)
            self._mark_received(StatusDomain.LOW_BLUE_LIGHT, "low_blue_light")
            self._reply_gate.observe(frame)
            self._record_packet(
                "rx", frame, outcome="parsed", reason="native_setting_status", parser=low_blue_light.parser
            )
            self.async_set_updated_data(self.data or {})
            return True
        return False

    def _handle_zone_notification(self, frame: bytes) -> bool:
        authority = self._notification_authority_profile()
        parse_profile = (
            get_profile(self.model)
            if not authority.boolean_controls and get_profile(self.model).boolean_controls
            else authority
        )
        zone_result = parse_zone_notification(frame, parse_profile)
        if zone_result.parsed is not None:
            status = zone_result.parsed
            self._reply_gate.observe(frame)
            zone_values: dict[str, bool] = {
                name: bool(getattr(status, name))
                for name in NATIVE_ZONE_CONTROLS
                if name in parse_profile.boolean_controls
                and hasattr(status, name)
                and self._accept_expected(f"boolean_{name}", bool(getattr(status, name)))
            }
            self.boolean_control_state.update(zone_values)
            self._mark_received(StatusDomain.OTHER, *(f"boolean_{name}" for name in zone_values))
            if authority.can_read(ReadDomain.POWER) and self._accept_expected("is_on", bool(status.is_on)):
                self.is_on = bool(status.is_on)
                self._mark_received(StatusDomain.POWER, "is_on")
            self._record_packet("rx", frame, outcome="parsed", reason="native_zone_status", parser=zone_result.parser)
            self.async_set_updated_data(self.data or {})
            return True
        return False

    def _apply_source_info(self, generated: Any, authority: Any) -> tuple[str, ...]:
        body = generated.body
        native_values = source_readback(body.operation)
        flags = {name: bool(getattr(body, name)) for name in authority.boolean_controls}
        self.boolean_control_state.update(flags)
        observed = [f"boolean_{name}" for name in flags]
        if self._accept_expected_values(native_values):
            for field, value in native_values.items():
                setattr(self, field, value)
            observed.extend(native_values)
        if authority.can_read(ReadDomain.POWER) and self._accept_expected("is_on", bool(body.master_enabled)):
            self.is_on = bool(body.master_enabled)
            observed.append("is_on")
        return tuple(observed)

    def _notify_callback(self, _sender: Any, data: bytearray) -> None:
        frame = bytes(data)
        if self._encryption is not None:
            decoded_frame = self._encryption.decode(frame)
            if decoded_frame is None:
                return
            frame = decoded_frame
        self._last_rx_monotonic = time.monotonic()
        from .projector_runtime import handle_reply

        if handle_reply(self._as_coordinator, frame) or self._handle_bulk_notification(frame):
            return
        if self._handle_low_blue_light_notification(frame) or self._handle_zone_notification(frame):
            return
        if self._handle_dreamview_notification(frame):
            self._reply_gate.observe(frame)
            self._record_packet(
                "rx", frame, outcome="parsed", reason="dreamview_status_parsed", parser=dreamview_parser(self.profile)
            )
            return
        ack = parse_command_ack_result(frame, self.model, profile=self.profile)
        if ack.parsed is not None:
            self._reply_gate.observe(frame)
            self._deliver_command_ack(ack)
            self._record_packet("rx", frame, outcome="parsed", reason="command_ack_parsed", parser=ack.parser)
            return
        if frame[:1] == _COMMAND_ECHO_PREFIX:
            command = parse_command_result(frame, self.model, profile=self.profile)
            if command.parsed is not None:
                self._reply_gate.observe(frame)
            reason = "command_echo_parsed"
            outcome = "parsed" if command.parsed is not None else "rejected"
            if command.rejection is not None:
                reason = command.rejection.value
            self._record_packet(
                "rx",
                frame,
                outcome=outcome,
                reason=reason,
                parser=command.parser,
            )
            _LOGGER.debug(
                "rx %s command response parser=%s outcome=%s raw=%s",
                self.model,
                command.parser,
                outcome,
                "" if self._dreamview_private_write else frame.hex(),
            )
            return
        profile = self._notification_authority_profile()
        result = decode_status_frame_result(frame, self.model, profile=profile)
        decoded = result.parsed
        if decoded is not None and decoded.domain is ReadDomain.SEGMENTS:
            segment_authority = self._authorization_profile()
            if (
                not self._segment_layout_confirmed()
                or not segment_authority.can_read(ReadDomain.SEGMENTS)
                or segment_authority.status_grammar != self.profile.status_grammar
                or segment_authority.segment_group_size != self.profile.segment_group_size
                or segment_authority.segment_count != self.profile.segment_count
                or segment_authority.status_query_transform is not self.profile.status_query_transform
            ):
                self._record_packet(
                    "rx",
                    frame,
                    outcome="rejected",
                    reason="identity_not_ready",
                    parser=result.parser,
                )
                return
        if decoded is not None and decoded.domain is ReadDomain.SEGMENTS:
            profile = self._notification_authority_profile()
            if profile.can_read(ReadDomain.SEGMENTS) and profile.status_grammar != self.profile.status_grammar:
                result = decode_status_frame_result(frame, self.model, profile=profile)
                decoded = result.parsed
                if decoded is not None and decoded.domain is not ReadDomain.SEGMENTS:
                    decoded = None
        if decoded is None:
            reason = result.rejection.value if result.rejection is not None else "schema_rejected"
            self._record_packet(
                "rx",
                frame,
                outcome="rejected",
                reason=reason,
                parser=result.parser,
                domain=frame[1] if len(frame) > 1 and frame[0] == _STATUS_PREFIX else None,
            )
            _LOGGER.debug(
                "Rejected %s status frame parser=%s reason=%s raw=%s",
                self.model,
                result.parser,
                reason,
                "" if self._dreamview_private_write else frame.hex(),
            )
            return
        if (
            decoded.domain is ReadDomain.CONFIGURED_STRINGS
            and self._notification_token is not None
            and self._configured_strings_ambiguous_token is self._notification_token
        ):
            self._record_packet(
                "rx",
                frame,
                outcome="rejected",
                reason="geometry_reply_quarantined",
                parser=result.parser,
                domain=decoded.raw_domain,
            )
            return
        if not status_is_authorized(decoded, profile):
            self._record_packet(
                "rx",
                frame,
                outcome="rejected",
                reason="unsupported_domain",
                parser=result.parser,
                domain=decoded.raw_domain,
            )
            return
        self._handle_decoded_status(frame, decoded, result.parser, profile)

    def _record_parsed_status(self, frame: bytes, decoded: ParsedStatusEnvelope, parser: str | None) -> None:
        self._record_packet(
            "rx",
            frame,
            outcome="parsed",
            reason="status_parsed",
            parser=parser,
            domain=decoded.raw_domain,
        )
        _LOGGER.debug(
            "rx %s domain=0x%02x payload=%s",
            self.model,
            decoded.raw_domain,
            "" if self._dreamview_private_write else decoded.payload.hex(),
        )

    def _handle_decoded_status(
        self, frame: bytes, decoded: ParsedStatusEnvelope, parser: str | None, authority: Any
    ) -> None:
        domain, generated = decoded.domain, decoded.generated
        try:
            observed: tuple[str, ...] = ()
            domain_name = getattr(generated.domain, "name", None)
            video_device_info = parse_video_device_info_status(generated, self.model, profile=authority)
            if (
                authority.boolean_controls
                and domain_name != "source_info"
                and not (video_device_info and video_device_info.is_device_info)
            ):
                boolean_values = parse_boolean_control(generated, self.model, profile=authority)
                boolean_expectations = {f"boolean_{key}": value for key, value in boolean_values.items()}
                if not self._accept_expected_values(boolean_expectations):
                    self._reply_gate.observe(frame)
                    self._record_parsed_status(frame, decoded, parser)
                    return
                if authority.setting_grammar_has("paired_bar_settings") and boolean_values:
                    self.bar_enable_mask = int(generated.body.mask)
                self.boolean_control_state.update(boolean_values)
                observed = tuple(boolean_expectations)
            if authority.status_grammar_has("gradient_status") and domain is not StatusDomain.COLOUR_MODE:
                values = parse_native_camera_control(generated, profile=authority)
                if "gradient" in values:
                    # AA05 is a display observation, not confirmation of an A3 register write.
                    values["gradient_register"] = values["gradient"]
                for field, value in values.items():
                    setattr(self, field, value)
                observed = tuple(values)
            if domain_name == "source_info":
                observed += self._apply_source_info(generated, authority)
            elif domain_name == "power_on_behaviour":
                value = getattr(generated.body.state, "name", None)
                if (hasattr(generated.body, "availability") and not generated.body.availability) or value is None:
                    raise ValueError("Power-on behaviour is unavailable or unknown")
                self.power_on_behaviour = value
                observed = ("power_on_behaviour",)
                if hasattr(generated.body, "open_flag"):
                    self.power_on_open_flag = int(generated.body.open_flag)
                    observed += ("power_on_open_flag",)
            elif getattr(generated, "is_device_info", False):
                flags = generated.body.detail.flags
                if authority.can_read(ReadDomain.POWER) and self._accept_expected("is_on", bool(flags.master_enabled)):
                    self.is_on = bool(flags.master_enabled)
                    observed += ("is_on",)
                self._reply_gate.observe(frame)
                self._mark_received(StatusDomain.OTHER, *observed)
                self._record_parsed_status(frame, decoded, parser)
                self.async_set_updated_data(self.data or {})
                return
            elif domain is StatusDomain.CONFIGURED_STRINGS:
                self._apply_configured_strings(int(generated.body.count))
                observed = ("configured_strings",)
            elif domain is StatusDomain.POWER:
                value = (
                    bool(generated.values["is_on"])
                    if isinstance(generated, ParsedProtocolStatus)
                    else bool(generated.body.is_on)
                )
                if self._accept_expected("is_on", value):
                    self.is_on = value
                    observed += ("is_on",)
                if authority.setting_grammar_has("projector_audio") and hasattr(generated.body, "sound_code"):
                    sound, volume = int(generated.body.sound_code), int(generated.body.volume)
                    self.local_sound = sound if 1 <= sound <= len(authority.local_sound_options) else None
                    bounds = authority.local_volume_range
                    self.local_volume = volume if bounds is not None and bounds[0] <= volume <= bounds[1] else None
                    self.local_sound_playing = bool(generated.body.sound_playing)
                    observed += ("local_sound", "local_volume", "local_sound_playing")
            elif domain is StatusDomain.BRIGHTNESS:
                if not authority.can_read(ReadDomain.BRIGHTNESS):
                    self._record_parsed_status(frame, decoded, parser)
                    return
                brightness_value = (
                    int(generated.values["brightness_pct"])
                    if isinstance(generated, ParsedProtocolStatus)
                    else int(generated.body.percent)
                    if authority.status_grammar in PERCENT_BRIGHTNESS_STATUS_GRAMMARS
                    or authority.status_grammar_has("percent_brightness")
                    else int(generated.body.register)
                    if hasattr(generated.body, "register")
                    else int(generated.body.brightness_pct)
                )
                if authority.brightness_wire_range is not None:
                    brightness_value = decode_wire_brightness(brightness_value, authority.brightness_wire_range)
                if not 0 <= brightness_value <= 100:
                    raise ValueError("brightness outside percentage range")
                if self._accept_expected("brightness_pct", brightness_value):
                    self.brightness_pct = brightness_value
                    observed = ("brightness_pct",)
            elif domain in {StatusDomain.COLOUR_MODE, StatusDomain.MODE}:
                if not authority.supports_color_mode_readback:
                    self._record_parsed_status(frame, decoded, parser)
                    return
                observed = self._apply_color_mode_payload(parse_color_mode(generated, self.model, profile=authority))
            elif domain is StatusDomain.DISPLAY_SETTING:
                observed = self._apply_display_setting(generated, observed)
            elif domain is StatusDomain.RELATIVE_BRIGHTNESS:
                zones = authority.video_brightness_zones
                if generated.body.edge_count != len(zones):
                    raise ValueError("relative-brightness topology mismatch")
                edges = tuple(int(getattr(generated.body, f"{zone}_percent")) for zone in zones)
                if any(not 0 <= value <= 100 for value in edges):
                    raise ValueError("relative-brightness edge is outside percentage bounds")
                aggregate = edges[0] if len(set(edges)) == 1 else None
                edge_values: dict[str, Any] = {
                    "relative_brightness": aggregate,
                    **{f"relative_brightness_{zone}": value for zone, value in zip(zones, edges, strict=True)},
                }
                inline = video_parameters_from_brightness(authority.video_grammar, edges)
                if inline is not None:
                    edge_values["video_parameters"] = inline
                if self._accept_expected_values(edge_values):
                    for field, value in edge_values.items():
                        setattr(self, field, value)
                    observed = tuple(edge_values)
            elif domain is StatusDomain.SEGMENTS:
                if not authority.supports_segments:
                    self._record_parsed_status(frame, decoded, parser)
                    return
                observed = self._apply_segment_group(generated)
            elif domain is StatusDomain.FIRMWARE:
                version = (
                    generated.values["version"] if isinstance(generated, ParsedProtocolStatus) else generated.body.text
                )
                if self._observe_identity_field("fw_version", version):
                    observed = ("fw_version",)
            elif domain is StatusDomain.PACT:
                if not self._observe_pact(int(generated.body.pact_type), int(generated.body.pact_code)):
                    return
                observed = ("pact",)
            elif domain is StatusDomain.HARDWARE:
                version = (
                    video_device_info.hardware_version
                    if video_device_info is not None
                    else generated.values["version"]
                    if isinstance(generated, ParsedProtocolStatus)
                    else getattr(getattr(generated.body, "detail", None), "text", getattr(generated.body, "text", None))
                )
                if version is not None and self._observe_identity_field("hw_version", version):
                    observed = observed + ("hw_version",)
                if video_device_info and video_device_info.is_device_info and video_device_info.values:
                    values = {
                        **video_device_info.values,
                        **{
                            f"boolean_{control}": enabled
                            for control, enabled in video_device_info.boolean_values.items()
                        },
                    }
                    if not self._accept_expected_values(values):
                        self._reply_gate.observe(frame)
                        self._record_parsed_status(frame, decoded, parser)
                        return
                    self.boolean_control_state.update(video_device_info.boolean_values)
                    for field, value in video_device_info.values.items():
                        setattr(self, field, value)
                    observed += tuple(values)
            elif domain is StatusDomain.SUBORDINATE_20:
                if self._observe_identity_field("subordinate_20_version", generated.body.text or None):
                    observed = ("subordinate_20_version",)
            elif domain is StatusDomain.SUBORDINATE_21:
                if self._observe_identity_field("subordinate_21_version", generated.body.text or None):
                    observed = ("subordinate_21_version",)
            elif domain in _OPTIONAL_CONTROL_DOMAINS:
                control_values = installation_control_status(decoded, authority)
                if not control_values:
                    self._record_parsed_status(frame, decoded, parser)
                    return
                for field, control_value in control_values.items():
                    setattr(self, field, control_value)
                observed = tuple(control_values)
            elif domain is StatusDomain.PHYSICAL_IC_COUNT:
                self._apply_physical_ic_count(generated)
                observed = ("physical_ic_count",)
            self._reply_gate.observe(frame)
            self._mark_received(domain, *observed)
            self._record_parsed_status(frame, decoded, parser)
            self.async_set_updated_data(self.data or {})
        except IndexError, ValueError:
            self._record_packet(
                "rx",
                frame,
                outcome="rejected",
                reason="semantic_rejected",
                parser=parser,
                domain=decoded.raw_domain,
            )
            _LOGGER.debug(
                "Rejected %s status frame parser=%s reason=semantic_rejected raw=%s",
                self.model,
                parser,
                "" if self._dreamview_private_write else frame.hex(),
            )
