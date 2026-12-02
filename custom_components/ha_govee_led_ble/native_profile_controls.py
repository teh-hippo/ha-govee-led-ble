"""Coordinator-native writers for music and video profile settings."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol

from .const import ModelProfile, ReadDomain, VideoRevisionPolicy
from .control_arbiter import ControlIntent, async_control_intent
from .coordinator_control import async_send_guarded_command
from .coordinator_refresh import (
    BlankScreenPolicy,
    RefreshRequest,
    blank_screen_policy_expectations,
    blank_screen_policy_fields,
    blank_screen_policy_from_state,
)
from .coordinator_status import ParsedMode
from .generated_protocol_adapter import (
    build_black_border,
    build_blank_screen,
    build_hdmi_box_light,
    build_hdmi_input,
    build_hdr_contrast,
    build_power,
    build_relative_brightness,
    build_video_color_calibration,
    build_video_mode,
    build_video_saturation,
    build_video_sensitivity,
    build_white_balance,
    build_whole_relative_brightness,
    require_profile_packet,
    video_parameter_read_domain,
    video_parameters_from_brightness,
)
from .video_applicability import (
    VideoSaturationRoute,
    require_video_controls,
    require_video_mode,
    video_control_states,
    video_identity_fields,
    video_mode_controls,
    video_saturation_route,
)


class PreparedVideoMode(Protocol):
    @property
    def mode_packet(self) -> bytes: ...

    @property
    def mode_values(self) -> dict[str, Any]: ...

    @property
    def mode_controls(self) -> frozenset[str]: ...

    @property
    def mode_guard(self) -> Callable[[], None]: ...

    @property
    def saturation_packet(self) -> bytes | None: ...


@dataclass(frozen=True, slots=True)
class PreparedVideoModeState:
    mode_packet: bytes
    mode_values: dict[str, Any]
    mode_controls: frozenset[str]
    mode_guard: Callable[[], None]
    saturation_packet: bytes | None


if TYPE_CHECKING:
    from .coordinator import GoveeBLECoordinator


class ProfileWriter(Protocol):
    """Run all guards before installing state and expectations at the physical boundary."""

    def __call__(
        self,
        packet: bytes,
        *,
        write_guard: Callable[[], None] | None = None,
        state_values: Mapping[str, Any] | None = None,
        expected_values: Mapping[str, Any] | None = None,
        on_write: Callable[[], None] | None = None,
        arm_packet_expectations: bool = True,
    ) -> Awaitable[None]: ...


@dataclass(frozen=True, slots=True)
class ResidentVideoSelection:
    """A selector-only request that may resume independently observed native video."""

    mode: str
    requested_values: Mapping[str, Any]

    async def async_resume_guard(self, coordinator: GoveeBLECoordinator) -> Callable[[], None] | None:
        if coordinator._control_arbiter.current_task_intent is not ControlIntent.USER:
            raise RuntimeError("Resident video qualification requires owned user control")
        profile = coordinator.profile
        if (
            coordinator._pre_mode_snapshot is not None
            or coordinator._incomplete_static_exit is not None
            or not profile.supports_color_mode_readback
            or profile.video_embeds_relative_brightness
            or profile.default_video_parameters
            or coordinator.video_parameters is not None
        ):
            return None
        saturation_route = await async_require_video_saturation_route(coordinator)
        if saturation_route is VideoSaturationRoute.REGISTER and "saturation" in self.requested_values:
            return None
        controls = video_mode_controls(profile)
        require_video_controls(profile, coordinator, controls)
        client, token = coordinator._client, coordinator._notification_token
        generation = coordinator._profile_generation
        foreground = coordinator._control_arbiter.foreground_generation
        fields = (
            "color_mode",
            "video_mode",
            *(
                "video_mode_saturation_byte"
                if field == "saturation" and saturation_route is VideoSaturationRoute.REGISTER
                else f"video_{field}"
                for field, supported in (
                    ("full_screen", profile.supports_video_capture_region),
                    ("saturation", profile.supports_video_saturation),
                    ("sound_effects", profile.supports_video_sound_effects),
                    ("sound_effects_softness", profile.supports_video_sound_effects),
                )
                if supported
            ),
        )
        baselines = {field: coordinator._field_revisions.get(field, 0) for field in fields}
        if await coordinator.refresh_state(
            RefreshRequest(
                refresh_all=True,
                query_native_settings=False,
                query_segments=False,
                required_domains=profile.read_domains & {ReadDomain.COLOUR_MODE, ReadDomain.MODE},
            )
        ) is not True or any(
            coordinator._field_revisions.get(field, 0) <= revision for field, revision in baselines.items()
        ):
            return None
        _, values, controls, retained_guard, _ = prepare_video_mode(
            coordinator, mode=self.mode, requested_values=self.requested_values
        )
        expected = {
            "color_mode": ParsedMode.VIDEO,
            "video_mode": self.mode,
            **{
                (
                    "video_mode_saturation_byte"
                    if field == "saturation" and saturation_route is VideoSaturationRoute.REGISTER
                    else f"video_{field}"
                ): value
                for field, value in values.items()
                if (
                    "video_mode_saturation_byte"
                    if field == "saturation" and saturation_route is VideoSaturationRoute.REGISTER
                    else f"video_{field}"
                )
                in fields
            },
        }
        selector_revision = coordinator._selector_revision
        mode_generation = coordinator._mode_write_generation

        def check() -> None:
            retained_guard()
            if (
                token is None
                or coordinator._notification_token is not token
                or coordinator._client is not client
                or coordinator._profile_generation != generation
                or coordinator.profile != profile
                or coordinator._control_arbiter.foreground_generation != foreground
                or coordinator._selector_revision != selector_revision
                or coordinator._mode_write_generation != mode_generation
                or coordinator._observed_color_mode is not ParsedMode.VIDEO
                or coordinator._pre_mode_snapshot is not None
                or coordinator._incomplete_static_exit is not None
                or coordinator.video_parameters is not None
                or any(not coordinator.source_field_fresh(field) for field in fields)
                or any(getattr(coordinator, field) != value for field, value in expected.items())
            ):
                raise ValueError("Resident video evidence changed; refresh and retry")

        try:
            check()
        except ValueError:
            return None
        return check


async def async_require_video_controls(
    coordinator: GoveeBLECoordinator,
    controls: Iterable[str],
    *,
    intent: ControlIntent = ControlIntent.USER,
) -> None:
    """Evaluate identity after an in-flight reconnect relinquishes control."""
    requested = frozenset(controls)
    current_intent = coordinator._control_arbiter.current_task_intent
    async with async_control_intent(coordinator, intent if current_intent is None else current_intent):
        profile = coordinator.profile
        identity_fields = video_identity_fields(
            profile, None if profile.video_revision_policy is VideoRevisionPolicy.QUALIFIED_CAMERA else requested
        )
        if identity_fields and not coordinator.identity_fields_confirmed(identity_fields):
            async with coordinator._lock:
                client = await coordinator._ensure_connected()
                if "saturation" in requested and profile.supports_video_saturation_register:
                    await coordinator._async_require_identity(client, identity_fields)
        require_video_controls(coordinator.profile, coordinator, requested)


async def async_require_video_saturation_route(
    coordinator: GoveeBLECoordinator,
) -> VideoSaturationRoute:
    route = video_saturation_route(coordinator.profile, coordinator)
    if route is VideoSaturationRoute.UNKNOWN:
        await async_require_video_controls(coordinator, ("saturation",))
        route = video_saturation_route(coordinator.profile, coordinator)
    if route is VideoSaturationRoute.UNKNOWN:
        raise ValueError("video saturation identity is not confirmed on the current BLE connection")
    return route


def _observed_on_subscription(coordinator: GoveeBLECoordinator, field: str) -> bool:
    started = coordinator._notify_started_monotonic
    received = coordinator._field_received_at.get(field)
    return received is not None and (started is None or received >= started)


def confirmed_non_video_entry(coordinator: GoveeBLECoordinator) -> bool:
    return (
        coordinator.profile.video_mode_saturation_entry_byte is not None
        and coordinator._observed_color_mode in (ParsedMode.COLOUR, ParsedMode.SCENE, ParsedMode.DIY, ParsedMode.MUSIC)
        and _observed_on_subscription(coordinator, "color_mode")
    )


def _current_inline_saturation(coordinator: GoveeBLECoordinator) -> int | None:
    value = coordinator.video_mode_saturation_byte
    if value is None or not _observed_on_subscription(coordinator, "video_mode_saturation_byte"):
        return None
    return value


def _resolve_retained_inline_saturation(coordinator: GoveeBLECoordinator) -> int | None:
    current = _current_inline_saturation(coordinator)
    if current is not None:
        return current
    if confirmed_non_video_entry(coordinator):
        return coordinator.profile.video_mode_saturation_entry_byte
    return None


def inline_video_restore_controls(profile: ModelProfile, coordinator: GoveeBLECoordinator) -> frozenset[str]:
    controls: set[str] = set()
    if profile.supports_video_capture_region:
        controls.add("capture_region")
    if profile.supports_video_sound_effects:
        controls.add("sound_effects")
    if profile.video_embeds_relative_brightness:
        controls.add("inline_relative_brightness")
    if profile.supports_video_saturation and video_saturation_route(profile, coordinator) is VideoSaturationRoute.MODE:
        controls.add("saturation")
    return frozenset(controls)


async def async_prepare_video_rollback_state(coordinator: GoveeBLECoordinator) -> None:
    """Confirm the saturation route and fresh inline Video fields before leaving Video mode."""
    profile = coordinator.profile
    if (
        profile.supports_video_saturation_register
        and video_saturation_route(profile, coordinator) is VideoSaturationRoute.UNKNOWN
    ):
        await async_require_video_saturation_route(coordinator)
    route = video_saturation_route(profile, coordinator)
    inline_fields = tuple(
        "video_mode_saturation_byte"
        if field == "saturation" and route is VideoSaturationRoute.REGISTER
        else f"video_{field}"
        for field, supported in (
            ("full_screen", profile.supports_video_capture_region),
            ("saturation", profile.supports_video_saturation),
            ("sound_effects", profile.supports_video_sound_effects),
            ("sound_effects_softness", profile.supports_video_sound_effects),
        )
        if supported
    )
    if inline_fields and any(not _observed_on_subscription(coordinator, field) for field in inline_fields):
        baselines = {field: coordinator._field_revisions.get(field, 0) for field in inline_fields}
        refreshed = await coordinator.refresh_state(
            RefreshRequest(
                refresh_all=True,
                query_native_settings=False,
                query_segments=False,
                required_domains=profile.read_domains & {ReadDomain.COLOUR_MODE, ReadDomain.MODE},
            )
        )
        if refreshed is not True or (
            coordinator.color_mode is ParsedMode.VIDEO
            and any(coordinator._field_revisions.get(field, 0) <= baseline for field, baseline in baselines.items())
        ):
            raise ValueError("Inline video settings could not be confirmed before leaving Video mode")


def prepare_video_mode(
    coordinator: GoveeBLECoordinator,
    *,
    mode: str,
    requested_values: Mapping[str, Any],
    parameters: Mapping[str, Any] | None = None,
    relative_brightness: tuple[int, ...] | None = None,
    inline_saturation_byte: int | None = None,
) -> tuple[bytes, dict[str, Any], frozenset[str], Callable[[], None], bytes | None]:
    """Compile the complete mode before any control side effect, then guard retention."""
    require_video_mode(coordinator.profile, coordinator)
    requested_values = dict(requested_values)
    parameters = dict(parameters) if parameters is not None else None
    if requested_values.keys() - {"full_screen", "saturation", "sound_effects", "sound_effects_softness"}:
        raise ValueError("unknown video setting")
    controls = frozenset(
        "capture_region" if field == "full_screen" else "sound_effects" if field == "sound_effects_softness" else field
        for field in requested_values
    )
    if "saturation" in requested_values:
        controls |= {"saturation"}
    route = video_saturation_route(coordinator.profile, coordinator)
    if route is VideoSaturationRoute.UNKNOWN:
        raise ValueError("video saturation identity is not confirmed on the current BLE connection")
    retained = {
        field: getattr(coordinator, f"video_{field}")
        for field, supported in (
            ("full_screen", coordinator.profile.supports_video_capture_region),
            ("saturation", coordinator.profile.supports_video_saturation),
            ("sound_effects", coordinator.profile.supports_video_sound_effects),
            ("sound_effects_softness", coordinator.profile.supports_video_sound_effects),
        )
        if field not in requested_values and supported and (field != "saturation" or route is VideoSaturationRoute.MODE)
    }
    if coordinator.profile.supports_video_saturation and route is VideoSaturationRoute.REGISTER:
        if inline_saturation_byte is None:
            retained["saturation"] = _resolve_retained_inline_saturation(coordinator)
        controls |= {"saturation"}
    control_by_field = {
        "full_screen": "capture_region",
        "saturation": "saturation",
        "sound_effects": "sound_effects",
        "sound_effects_softness": "sound_effects",
    }
    controls |= frozenset(control_by_field[field] for field in retained)
    profile = coordinator.profile
    if relative_brightness is not None:
        inline = video_parameters_from_brightness(profile.video_grammar, relative_brightness)
        if inline is not None:
            controls |= {
                "inline_relative_brightness" if profile.video_embeds_relative_brightness else "relative_brightness"
            }
            parameters = dict(parameters or {}) | inline
    observed_parameters = getattr(coordinator, "video_parameters", None)
    retained_parameters = dict(
        observed_parameters
        if observed_parameters is not None
        else (profile.default_video_parameters if parameters is None else None) or {}
    )
    resolved_parameters = retained_parameters | dict(parameters or {})
    client = getattr(coordinator, "_client", None)
    token = getattr(coordinator, "_notification_token", None)

    def check_retained() -> None:
        require_video_mode(coordinator.profile, coordinator)
        require_video_controls(coordinator.profile, coordinator, controls)
        if video_saturation_route(coordinator.profile, coordinator) is not route:
            raise ValueError("Video saturation route changed before write; refresh and retry")
        if coordinator.profile != profile:
            raise ValueError("Video profile changed before write; refresh and retry")
        if (
            getattr(coordinator, "_client", None) is not client
            or getattr(coordinator, "_notification_token", None) is not token
        ):
            raise ValueError("Video connection changed before write; refresh and retry")
        coordinator.profile.validate_video_saturation(values["saturation"])
        for field, value in retained.items():
            if field == "saturation" and route is VideoSaturationRoute.REGISTER:
                current_inline = _resolve_retained_inline_saturation(coordinator)
                if current_inline is None or current_inline != value:
                    raise ValueError("Retained video settings changed before write; refresh and retry")
            elif getattr(coordinator, f"video_{field}") != value:
                raise ValueError("Retained video settings changed before write; refresh and retry")
        current_observed = getattr(coordinator, "video_parameters", None)
        current_parameters = dict(
            current_observed
            if current_observed is not None
            else (coordinator.profile.default_video_parameters if parameters is None else None) or {}
        )
        if current_parameters | dict(parameters or {}) != resolved_parameters:
            raise ValueError("Retained video values changed before write; refresh and retry")

    values = {
        field: requested_values.get(field, getattr(coordinator, f"video_{field}"))
        for field in ("full_screen", "sound_effects", "sound_effects_softness")
    }
    values["saturation"] = (
        inline_saturation_byte
        if route is VideoSaturationRoute.REGISTER and inline_saturation_byte is not None
        else retained["saturation"]
        if route is VideoSaturationRoute.REGISTER
        else requested_values.get("saturation", coordinator.video_saturation)
    )
    values["sound_effects"] = values["sound_effects"] and coordinator.profile.supports_video_sound_effects
    coordinator.profile.validate_video_saturation(values["saturation"])
    packet = build_video_mode(
        mode,
        values["full_screen"],
        values["saturation"],
        values["sound_effects"],
        values["sound_effects_softness"],
        coordinator.model,
        values=resolved_parameters,
        profile=profile,
    )
    require_profile_packet(packet, profile)
    saturation_packet = (
        build_video_saturation(
            requested_values["saturation"],
            coordinator.model,
            profile=profile,
        )
        if route is VideoSaturationRoute.REGISTER and "saturation" in requested_values
        else None
    )
    if saturation_packet is not None:
        require_profile_packet(saturation_packet, profile)
    require_video_controls(profile, coordinator, controls)
    if resolved_parameters:
        values["parameters"] = resolved_parameters
    return packet, values, controls, check_retained, saturation_packet


async def async_prepare_video_mode(
    coordinator: GoveeBLECoordinator,
    *,
    mode: str,
    requested_values: Mapping[str, Any],
    parameters: Mapping[str, Any] | None = None,
    relative_brightness: tuple[int, ...] | None = None,
    require_current_retained: bool = False,
    inline_saturation_byte: int | None = None,
) -> tuple[bytes, dict[str, Any], frozenset[str], Callable[[], None], bytes | None]:
    """Recover independently readable inline settings before compiling the first write."""
    if "saturation" in requested_values:
        coordinator.profile.validate_video_saturation(requested_values["saturation"])
    route = await async_require_video_saturation_route(coordinator)
    if (
        coordinator.profile.supports_video_saturation
        and "saturation" not in requested_values
        and route is VideoSaturationRoute.MODE
    ):
        coordinator.profile.validate_video_saturation(coordinator.video_saturation)
    controls = video_mode_controls(coordinator.profile)
    if coordinator.profile.supports_video_saturation:
        controls |= {"saturation"}
    if relative_brightness is not None:
        controls |= {
            "inline_relative_brightness"
            if coordinator.profile.video_embeds_relative_brightness
            else "relative_brightness"
        }
    await async_require_video_controls(coordinator, controls)
    client = coordinator._client
    if client is None or not client.is_connected:
        current_intent = coordinator._control_arbiter.current_task_intent
        async with async_control_intent(coordinator, current_intent or ControlIntent.USER):
            async with coordinator._lock:
                await coordinator._ensure_connected()
        require_video_controls(coordinator.profile, coordinator, controls)

    omitted = tuple(
        "video_mode_saturation_byte"
        if field == "saturation" and route is VideoSaturationRoute.REGISTER
        else f"video_{field}"
        for field, supported in (
            ("full_screen", coordinator.profile.supports_video_capture_region),
            ("saturation", coordinator.profile.supports_video_saturation),
            ("sound_effects", coordinator.profile.supports_video_sound_effects),
            ("sound_effects_softness", coordinator.profile.supports_video_sound_effects),
        )
        if supported
        and (
            field != "saturation"
            and field not in requested_values
            or field == "saturation"
            and (
                route is VideoSaturationRoute.REGISTER
                and inline_saturation_byte is None
                or route is not VideoSaturationRoute.REGISTER
                and field not in requested_values
            )
        )
    )
    freshness_fields = omitted
    if not require_current_retained and video_parameter_read_domain(coordinator.profile.video_grammar) is None:
        saturation_field = (
            "video_mode_saturation_byte" if route is VideoSaturationRoute.REGISTER else "video_saturation"
        )
        freshness_fields = (
            tuple(field for field in omitted if field == saturation_field)
            if coordinator.profile.supports_video_saturation_register
            else ()
        )
    if any(not _observed_on_subscription(coordinator, field) for field in freshness_fields):
        baselines = {field: coordinator._field_revisions.get(field, 0) for field in freshness_fields}
        if not await coordinator.refresh_state(
            RefreshRequest(
                refresh_all=True,
                query_native_settings=False,
                query_segments=False,
                required_domains=coordinator.profile.read_domains & {ReadDomain.COLOUR_MODE, ReadDomain.MODE},
            )
        ) or any(coordinator._field_revisions.get(field, 0) <= revision for field, revision in baselines.items()):
            missing = tuple(
                field for field, revision in baselines.items() if coordinator._field_revisions.get(field, 0) <= revision
            )
            entry_byte_covers_missing = (
                len(missing) == 1
                and missing[0] == "video_mode_saturation_byte"
                and confirmed_non_video_entry(coordinator)
            )
            if not entry_byte_covers_missing:
                raise ValueError("Cannot preserve omitted video settings; use a complete typed video profile")
    if (
        video_parameter_read_domain(coordinator.profile.video_grammar) is ReadDomain.RELATIVE_BRIGHTNESS
        and relative_brightness is None
        and parameters is None
        and (
            getattr(coordinator, "video_parameters", None) is None
            or not _observed_on_subscription(coordinator, "video_parameters")
        )
    ):
        if not await coordinator.async_read_video_setting("video_parameters"):
            raise ValueError("Cannot preserve video edge brightness without readback or a complete typed request")
    return prepare_video_mode(
        coordinator,
        mode=mode,
        requested_values=requested_values,
        parameters=parameters,
        relative_brightness=relative_brightness,
        inline_saturation_byte=inline_saturation_byte,
    )


async def apply_active_video_mode(
    coordinator: GoveeBLECoordinator,
    *,
    mode: str,
    requested_values: Mapping[str, Any],
    parameters: Mapping[str, Any] | None = None,
    relative_brightness: tuple[int, ...] | None = None,
    writer: ProfileWriter | None = None,
    verify: bool = True,
    on_write: Callable[[], None] | None = None,
    write_guard: Callable[[], None] | None = None,
    prepared: PreparedVideoMode | None = None,
) -> bool:
    from .coordinator_modes import ModeTransitionPurpose

    if mode not in ("movie", "game"):
        return False
    await async_require_video_controls(coordinator, video_mode_controls(coordinator.profile))
    if prepared is None:
        packet, values, controls, check_retained, saturation_packet = await async_prepare_video_mode(
            coordinator,
            mode=mode,
            requested_values=requested_values,
            parameters=parameters,
            relative_brightness=relative_brightness,
        )
    else:
        packet = prepared.mode_packet
        values = prepared.mode_values
        controls = prepared.mode_controls
        check_retained = prepared.mode_guard
        saturation_packet = prepared.saturation_packet
    state_values = {f"video_{field}": value for field, value in values.items()}
    route = video_saturation_route(coordinator.profile, coordinator)
    explicit_saturation = requested_values.get("saturation")
    if route is VideoSaturationRoute.REGISTER:
        state_values["video_mode_saturation_byte"] = state_values.pop("video_saturation")
    state_values.update(video_mode=mode, effect=None, music_mode="off", diy_code=None)
    observable = video_control_states(coordinator.profile, coordinator)
    request = RefreshRequest(
        on=True,
        video_mode=mode,
        video_full_screen=values["full_screen"] if observable["capture_region"] == "supported" else None,
        video_saturation=(
            values["saturation"]
            if route is VideoSaturationRoute.MODE and observable["saturation"] == "supported"
            else explicit_saturation
            if route is VideoSaturationRoute.REGISTER
            and explicit_saturation is not None
            and observable["saturation"] == "supported"
            else None
        ),
        video_sound_effects=values["sound_effects"] if observable["sound_effects"] == "supported" else None,
        video_sound_effects_softness=values["sound_effects_softness"]
        if observable["sound_effects"] == "supported"
        else None,
        video_parameters=values.get("parameters"),
    )
    intent = coordinator._control_arbiter.current_task_intent or ControlIntent.USER
    async with (
        async_control_intent(coordinator, intent),
        coordinator.async_mode_transition(purpose=ModeTransitionPurpose.SELECTION),
    ):

        def check_write() -> None:
            check_retained()
            if write_guard is not None:
                write_guard()

        for _ in range(2 if verify else 1):
            await async_require_video_controls(coordinator, controls)
            if not coordinator.is_on:
                await _send_video_setting(
                    coordinator,
                    build_power(True, coordinator.model),
                    controls,
                    writer=writer,
                    write_guard=check_write,
                    state_values={"is_on": True},
                )
            await _send_video_setting(
                coordinator,
                packet,
                controls,
                writer=writer,
                write_guard=check_write,
                state_values=state_values,
                on_write=on_write,
            )
            if explicit_saturation is not None and route is VideoSaturationRoute.REGISTER:
                if saturation_packet is None:
                    raise RuntimeError("Register saturation was not prepared before the video write")
                await _send_video_setting(
                    coordinator,
                    saturation_packet,
                    frozenset({"saturation"}),
                    writer=writer,
                    write_guard=check_write,
                    state_values={"video_saturation": explicit_saturation},
                    expected_values={"video_saturation": explicit_saturation} if verify else None,
                )
            if not verify:
                return True
            confirmed = await coordinator.refresh_state(request)
            if confirmed is True or (route is not VideoSaturationRoute.REGISTER and confirmed is not False):
                return True
    raise RuntimeError("Video-mode write was not confirmed by the device")


async def apply_video_saturation(
    coordinator: GoveeBLECoordinator,
    expected: int,
    *,
    writer: ProfileWriter | None = None,
    verify: bool = True,
) -> bool:
    await async_require_video_controls(coordinator, ("saturation",))
    if video_saturation_route(coordinator.profile, coordinator) is not VideoSaturationRoute.REGISTER:
        raise ValueError("Video saturation does not use an independent register on this device")
    packet = build_video_saturation(expected, coordinator.model, profile=coordinator.profile)
    fields = {"video_saturation": expected}
    for _ in range(2 if verify else 1):
        await _send_video_setting(
            coordinator,
            packet,
            frozenset({"saturation"}),
            writer=writer,
            state_values=fields,
            expected_values=fields if verify else None,
        )
        if not verify:
            return True
        if await coordinator.refresh_state(RefreshRequest(video_saturation=expected)) is True:
            return True
    raise RuntimeError("Video-saturation write was not confirmed by the device")


async def apply_whole_relative_brightness(
    coordinator: GoveeBLECoordinator,
    value: int,
    *,
    writer: ProfileWriter | None = None,
    verify: bool = True,
) -> bool:
    packet = build_whole_relative_brightness(value, coordinator.model, profile=coordinator.profile)
    await _send_video_setting(
        coordinator,
        packet,
        frozenset({"whole_relative_brightness"}),
        writer=writer,
        state_values={"whole_relative_brightness": value},
        expected_values={"whole_relative_brightness": value} if verify else None,
    )
    if not verify or (
        await coordinator.async_read_video_setting("whole_relative_brightness")
        and coordinator.whole_relative_brightness == value
    ):
        return True
    raise RuntimeError("Whole-video brightness was not confirmed by the device")


async def apply_video_sensitivity(
    coordinator: GoveeBLECoordinator,
    value: int,
    *,
    writer: ProfileWriter | None = None,
    verify: bool = True,
) -> bool:
    packet = build_video_sensitivity(value, coordinator.model, profile=coordinator.profile)
    for _ in range(2 if verify else 1):
        await _send_video_setting(
            coordinator,
            packet,
            frozenset({"video_sensitivity"}),
            writer=writer,
            state_values={"video_sensitivity": value},
            expected_values={"video_sensitivity": value} if verify else None,
        )
        if not verify:
            return True
        if await coordinator.refresh_state(RefreshRequest(video_sensitivity=value)) is not False:
            return True
    raise RuntimeError("Video sensitivity was not confirmed by the device")


async def apply_hdmi_input(
    coordinator: GoveeBLECoordinator,
    value: int,
    *,
    writer: ProfileWriter | None = None,
    verify: bool = True,
) -> bool:
    packet = build_hdmi_input(value, coordinator.model, profile=coordinator.profile)
    for _ in range(2 if verify else 1):
        await _send_video_setting(
            coordinator,
            packet,
            frozenset({"hdmi_input"}),
            writer=writer,
            state_values={"video_hdmi_input": value},
            expected_values={"video_hdmi_input": value} if verify else None,
        )
        if not verify:
            return True
        if await coordinator.refresh_state(RefreshRequest(video_hdmi_input=value)) is not False:
            return True
    raise RuntimeError("HDMI input was not confirmed by the device")


async def apply_hdmi_box_light(
    coordinator: GoveeBLECoordinator,
    values: tuple[bool, int, bool, int],
    *,
    writer: ProfileWriter | None = None,
    verify: bool = True,
) -> bool:
    packet = build_hdmi_box_light(*values, coordinator.model, profile=coordinator.profile)
    fields = dict(
        zip(
            ("hdmi_box_light", "hdmi_box_brightness", "hdmi_box_automatic", "hdmi_box_effect"),
            values,
            strict=True,
        )
    )
    for _ in range(2 if verify else 1):
        await _send_video_setting(
            coordinator,
            packet,
            frozenset({"hdmi_box_light"}),
            writer=writer,
            state_values=fields,
            expected_values=fields if verify else None,
        )
        if not verify:
            return True
        if await coordinator.refresh_state(RefreshRequest(hdmi_box_light=values)) is not False:
            return True
    raise RuntimeError("HDMI box light setting was not confirmed by the device")


async def apply_video_color_calibration(
    coordinator: GoveeBLECoordinator,
    values: tuple[int, ...],
    *,
    writer: ProfileWriter | None = None,
    verify: bool = True,
) -> bool:
    packet = build_video_color_calibration(values, coordinator.model, profile=coordinator.profile)
    controls = frozenset({"color_calibration", *(("color_calibration_red",) if len(values) == 4 else ())})
    for _ in range(2 if verify else 1):
        await _send_video_setting(
            coordinator,
            packet,
            controls,
            writer=writer,
            state_values={"video_color_calibration": values},
            expected_values={"video_color_calibration": values} if verify else None,
        )
        if not verify:
            return True
        if await coordinator.refresh_state(RefreshRequest(video_color_calibration=values)) is not False:
            return True
    raise RuntimeError("Video colour calibration was not confirmed by the device")


async def _send_video_setting(
    coordinator: GoveeBLECoordinator,
    packet: bytes,
    controls: frozenset[str],
    *,
    writer: ProfileWriter | None,
    write_guard: Callable[[], None] | None = None,
    state_values: Mapping[str, Any] | None = None,
    expected_values: Mapping[str, Any] | None = None,
    on_write: Callable[[], None] | None = None,
    arm_packet_expectations: bool = True,
) -> None:
    profile = coordinator.profile
    await async_require_video_controls(coordinator, controls)

    def check() -> None:
        require_video_controls(coordinator.profile, coordinator, controls)
        if write_guard is not None:
            write_guard()

    await async_send_guarded_command(
        coordinator,
        packet,
        prepared_profile=profile,
        write_guard=check,
        writer=writer,
        state_values=state_values,
        expected_values=expected_values,
        on_write=on_write,
        arm_packet_expectations=arm_packet_expectations,
    )


async def apply_white_balance(
    coordinator: GoveeBLECoordinator,
    expected: tuple[int, ...] | None,
    *,
    writer: ProfileWriter | None = None,
    verify: bool = True,
    flag: int = 1,
) -> bool:
    """Author manual gains, restore an explicit flag, or reset to freshly reported defaults with None."""
    scalar = coordinator.profile.video_white_balance_representation == "scalar"
    reset_fields = ("white_balance_default_flag", "white_balance_default_red", "white_balance_default_blue")
    reset = expected is None
    if reset:
        if scalar:
            raise ValueError("Scalar white balance requires an explicit value")
        await async_require_video_controls(coordinator, ("white_balance",))
        baselines = {field: coordinator._field_revisions.get(field, 0) for field in reset_fields}
        if not await coordinator.refresh_state(RefreshRequest(display_settings=frozenset({"white_balance"}))) or any(
            coordinator._field_revisions.get(field, 0) <= revision for field, revision in baselines.items()
        ):
            raise ValueError("White-balance defaults have not been read freshly; refresh the device first")
        defaults = tuple(getattr(coordinator, field) for field in reset_fields)
        if any(value is None for value in defaults):
            raise ValueError("White-balance defaults are incomplete")
        flag, red, blue = defaults
        expected = (red, blue)
        client, token = coordinator._client, coordinator._notification_token

    def check_defaults() -> None:
        if reset and (
            tuple(getattr(coordinator, field) for field in reset_fields) != defaults
            or coordinator._client is not client
            or coordinator._notification_token is not token
        ):
            raise ValueError("White-balance defaults changed before reset; refresh and retry")

    assert expected is not None
    fields: dict[str, int] = dict(
        zip(("white_balance_scalar",) if scalar else ("white_balance_red", "white_balance_blue"), expected, strict=True)
    )
    if not scalar:
        fields["white_balance_flag"] = flag
    packet = build_white_balance(
        expected[0], expected[-1] if len(expected) == 2 else None, coordinator.model, flag=flag
    )
    for _ in range(2 if verify else 1):
        await _send_video_setting(
            coordinator,
            packet,
            frozenset({"white_balance"}),
            writer=writer,
            write_guard=check_defaults,
            state_values=fields,
            expected_values=fields if verify else None,
        )
        if not verify:
            return True
        confirmed = (
            await coordinator.refresh_state(RefreshRequest(white_balance=expected))
            if scalar
            else await coordinator.refresh_state(RefreshRequest(white_balance=expected, white_balance_flag=flag))
        )
        if confirmed is not False:
            check_defaults()
            return True
    raise RuntimeError("White-balance write was not confirmed by the device")


async def apply_relative_brightness(
    coordinator: GoveeBLECoordinator,
    values: tuple[int | None, ...],
    *,
    writer: ProfileWriter | None = None,
    verify: bool = True,
) -> bool:
    zones = coordinator.profile.video_brightness_zones
    if any(value is None for value in values):
        raise ValueError("Relative-brightness edge state has not been read; set all edges first")
    expected = tuple(value for value in values if value is not None)
    fields: dict[str, int | None] = {
        f"relative_brightness_{zone}": value for zone, value in zip(zones, expected, strict=True)
    }
    fields["relative_brightness"] = expected[0] if len(set(expected)) == 1 else None
    packet = build_relative_brightness(
        expected[0],
        expected[1],
        expected[2],
        expected[3],
        coordinator.model,
        expected[4] if len(expected) == 6 else None,
        expected[5] if len(expected) == 6 else None,
    )
    for _ in range(2 if verify else 1):
        await _send_video_setting(
            coordinator,
            packet,
            frozenset({"relative_brightness"}),
            writer=writer,
            state_values=fields,
            expected_values=fields if verify else None,
        )
        if not verify:
            return True
        if await coordinator.refresh_state(RefreshRequest(relative_brightness=expected)) is not False:
            return True
    raise RuntimeError("Relative-brightness write was not confirmed by the device")


async def apply_blank_screen(
    coordinator: GoveeBLECoordinator,
    expected: bool,
    *,
    policy: BlankScreenPolicy | None = None,
    writer: ProfileWriter | None = None,
    verify: bool = True,
    write_guard: Callable[[], None] | None = None,
    on_write: Callable[[BlankScreenPolicy], None] | None = None,
) -> bool:
    explicit_policy = policy is not None
    if not explicit_policy:
        await async_require_video_controls(coordinator, ("blank_screen",))
        policy_fields = blank_screen_policy_fields(coordinator.profile)
        baselines = {field: coordinator._field_revisions.get(field, 0) for field in policy_fields}
        # Refresh owns its transport lock and inherits the caller's control intent.
        # Never refresh inside the synchronous physical-write guard.
        if not await coordinator.refresh_state(RefreshRequest(display_settings=frozenset({"blank_screen"}))) or any(
            coordinator._field_revisions.get(field, 0) <= revision for field, revision in baselines.items()
        ):
            raise ValueError("Blank-screen policy state has not been read freshly; refresh the device first")
        policy_revision = coordinator._blank_screen_notification_revision
        client, token = coordinator._client, coordinator._notification_token
        policy = blank_screen_policy_from_state(coordinator.profile, coordinator)
    if policy is None:
        raise ValueError("Blank-screen policy state has not been read; refresh the device first")

    def check_policy() -> None:
        if write_guard is not None:
            write_guard()
        if not explicit_policy and (
            coordinator._blank_screen_notification_revision != policy_revision
            or coordinator._client is not client
            or coordinator._notification_token is not token
            or blank_screen_policy_from_state(coordinator.profile, coordinator) != policy
        ):
            raise ValueError("Blank-screen policy changed before write; refresh and retry")

    packet = (
        build_blank_screen(expected, coordinator.model, duration_seconds=policy)
        if coordinator.profile.blank_screen_representation == "hdmi" and isinstance(policy, int)
        else build_blank_screen(expected, coordinator.model, *policy)
        if isinstance(policy, tuple)
        else None
    )
    if packet is None:
        raise ValueError("Blank-screen policy does not match the profile representation")
    fields: dict[str, Any] = {"blank_screen": expected}
    if explicit_policy:
        fields.update(blank_screen_policy_expectations(policy))
    for _ in range(2 if verify else 1):
        await _send_video_setting(
            coordinator,
            packet,
            frozenset({"blank_screen"}),
            writer=writer,
            write_guard=check_policy,
            state_values=fields,
            expected_values=fields if verify else None,
            on_write=(None if on_write is None else lambda: on_write(policy)),
        )
        if not verify:
            return True
        confirmed = (
            await coordinator.refresh_state(RefreshRequest(blank_screen=expected))
            if policy is None
            else await coordinator.refresh_state(RefreshRequest(blank_screen=expected, blank_screen_policy=policy))
        )
        if confirmed is not False:
            return True
    raise RuntimeError("Blank-screen write was not confirmed by the device")


async def apply_black_border(
    coordinator: GoveeBLECoordinator,
    expected: bool,
    *,
    writer: ProfileWriter | None = None,
    verify: bool = True,
) -> bool:
    packet = build_black_border(expected, coordinator.model)
    fields = {"black_border": expected}
    for _ in range(2 if verify else 1):
        await _send_video_setting(
            coordinator,
            packet,
            frozenset({"black_border"}),
            writer=writer,
            state_values=fields,
            expected_values=fields if verify else None,
        )
        if not verify or await coordinator.refresh_state(RefreshRequest(black_border=expected)) is not False:
            return True
    raise RuntimeError("Black-border write was not confirmed by the device")


async def apply_hdr_contrast(
    coordinator: GoveeBLECoordinator,
    enabled: bool,
    contrast: int,
    *,
    writer: ProfileWriter | None = None,
    verify: bool = True,
) -> bool:
    packet = build_hdr_contrast(enabled, contrast, coordinator.model)
    fields = {"hdr_enabled": enabled, "hdr_contrast": contrast}
    for _ in range(2 if verify else 1):
        await _send_video_setting(
            coordinator,
            packet,
            frozenset({"hdr_contrast"}),
            writer=writer,
            state_values=fields,
            expected_values=fields if verify else None,
        )
        if not verify or await coordinator.refresh_state(RefreshRequest(hdr=(enabled, contrast))) is not False:
            return True
    raise RuntimeError("HDR contrast write was not confirmed by the device")
