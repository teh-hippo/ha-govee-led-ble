"""Vulture whitelist: names that look unused but are called or read by something vulture cannot see.

Checked by `make check`, so new dead code fails the build. Vulture matches by name, so an entry also hides any other
unused symbol with that name: prefer deleting code over adding an entry, and give every entry a reason.
"""

# --- Home Assistant calls these by name ---
_.async_get_lamp_presets  # services.py registers get_lamp_presets
_.async_edit_lamp_presets  # services.py registers edit_lamp_presets
CONFIG_SCHEMA  # __init__.py
async_setup  # __init__.py
async_setup_entry  # __init__.py, light.py
async_unload_entry  # __init__.py
async_remove_entry  # __init__.py
async_get_config_entry_diagnostics  # diagnostics.py
GoveeConfigFlow  # config_flow.py, found through manifest config_flow: true
_.VERSION  # config_flow.py
_.async_get_options_flow  # config_flow.py
_.async_step_bluetooth  # config_flow.py
_.async_step_user  # config_flow.py
_.async_step_reconfigure  # config_flow.py
_.async_step_init  # config_flow.py
_.async_step_pair_remote  # config_flow.py
_.async_step_try_again  # config_flow.py
_.async_step_unpair_remote  # config_flow.py
_.async_step_unpairing  # config_flow.py
_.async_step_pair_not_found  # config_flow.py
_.async_step_pair_lamp_off  # config_flow.py
_.async_step_pair_unreachable  # config_flow.py
_.async_step_pair_busy  # config_flow.py
_.async_step_pair_refused  # config_flow.py
_.async_step_pairing_ended  # config_flow.py
_._async_update_data  # coordinator.py
_._async_migrate_func  # storage.py
PARALLEL_UPDATES  # light.py
_._attr_device_info  # entity.py
_._attr_unique_id  # light.py
_._attr_min_color_temp_kelvin  # light.py
_._attr_max_color_temp_kelvin  # light.py
_.supported_features  # light.py
_.assumed_state  # light.py, read by Home Assistant when publishing entity state
_.extra_state_attributes  # light.py
_.extra_restore_state_data  # light.py
_.async_entity_id_changed  # light.py, HA 2026.11 entity-id change opt-in
old_entity_id  # light.py, part of that hook's signature
_.async_turn_on  # light.py
_.async_apply_custom_effect  # services.py dispatches by name
_.async_turn_off  # light.py
_.async_set_segment_color  # light.py, entity service registered by name in services.py
_.async_set_segment_color_temp  # light.py, entity service
_.async_set_segment_brightness  # light.py, entity service
_.async_set_logo  # light.py, entity service
_.async_start_breathing  # light.py, entity service
_.async_start_game  # light.py, entity service
_.async_start_game_round  # light.py, entity service
_.async_stop_game_round  # light.py, entity service
_.async_swap_light_bars  # light.py, entity service
_.async_set_dreamview_switch  # light.py, entity service
_.async_set_dreamview_saturation  # light.py, entity service
_.async_set_dreamview_video_settings  # light.py, entity service
_.async_set_dreamview_sound_effects  # light.py, entity service
_.async_set_dreamview_same_brightness  # light.py, entity service
_.async_set_dreamview_member_brightness  # light.py, entity service
_.async_set_dreamview_member_connect  # light.py, entity service
_._attr_options  # select.py, sensor.py
_._attr_device_class  # sensor.py
_._attr_entity_registry_visible_default  # select.py
_._attr_entity_registry_enabled_default  # select.py
_.current_option  # select.py
_.async_select_option  # select.py
_.native_min_value  # number.py
_.native_step  # number.py
_.native_max_value  # number.py
_._attr_native_min_value  # number.py
_._attr_native_max_value  # number.py, Home Assistant reads entity bounds
_.async_set_native_value  # number.py

# --- Kaitai fields: set on a generated object, then read by its serializer ---
_.group_mode  # raster drawing composition
_.remainder  # raster drawing trailing data
_.ball_setting  # generated matrix motion writer
_.kaleidoscope_mode  # generated matrix motion writer
_.ripple_settings  # generated matrix motion writer
_.disabled  # models/h6020/speaker.py white noise switch writer
_.len_first  # generated dual section writer
_.len_second  # generated dual section writer
_.group_mask  # generated scene group assignment writer
_.len_scene  # generated scene group assignment writer
_.num_lengths  # generated scene group layout writer
_.primary  # generated section palette writer
_.mask_size  # generated grouped effect writer
_.parameter_min  # generated strike effect writer
_.parameter_max
_.num_records  # protocol/writers/effect_bodies.py
_.num_brightness_blocks
_.num_palette
_.num_steps  # protocol/writers scene serializer
_.num_segment_indices
_.segment_indices
_.seqlen
_.is_calm  # protocol/writers/register_brightness_commands.py music_selector
_.static_sub  # protocol/writers/standard_commands.py
_.reserved  # protocol/writers/standard_commands.py inline video selector
_.rgb_preview
_.is_temperature  # protocol/writers/whole_colour_temperature_flag.py; generated colour serializer
_.heavy_bass
_.zeros
_.num_layers
_.num_backgrounds
_.num_background  # models/h60b0/effects.py
_.background_flag
_.num_indices
_.len_payload

# --- Effect authoring fields projected from dataclasses into saved JSON ---
_.distance
_.enter_exit
_.scope_high
_.scope_low

# --- Model data read through generic projection ---
_.async_press  # Home Assistant button callback
_.DELICATE

# --- Kaitai generated classes expose these through their generated protocols ---
_.num_entries  # H61F5 preset list length
_.len_segments  # H61F5 preset segment payload length
_.num_positions  # H61F5 preset reorder count
_.colour_flag  # whole-light music colour selector
_.len_effect  # raster_drawing prefixes the complete graffiti body
_.flow_speed  # source_fade.ksy writes the top flow speed
_.backdrop  # h70b1.ksy text_line
_.glyph_size  # h70b1.ksy text_line
_.zero  # h8604.ksy sends it between the music style and the fixed-colour flag
_.num_sections  # section_colours upload writer
_.num_bulbs  # h7046.ksy bulb_record
_.kelvin_again  # h7046.ksy sends a white's temperature twice

overwrite_confirmed  # existing automations still pass it to apply_custom_effect

_.__call__  # model folders call the shared menus and operations with their options
_.not_above  # Studio gets every field of a fill parameter
_.not_below
_.line_width
_.density
_.unknown_first  # generated breathing programme writer
_.unknown_second  # generated breathing programme writer
_.unknown_head  # generated breathing programme writer
_.len_programme  # generated breathing programme writer
