"""Per-control firmware conditions narrow, never grant, model qualification."""

from collections.abc import Iterable
from enum import StrEnum
from typing import Any

from .const import ModelProfile, ReadDomain, VideoRevisionPolicy, get_profile
from .effect_contracts import CapabilityState
from .effect_domain import VideoProfile
from .firmware_version import FirmwareVersion


class VideoSaturationRoute(StrEnum):
    MODE = "mode"
    REGISTER = "register"
    UNKNOWN = "unknown"


def identity_version(value: object) -> int | None:
    version = FirmwareVersion.parse(value)
    return version.identity_number() if version is not None else None


def video_identity_fields(profile: ModelProfile, controls: Iterable[str] | None = None) -> frozenset[str]:
    requested = frozenset(controls) if controls is not None else None

    def includes(condition: Any) -> bool:
        return (
            requested is None
            or condition.control in requested
            or ("saturation" in requested and condition.control == "saturation_register")
        )

    fields = frozenset(
        condition.identity_field for condition in profile.video_firmware_conditions if includes(condition)
    )
    for source, target in profile.video_control_exclusions:
        if requested is None or source in requested:
            fields |= frozenset(
                condition.identity_field
                for condition in profile.video_firmware_conditions
                if condition.control == target
            )
    if profile.video_revision_policy is VideoRevisionPolicy.QUALIFIED_CAMERA and (requested is None or requested):
        assert profile.camera_control_policy is not None
        fields |= frozenset(profile.camera_control_policy.identity_fields)
    return fields


def video_saturation_route(profile: ModelProfile, identity: object) -> VideoSaturationRoute:
    conditions = tuple(
        condition for condition in profile.video_firmware_conditions if condition.control == "saturation_register"
    )
    if not conditions:
        return VideoSaturationRoute.MODE
    fields = frozenset(condition.identity_field for condition in conditions)
    confirmed = getattr(identity, "identity_fields_confirmed", None)
    if callable(confirmed) and not confirmed(fields):
        return VideoSaturationRoute.UNKNOWN
    versions = tuple(identity_version(getattr(identity, condition.identity_field, None)) for condition in conditions)
    if any(version is None for version in versions):
        return VideoSaturationRoute.UNKNOWN
    qualified = all(
        version >= int(condition.minimum.replace(".", ""))
        and (condition.maximum is None or version <= int(condition.maximum.replace(".", "")))
        for condition, version in zip(conditions, versions, strict=True)
        if version is not None
    )
    return VideoSaturationRoute.REGISTER if qualified else VideoSaturationRoute.MODE


def camera_controls_state(profile: ModelProfile, identity: object) -> CapabilityState:
    """Installation/status controls qualified only by the profile's exact camera revision.

    Other revisions remain unqualified, not inferred compatible or incompatible.
    """
    policy = profile.camera_control_policy
    if policy is None:
        return CapabilityState.UNSUPPORTED
    versions = tuple(identity_version(getattr(identity, field, None)) for field in policy.identity_fields)
    pact = (getattr(identity, "pact_type", None), getattr(identity, "pact_code", None))
    return (
        CapabilityState.SUPPORTED
        if versions == policy.qualified_versions and pact == policy.qualified_pact
        else CapabilityState.EVIDENCE_GAP
    )


def video_control_states(profile: ModelProfile, identity: object) -> dict[str, CapabilityState]:
    states = {
        control: CapabilityState.SUPPORTED if profile.supports_video_mode and supported else CapabilityState.UNSUPPORTED
        for control, supported in (
            ("capture_region", profile.supports_video_capture_region),
            ("saturation", profile.supports_video_saturation),
            ("sound_effects", profile.supports_video_sound_effects),
            ("white_balance", profile.supports_white_balance),
            ("relative_brightness", profile.supports_relative_brightness),
            ("inline_relative_brightness", profile.video_embeds_relative_brightness),
            ("whole_relative_brightness", profile.supports_whole_relative_brightness),
            ("blank_screen", profile.supports_blank_screen),
            ("black_border", profile.supports_black_border),
            ("hdr_contrast", profile.supports_hdr_contrast),
        )
        if control != "inline_relative_brightness" or profile.video_embeds_relative_brightness
    }
    if profile.supports_video_sensitivity:
        states["video_sensitivity"] = CapabilityState.SUPPORTED
    if profile.supports_hdmi_input:
        states["hdmi_input"] = CapabilityState.SUPPORTED
    if profile.supports_hdmi_box_light:
        states["hdmi_box_light"] = CapabilityState.SUPPORTED
    if profile.supports_video_color_calibration:
        states["color_calibration"] = CapabilityState.SUPPORTED
        if any(condition.control == "color_calibration_red" for condition in profile.video_firmware_conditions):
            states["color_calibration_red"] = CapabilityState.SUPPORTED
    return _apply_video_conditions(profile, identity, states)


def white_balance_readback_state(profile: ModelProfile, identity: object) -> CapabilityState:
    states = {
        "white_balance": CapabilityState.SUPPORTED
        if profile.supports_white_balance_readback and profile.can_read(ReadDomain.DISPLAY_SETTING)
        else CapabilityState.UNSUPPORTED
    }
    return _apply_video_conditions(profile, identity, states)["white_balance"]


def _apply_video_conditions(
    profile: ModelProfile, identity: object, states: dict[str, CapabilityState]
) -> dict[str, CapabilityState]:
    if profile.video_revision_policy is VideoRevisionPolicy.QUALIFIED_CAMERA:
        assert profile.video_control_state_resolver is not None
        for control, state_name in profile.video_control_state_resolver(identity).items():
            if states.get(control) is CapabilityState.SUPPORTED:
                states[control] = CapabilityState(state_name)
    for control, initial in tuple(states.items()):
        if initial is CapabilityState.UNSUPPORTED:
            continue
        checks: list[CapabilityState] = [initial]
        for condition in profile.video_firmware_conditions:
            if condition.control != control:
                continue
            version = identity_version(getattr(identity, condition.identity_field, None))
            checks.append(
                CapabilityState.EVIDENCE_GAP
                if version is None
                else CapabilityState.UNSUPPORTED
                if version < int(condition.minimum.replace(".", ""))
                or condition.maximum is not None
                and version > int(condition.maximum.replace(".", ""))
                else CapabilityState.SUPPORTED
            )
        states[control] = (
            CapabilityState.UNSUPPORTED
            if CapabilityState.UNSUPPORTED in checks
            else CapabilityState.EVIDENCE_GAP
            if CapabilityState.EVIDENCE_GAP in checks
            else CapabilityState.SUPPORTED
        )
    prerequisites = dict(states)
    for source, target in profile.video_control_exclusions:
        if states.get(source) is CapabilityState.UNSUPPORTED:
            continue
        excluded = prerequisites.get(target, CapabilityState.UNSUPPORTED)
        if excluded is CapabilityState.SUPPORTED:
            states[source] = CapabilityState.UNSUPPORTED
        elif excluded is CapabilityState.EVIDENCE_GAP:
            states[source] = CapabilityState.EVIDENCE_GAP
    return states


def video_profile_control_states(profile: ModelProfile, identity: object) -> dict[str, CapabilityState]:
    """Profile brightness follows its mode transport, not independent register admission."""
    states = video_control_states(profile, identity)
    inline = states.pop("inline_relative_brightness", CapabilityState.UNSUPPORTED)
    if profile.video_embeds_relative_brightness:
        states["relative_brightness"] = inline
    return states


def requested_video_controls(content: Any) -> frozenset[str]:
    inline = getattr(content, "relative_brightness_inline", get_profile(content.model).video_embeds_relative_brightness)
    return frozenset(
        control
        for control, requested in (
            ("capture_region", content.full_screen is not None),
            ("saturation", content.saturation is not None),
            ("sound_effects", content.sound_effects is not None or content.sound_effects_softness is not None),
            ("video_sensitivity", content.video_sensitivity is not None),
            ("hdmi_input", content.hdmi_input is not None),
            ("hdmi_box_light", content.hdmi_box_light is not None),
            ("color_calibration", content.color_calibration is not None),
            ("color_calibration_red", content.color_calibration is not None and len(content.color_calibration) == 4),
            (
                "white_balance",
                (content.white_balance_position is not None or content.white_balance_value is not None)
                if isinstance(content, VideoProfile)
                else content.white_balance_wire is not None,
            ),
            (
                "inline_relative_brightness" if inline else "relative_brightness",
                content.relative_brightness is not None,
            ),
            ("whole_relative_brightness", getattr(content, "whole_relative_brightness", None) is not None),
            ("blank_screen", content.blank_screen is not None),
            ("black_border", content.black_border is not None),
            (
                "hdr_contrast",
                (content.hdr_enabled is not None or content.hdr_contrast is not None)
                if isinstance(content, VideoProfile)
                else content.hdr is not None,
            ),
        )
        if requested
    )


def video_mode_controls(profile: ModelProfile) -> frozenset[str]:
    return frozenset(
        control
        for control, supported in (
            ("capture_region", profile.supports_video_capture_region),
            ("sound_effects", profile.supports_video_sound_effects),
            ("video_sensitivity", profile.supports_video_sensitivity),
            ("hdmi_input", profile.supports_hdmi_input),
            ("hdmi_box_light", profile.supports_hdmi_box_light),
            ("color_calibration", profile.supports_video_color_calibration),
        )
        if supported
    )


def require_video_controls(
    profile: ModelProfile, identity: object, controls: Iterable[str], *, require_confirmation: bool = True
) -> None:
    requested = frozenset(controls)
    states = video_control_states(profile, identity)
    for control in requested:
        state = states.get(control, CapabilityState.UNSUPPORTED)
        if state is not CapabilityState.SUPPORTED:
            raise ValueError(f"video setting {control} is {state.value} for this device")
    identity_fields = video_identity_fields(profile, requested)
    confirmation = getattr(identity, "identity_fields_confirmed", None)
    if require_confirmation and identity_fields and callable(confirmation) and not confirmation(identity_fields):
        raise ValueError("video identity is not confirmed on the current BLE connection")


class CameraUnavailableError(ValueError):
    def __init__(self, state: str) -> None:
        self.state = state
        super().__init__(f"Camera is {state}; video mode is unavailable")


def require_video_mode(profile: ModelProfile, identity: object) -> None:
    state = "unknown"
    if profile.can_read(ReadDomain.CAMERA_HEALTH):
        state = getattr(identity, "camera_health", "unknown")
    elif camera_controls_state(profile, identity) is CapabilityState.SUPPORTED:
        state = getattr(identity, "camera_status", "unknown")
    if state in {"absent", "incompatible"}:
        raise CameraUnavailableError(state)


def validate_video_request(coordinator: Any, content: object, *, require_confirmation: bool = True) -> None:
    if isinstance(content, VideoProfile):
        require_video_mode(coordinator.profile, coordinator)
        if content.saturation is not None:
            coordinator.profile.validate_video_saturation(content.saturation)
        require_video_controls(
            coordinator.profile,
            coordinator,
            requested_video_controls(content),
            require_confirmation=require_confirmation,
        )
