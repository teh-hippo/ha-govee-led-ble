"""Profile-selected command, status and acknowledgement parsing."""

from __future__ import annotations

from typing import Any

from .const import ModelProfile, get_profile
from .protocol_commands import _extended_static_root, video_parameters_from_detail
from .protocol_core import (
    _COMMAND_ACK_ROOTS,
    _COMMAND_ROOTS,
    _EXTENDED_STATIC_ROOTS,
    _H6076_ACK_ROOTS,
    _H8604_VIDEO_ROOTS,
    _MUSIC_WRITE_ROOTS,
    _STATUS_ROOTS,
    H66a0VideoCommand,
    H605cVideoCommand,
    H6093Projector,
    H6093StatusReply,
    ProtocolParseRejection,
    ProtocolParseResult,
    _has_unknown_discriminator,
    _parse_xor_frame,
)
from .protocol_settings import _NATIVE_SETTING_ROOTS, _ORDINARY_SETTING_ROOTS

_STATUS_NOTIFICATION_ROOTS: dict[str | None, tuple[tuple[str, Any], ...]] = {
    "H6093": (
        ("h6093_status_reply.brightness_notification", H6093StatusReply.BrightnessNotification),
        ("h6093_status_reply.power_notification", H6093StatusReply.PowerNotification),
    ),
}


def parse_status_result(
    frame: bytes, model: str = "H617A", *, profile: ModelProfile | None = None
) -> ProtocolParseResult:
    from .low_blue_light import parse_setting

    profile = profile or get_profile(model)
    setting = parse_setting(frame, profile)
    if setting.parsed is not None:
        return setting
    result = _parse_xor_frame(frame, profile.status_grammar, _STATUS_ROOTS)
    if result.parsed is None:
        for name, root in _STATUS_NOTIFICATION_ROOTS.get(profile.status_grammar, ()):
            notification = _parse_xor_frame(frame, name, {name: (name, root)})
            if notification.parsed is not None:
                return notification
    return result


def parse_status(frame: bytes, model: str = "H617A", *, profile: ModelProfile | None = None) -> Any | None:
    return parse_status_result(frame, model, profile=profile).parsed


def parse_command_result(
    frame: bytes, model: str = "H617A", *, profile: ModelProfile | None = None
) -> ProtocolParseResult:
    effective_profile = profile or get_profile(model)
    if effective_profile.setting_grammar in _ORDINARY_SETTING_ROOTS:
        setting = _parse_xor_frame(frame, effective_profile.setting_grammar, _ORDINARY_SETTING_ROOTS)
        if setting.parsed is not None and getattr(setting.parsed.opcode, "name", None) is not None:
            return setting
    if effective_profile.setting_grammar_has("projector_audio"):
        for kind, root in (("setting_write", H6093Projector.SettingWrite), ("audio_write", H6093Projector.AudioWrite)):
            setting = _parse_xor_frame(frame, kind, {kind: (f"h6093_projector.{kind}", root)})
            if setting.parsed is not None:
                return setting
    if effective_profile.projector_grammar is not None:
        activation = _parse_xor_frame(
            frame, "projector", {"projector": ("h6093_projector.activation", H6093Projector.Activation)}
        )
        if activation.parsed is not None:
            return activation
    if effective_profile.setting_grammar in _NATIVE_SETTING_ROOTS:
        setting = _parse_xor_frame(frame, effective_profile.setting_grammar, _NATIVE_SETTING_ROOTS)
        if setting.parsed is not None and getattr(setting.parsed.opcode, "name", None) is not None:
            operation = setting.parsed.opcode.name
            if (operation == "zone_enable" and getattr(setting.parsed.body.zone, "name", None) is None) or (
                operation == "power_on_behaviour" and getattr(setting.parsed.body.state, "name", None) is None
            ):
                return ProtocolParseResult(None, setting.parser, ProtocolParseRejection.SEMANTIC_REJECTED)
            return setting
    if effective_profile.setting_grammar_has("video_settings") and frame[:2] == b"\x33\xa9":
        setting = _parse_xor_frame(frame, "H8604-video", _H8604_VIDEO_ROOTS)
        if setting.parsed is not None:
            operation = getattr(setting.parsed.body.setting, "name", None)
            if operation == "sensitivity" and effective_profile.supports_video_sensitivity:
                return setting
            if operation == "hdmi_input" and effective_profile.supports_hdmi_input:
                return setting
            if operation == "colour_calibration" and effective_profile.supports_video_color_calibration:
                return setting
            if operation == "saturation" and effective_profile.supports_video_saturation_register:
                return setting
            if (
                operation == "blank_screen"
                and effective_profile.supports_blank_screen
                and effective_profile.blank_screen_representation == "hdmi"
            ):
                return setting
            if (
                operation == "black_border"
                and effective_profile.supports_black_border
                and setting.parsed.body.length == 1
                and int(setting.parsed.body.payload.value) in (0, 1)
            ):
                return setting
            return ProtocolParseResult(None, setting.parser, ProtocolParseRejection.SEMANTIC_REJECTED)
    if (
        effective_profile.video_grammar_has("video_v3")
        and effective_profile.supports_video_mode
        and frame[:3] == b"\x33\x05\x00"
    ):
        video = _parse_xor_frame(
            frame,
            effective_profile.video_grammar,
            {
                "H66A0-video": ("h66a0_video_command", H66a0VideoCommand),
                "H605C-video": ("h605c_video_command", H605cVideoCommand),
            },
        )
        if video.parsed is not None:
            if (
                getattr(video.parsed.detail.source, "name", None) not in effective_profile.video_modes
                or video.parsed.detail.sound_effects not in (0, 1)
                or not effective_profile.video_softness_min
                <= video.parsed.detail.softness
                <= effective_profile.video_softness_max
            ):
                return ProtocolParseResult(None, video.parser, ProtocolParseRejection.SEMANTIC_REJECTED)
            try:
                effective_profile.validate_video_saturation(int(video.parsed.detail.saturation))
                video_parameters_from_detail(video.parsed.detail, effective_profile.video_grammar)
            except ValueError:
                return ProtocolParseResult(None, video.parser, ProtocolParseRejection.SEMANTIC_REJECTED)
            return video
        return video
    if effective_profile.music_grammar in _MUSIC_WRITE_ROOTS:
        music = _parse_xor_frame(frame, effective_profile.music_grammar, _MUSIC_WRITE_ROOTS)
        if music.parsed is not None:
            if getattr(music.parsed.selector.mode_id, "name", None) is None:
                return ProtocolParseResult(None, music.parser, ProtocolParseRejection.SEMANTIC_REJECTED)
            return music
    extended_root = _extended_static_root(effective_profile)
    if extended_root is not None and frame.startswith(bytes(extended_root[1](None).static_prefix)):
        result = _parse_xor_frame(frame, effective_profile.extended_static_grammar, _EXTENDED_STATIC_ROOTS)
    else:
        result = _parse_xor_frame(frame, effective_profile.command_grammar, _COMMAND_ROOTS)
    if result.parsed is not None and (
        _has_unknown_discriminator(result.parsed, result.parser or "")
        or (
            effective_profile.music_grammar in _MUSIC_WRITE_ROOTS
            and getattr(result.parsed.opcode, "name", None) in {"multi", "mode"}
            and getattr(
                getattr(result.parsed.body, "sub", getattr(result.parsed.body, "sub_mode", None)),
                "name",
                None,
            )
            == "music"
        )
    ):
        return ProtocolParseResult(None, result.parser, ProtocolParseRejection.SEMANTIC_REJECTED)
    return result


def parse_command_ack_result(frame: bytes, model: str, *, profile: ModelProfile | None = None) -> ProtocolParseResult:
    profile = profile or get_profile(model)
    # Video companions retain their independently selected ACK codec. SDK ACKs
    # also exist on devices with no video grammar (notably H617A A3 uploads).
    if profile.video_grammar is not None:
        video = _parse_xor_frame(frame, profile.video_grammar, _COMMAND_ACK_ROOTS)
        if video.parsed is not None:
            return video
    if profile.music_grammar in _H6076_ACK_ROOTS:
        music = _parse_xor_frame(frame, profile.music_grammar, _H6076_ACK_ROOTS)
        if music.parsed is not None and (not profile.music_grammar_has("music_upload_ack") or music.parsed.is_upload):
            return music
    return _parse_xor_frame(frame, profile.command_ack_grammar or profile.command_grammar, _COMMAND_ACK_ROOTS)


def parse_command(frame: bytes, model: str = "H617A", *, profile: ModelProfile | None = None) -> Any | None:
    return parse_command_result(frame, model, profile=profile).parsed
