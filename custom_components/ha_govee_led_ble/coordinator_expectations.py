"""Optimistic coordinator expectations derived from outgoing packets."""

from dataclasses import dataclass
from typing import Any

from .const import MODE_COMMAND_GRAMMARS, VIDEO_GRAMMARS, ModelProfile, get_profile
from .coordinator_status import ParsedMode
from .generated_protocol_adapter import (
    command_semantics_from_generated,
    parse_command,
    parse_video_command,
    video_parameters_from_detail,
)
from .light_commands import ParsedStaticWrite, static_write_from_command
from .music_protocol import music_slug_for
from .scenes import scene_key_for_code
from .video_applicability import VideoSaturationRoute, video_saturation_route


def effect_expectation_matches(field: str, actual: Any, expected: Any) -> bool:
    if field == "video_color_calibration" and isinstance(actual, tuple) and isinstance(expected, tuple):
        return bool(len(expected) == 3 and len(actual) == 4 and actual[:3] == expected or actual == expected)
    return bool(actual == expected)


@dataclass(frozen=True, slots=True)
class ParsedWriteState:
    command: Any
    static: ParsedStaticWrite | None


def parse_write_state(packet: bytes, model: str, *, profile: ModelProfile) -> ParsedWriteState:
    command = parse_command(packet, model, profile=profile)
    return ParsedWriteState(command, static_write_from_command(command, profile))


def expectations_from_packet(
    packet: bytes,
    model: str,
    *,
    static_echoes_color: bool = False,
    profile: ModelProfile | None = None,
    parsed: ParsedWriteState | None = None,
    identity: object | None = None,
) -> dict[str, Any]:
    """Map an outgoing command to the optimistic fields its replies should confirm."""
    profile = profile or get_profile(model)
    parsed = parse_write_state(packet, model, profile=profile) if parsed is None else parsed
    if profile.command_grammar_has("custom_command"):
        return _custom_command_expectations(parsed, model, static_echoes_color=static_echoes_color, profile=profile)
    video = parse_video_command(packet, model, profile=profile)
    if video is not None:
        detail = video.detail
        expectations: dict[str, Any] = {
            "color_mode": (ParsedMode.VIDEO, None),
            "video_mode": detail.source.name,
            "video_parameters": video_parameters_from_detail(detail, profile.video_grammar),
        }
        if profile.supports_video_saturation:
            route = VideoSaturationRoute.MODE if identity is None else video_saturation_route(profile, identity)
            if route is VideoSaturationRoute.MODE:
                expectations["video_saturation"] = int(detail.saturation)
            elif route is VideoSaturationRoute.REGISTER:
                expectations["video_mode_saturation_byte"] = int(detail.saturation)
        if profile.supports_video_capture_region:
            expectations["video_full_screen"] = detail.region.name == "all"
        if profile.supports_video_sound_effects:
            expectations["video_sound_effects"] = bool(detail.sound_effects)
            expectations["video_sound_effects_softness"] = int(detail.softness)
        return expectations
    generated = parsed.command
    if generated is None:
        return {}
    if profile.setting_grammar == "H8604":
        setting = getattr(getattr(generated, "body", None), "setting", None)
        name = getattr(setting, "name", None)
        payload = getattr(getattr(generated, "body", None), "payload", None)
        if name == "sensitivity" and payload is not None:
            return {"video_sensitivity": int(payload.value)}
        if name == "hdmi_input" and payload is not None:
            return {"video_hdmi_input": int(payload.selected)}
        if name == "colour_calibration" and payload is not None:
            calibration = [int(payload.yellow), int(payload.blue), int(payload.purple)]
            if generated.body.length == 4:
                calibration.append(int(payload.red))
            return {"video_color_calibration": tuple(calibration)}
        if name == "saturation" and payload is not None:
            return {"video_saturation": int(payload.value)}
        if name == "blank_screen" and payload is not None and profile.blank_screen_representation == "hdmi":
            return {
                "blank_screen": bool(payload.is_enabled),
                "blank_screen_duration_seconds": int(payload.duration_seconds),
            }
        if name == "black_border" and payload is not None:
            return {"black_border": bool(payload.value)}
    if parsed.static is not None and parsed.static.kind == "projector":
        return {"color_mode": (ParsedMode.COLOUR, None)}
    if hasattr(generated, "selector"):
        detail = generated.selector
        music_mode = music_slug_for(model, int(detail.mode_id), profile=profile)
        expectations = {
            "color_mode": (ParsedMode.MUSIC, None),
            "music_mode": music_mode,
            "music_sensitivity": int(detail.sensitivity),
        }
        if not getattr(detail, "is_legacy", True):
            return expectations
        music_style = getattr(detail, "is_calm", getattr(detail, "style", None))
        if music_mode == "rhythm" and music_style is not None:
            expectations["music_calm"] = bool(music_style)
        expectations["music_color"] = (
            (int(detail.rgb.red), int(detail.rgb.green), int(detail.rgb.blue)) if detail.has_fixed_colour else None
        )
        return expectations
    operation = getattr(generated.opcode, "name", None)
    if operation is None:
        return {}
    if profile.command_grammar_has("special_static", "native_sources"):
        from .generated_protocol_adapter import source_values

        if values := source_values(generated):
            return {"color_mode": (ParsedMode.COLOUR, None), **values}
    if operation == "power":
        return {"is_on": bool(generated.body.is_on)}
    if operation == "brightness":
        return {"brightness_pct": int(generated.body.percent)}
    expectations = {}
    if color_mode := _expected_color_mode(
        generated,
        model,
        profile=profile,
    ):
        expectations["color_mode"] = color_mode
    if profile.command_grammar in MODE_COMMAND_GRAMMARS:
        if operation != "mode":
            return expectations
        mode = getattr(generated.body.sub_mode, "name", None)
        detail = generated.body.detail
        if mode == "music":
            music_mode = music_slug_for(model, int(detail.mode), profile=profile)
            expectations["music_mode"] = music_mode
            expectations["music_sensitivity"] = int(detail.sensitivity)
            if profile.music_grammar_has("music_selector_bar_parameters"):
                if not detail.is_base:
                    return expectations
                expectations["music_fixed_colour"] = bool(detail.has_fixed_colour)
                if music_mode == "rhythm":
                    expectations["music_calm"] = bool(detail.is_calm)
                if detail.has_fixed_colour:
                    rgb = detail.fixed_colour
                    value = (int(rgb.red) << 16) | (int(rgb.green) << 8) | int(rgb.blue)
                    for bar in ("left", "right"):
                        mask = int(getattr(type(generated).BarFlag, bar))
                        if detail.bar_mask & mask:
                            expectations[f"music_{bar}_colour"] = value
                return expectations
            if not getattr(detail, "is_legacy", True):
                return expectations
            if music_mode == "rhythm":
                expectations["music_calm"] = bool(detail.is_calm)
            expectations["music_color"] = (
                (int(detail.fixed_colour.red), int(detail.fixed_colour.green), int(detail.fixed_colour.blue))
                if detail.has_fixed_colour
                else None
            )
            return expectations
        if mode == "video":
            if profile.video_grammar not in VIDEO_GRAMMARS:
                return expectations
            expectations["video_mode"] = detail.source.name
            if profile.supports_video_capture_region:
                expectations["video_full_screen"] = detail.region.name == "all"
            if profile.supports_video_saturation:
                route = VideoSaturationRoute.MODE if identity is None else video_saturation_route(profile, identity)
                if route is VideoSaturationRoute.MODE:
                    expectations["video_saturation"] = int(detail.saturation)
                elif route is VideoSaturationRoute.REGISTER:
                    expectations["video_mode_saturation_byte"] = int(detail.saturation)
            if profile.supports_video_sound_effects:
                expectations["video_sound_effects"] = bool(detail.sound_effects)
                expectations["video_sound_effects_softness"] = int(detail.softness)
            return expectations
        if mode == "scene":
            scene_code = int(detail.scene_id)
            expectations["scene_code"] = scene_code
            expectations["effect"] = scene_key_for_code(model, scene_code, profile=profile)
            expectations["unknown_scene_code"] = scene_code if expectations["effect"] is None else None
            return expectations
    elif operation == "multi":
        mode = getattr(generated.body.sub, "name", None)
        detail = generated.body.sub_body
        if mode == "diy" and hasattr(detail, "companion"):
            expectations["diy_companion"] = int(detail.companion)
        if mode == "music":
            native_selector = profile.command_grammar_has("multi_native_music")
            mode_id = detail.mode if native_selector else detail.mode_id
            music_mode = music_slug_for(model, int(mode_id), profile=profile)
            expectations["music_mode"] = music_mode
            expectations["music_sensitivity"] = int(detail.sensitivity)
            if native_selector or not getattr(detail, "is_legacy", True):
                return expectations
            if music_mode == "rhythm" and hasattr(detail, "style"):
                expectations["music_calm"] = bool(detail.style)
            expectations["music_color"] = (
                (int(detail.rgb.red), int(detail.rgb.green), int(detail.rgb.blue)) if detail.has_fixed_colour else None
            )
            return expectations
        if mode == "scene":
            scene_code = int(detail.code)
            expectations["scene_code"] = scene_code
            expectations["effect"] = scene_key_for_code(model, scene_code, profile=profile)
            expectations["unknown_scene_code"] = scene_code if expectations["effect"] is None else None
            return expectations
    if (static := parsed.static) and static.whole_strip:
        if static.rgb is not None:
            expectations["rgb_color"] = static.rgb
            if profile.static_readback_kelvin:
                expectations["color_temp_kelvin"] = None
        elif static.kelvin is not None:
            expectations["color_temp_kelvin"] = static.kelvin
        elif static.brightness_pct is not None:
            expectations["white_brightness"] = static.brightness_pct
    return expectations


def _custom_command_expectations(
    parsed: ParsedWriteState,
    model: str,
    *,
    static_echoes_color: bool,
    profile: ModelProfile,
) -> dict[str, Any]:
    command = command_semantics_from_generated(parsed.command, profile)
    if command is None:
        return {}
    if command.operation == "power":
        return {"is_on": command.values["is_on"]}
    if command.operation == "brightness":
        return {"brightness_pct": command.values["brightness_pct"]}
    mode = command.values.get("mode")
    if mode == "music":
        return {
            "color_mode": (ParsedMode.MUSIC, None),
            "music_mode": command.values["music_mode"],
            "music_sensitivity": command.values["sensitivity"],
            "music_color": command.values["colour"],
        }
    if mode == "scene":
        scene_code = int(command.values["scene_code"])
        effect = scene_key_for_code(model, scene_code, profile=profile)
        return {
            "color_mode": (ParsedMode.SCENE, None),
            "scene_code": scene_code,
            "effect": effect,
            "unknown_scene_code": scene_code if effect is None else None,
        }
    if mode == "diy":
        return {
            "color_mode": (ParsedMode.DIY, int(command.values["diy_code"])),
            "effect": None,
        }
    if mode != "static":
        return {}
    expectations: dict[str, Any] = {
        "color_mode": (
            ParsedMode.COLOUR,
            int(command.values["raw_mode"]) if static_echoes_color else None,
        ),
    }
    static = parsed.static
    if static is not None and static.rgb is not None:
        expectations["rgb_color"] = static.rgb
    elif static is not None and static.kelvin is not None:
        expectations["color_temp_kelvin"] = static.kelvin
    return expectations


def _expected_color_mode(
    generated: Any,
    model: str,
    *,
    profile: ModelProfile | None = None,
) -> tuple[ParsedMode, int | None] | None:
    profile = profile or get_profile(model)
    if profile.command_grammar in MODE_COMMAND_GRAMMARS:
        if generated.opcode.name != "mode":
            return None
        mode = getattr(generated.body.sub_mode, "name", None)
        detail = generated.body.detail
        if mode == "music":
            return ParsedMode.MUSIC, None
        if mode == "diy":
            return ParsedMode.DIY, int(detail.code)
        if mode == "video":
            return (ParsedMode.VIDEO, None) if profile.video_grammar in VIDEO_GRAMMARS else None
        if mode == "scene":
            return ParsedMode.SCENE, None
        if mode == "static_colour":
            return ParsedMode.COLOUR, None
        return None
    if generated.opcode.name != "multi":
        return None
    mode = getattr(generated.body.sub, "name", None)
    detail = generated.body.sub_body
    if mode in {"diy", "inline_diy"}:
        return ParsedMode.DIY, int(detail.code)
    if mode == "music":
        return ParsedMode.MUSIC, None
    if mode == "scene":
        return ParsedMode.SCENE, None
    if mode == "legacy_static":
        return ParsedMode.COLOUR, None
    if mode == "source_control":
        return ParsedMode.COLOUR, None
    if mode == "static":
        return ParsedMode.COLOUR, None
    return None
