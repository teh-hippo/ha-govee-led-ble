"""Public semantic helpers over generated Kaitai protocol classes."""

from __future__ import annotations

from typing import Any

from .const import ModelProfile
from .h60b0_controls import source_readback as source_readback
from .h60b0_controls import source_values as source_values
from .protocol_admission import require_profile_packet as require_profile_packet
from .protocol_commands import KELVIN_DIRECT_RGB as KELVIN_DIRECT_RGB
from .protocol_commands import build_black_border as build_black_border
from .protocol_commands import build_blank_screen as build_blank_screen
from .protocol_commands import build_brightness as build_brightness
from .protocol_commands import build_colour_temperature as build_colour_temperature
from .protocol_commands import build_hdr_contrast as build_hdr_contrast
from .protocol_commands import build_music_mode as build_music_mode
from .protocol_commands import build_power as build_power
from .protocol_commands import build_relative_brightness as build_relative_brightness
from .protocol_commands import build_segment_brightness as build_segment_brightness
from .protocol_commands import build_segment_colour as build_segment_colour
from .protocol_commands import build_video_mode as build_video_mode
from .protocol_commands import build_white_balance as build_white_balance
from .protocol_commands import parse_video_command as parse_video_command
from .protocol_commands import table_kelvin_rgb as table_kelvin_rgb
from .protocol_commands import table_rgb_kelvin as table_rgb_kelvin
from .protocol_commands import validate_video_parameters as validate_video_parameters
from .protocol_commands import video_parameter_read_domain as video_parameter_read_domain
from .protocol_commands import video_parameters_from_brightness as video_parameters_from_brightness
from .protocol_commands import video_parameters_from_detail as video_parameters_from_detail
from .protocol_core import ProtocolParseResult
from .protocol_effect_bodies import A3Sequence as A3Sequence
from .protocol_effect_bodies import build_diy_activation as build_diy_activation
from .protocol_effect_bodies import build_h617a_diy_activation as build_h617a_diy_activation
from .protocol_effect_bodies import build_h617a_diy_multi_body as build_h617a_diy_multi_body
from .protocol_effect_bodies import build_h617a_diy_painted_body as build_h617a_diy_painted_body
from .protocol_effect_bodies import build_h617a_diy_single_body as build_h617a_diy_single_body
from .protocol_effect_bodies import build_h617a_scene as build_h617a_scene
from .protocol_effect_bodies import build_h6099_diy_activation as build_h6099_diy_activation
from .protocol_effect_bodies import build_scene_activation as build_scene_activation
from .protocol_effect_bodies import parse_a3_effect_envelope as parse_a3_effect_envelope
from .protocol_effect_bodies import parse_scene_body as parse_scene_body
from .protocol_effect_bodies import parse_scene_body_param as parse_scene_body_param
from .protocol_effect_bodies import parse_scene_type1_body as parse_scene_type1_body
from .protocol_effect_bodies import parse_scene_type1_body_param as parse_scene_type1_body_param
from .protocol_effect_bodies import parse_workshop_body as parse_workshop_body
from .protocol_effect_bodies import require_a3_sequence_frame as require_a3_sequence_frame
from .protocol_effect_bodies import serialize_scene_body_param as serialize_scene_body_param
from .protocol_effect_bodies import serialize_scene_type1_body_param as serialize_scene_type1_body_param
from .protocol_effect_bodies import serialize_workshop_body_param as serialize_workshop_body_param
from .protocol_effect_bodies import upload_ack_mode as upload_ack_mode
from .protocol_effect_bodies import upload_ack_subtype as upload_ack_subtype
from .protocol_effect_bodies import upload_ack_success as upload_ack_success
from .protocol_parsing import parse_command as parse_command
from .protocol_parsing import parse_command_ack_result as parse_command_ack_result
from .protocol_parsing import parse_command_result as parse_command_result
from .protocol_parsing import parse_status as parse_status
from .protocol_parsing import parse_status_result as parse_status_result
from .protocol_semantics import ParsedProtocolCommand
from .protocol_settings import BulkStatusCollector as BulkStatusCollector
from .protocol_settings import StripCalibrationRequest as StripCalibrationRequest
from .protocol_settings import boolean_control_is_authorized as boolean_control_is_authorized
from .protocol_settings import boolean_control_name as boolean_control_name
from .protocol_settings import build_black_border_query as build_black_border_query
from .protocol_settings import build_blank_screen_query as build_blank_screen_query
from .protocol_settings import build_boolean_control as build_boolean_control
from .protocol_settings import build_boolean_control_query as build_boolean_control_query
from .protocol_settings import build_brightness_query as build_brightness_query
from .protocol_settings import build_bulk_status_query as build_bulk_status_query
from .protocol_settings import build_camera_health_query as build_camera_health_query
from .protocol_settings import build_colour_mode_query as build_colour_mode_query
from .protocol_settings import build_configured_strings as build_configured_strings
from .protocol_settings import build_configured_strings_query as build_configured_strings_query
from .protocol_settings import build_firmware_query as build_firmware_query
from .protocol_settings import build_hardware_query as build_hardware_query
from .protocol_settings import build_hdmi_box_light as build_hdmi_box_light
from .protocol_settings import build_hdmi_box_light_query as build_hdmi_box_light_query
from .protocol_settings import build_hdmi_input as build_hdmi_input
from .protocol_settings import build_hdr_contrast_query as build_hdr_contrast_query
from .protocol_settings import build_ic_refresh as build_ic_refresh
from .protocol_settings import build_installation_direction as build_installation_direction
from .protocol_settings import build_installation_direction_query as build_installation_direction_query
from .protocol_settings import build_native_camera_control as build_native_camera_control
from .protocol_settings import build_native_camera_control_query as build_native_camera_control_query
from .protocol_settings import build_pact_query as build_pact_query
from .protocol_settings import build_physical_ic_count_query as build_physical_ic_count_query
from .protocol_settings import build_power_on_behaviour as build_power_on_behaviour
from .protocol_settings import build_power_on_behaviour_query as build_power_on_behaviour_query
from .protocol_settings import build_power_query as build_power_query
from .protocol_settings import build_relative_brightness_query as build_relative_brightness_query
from .protocol_settings import build_segment_query as build_segment_query
from .protocol_settings import build_source_value as build_source_value
from .protocol_settings import build_strip_calibration as build_strip_calibration
from .protocol_settings import build_strip_calibration_cancel as build_strip_calibration_cancel
from .protocol_settings import build_subordinate_query as build_subordinate_query
from .protocol_settings import build_swap_bars as build_swap_bars
from .protocol_settings import build_video_color_calibration as build_video_color_calibration
from .protocol_settings import build_video_saturation as build_video_saturation
from .protocol_settings import build_video_sensitivity as build_video_sensitivity
from .protocol_settings import build_white_balance_query as build_white_balance_query
from .protocol_settings import build_whole_relative_brightness as build_whole_relative_brightness
from .protocol_settings import bulk_status_domains as bulk_status_domains
from .protocol_settings import is_bulk_status_frame as is_bulk_status_frame
from .protocol_settings import native_camera_control_fields as native_camera_control_fields
from .protocol_settings import parse_boolean_control as parse_boolean_control
from .protocol_settings import parse_native_camera_control as parse_native_camera_control
from .protocol_settings import parse_physical_ic_count as parse_physical_ic_count
from .protocol_settings import parse_video_device_info_status as parse_video_device_info_status
from .protocol_settings import parse_zone_notification as parse_zone_notification


def parse_semantic_status_result(
    frame: bytes,
    model: str,
    *,
    profile: ModelProfile,
) -> ProtocolParseResult:
    if profile.status_grammar_has("custom_status"):
        from .protocol_h6179 import parse_h6179_status_result

        return parse_h6179_status_result(frame)
    return parse_status_result(frame, model, profile=profile)


def command_semantics_from_generated(
    generated: Any,
    profile: ModelProfile,
) -> ParsedProtocolCommand | None:
    if profile.command_grammar_has("custom_command"):
        from .protocol_h6179 import h6179_command_from_generated

        return h6179_command_from_generated(generated)
    return None
