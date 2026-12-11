"""Vulture whitelist: names that look unused but are called or read by something vulture cannot see.

Checked by `make check`, so new dead code fails the build. Vulture matches by name, so an entry also hides any other
unused symbol with that name: prefer deleting code over adding an entry, and give every entry a reason.
"""

# --- Home Assistant calls these by name ---
CONFIG_SCHEMA  # __init__.py
async_setup  # __init__.py
async_migrate_entry  # __init__.py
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
_._async_update_data  # coordinator.py
_._async_migrate_func  # studio/store.py
PARALLEL_UPDATES  # light.py
_._attr_device_info  # entity.py
_._attr_unique_id  # light.py
_._attr_min_color_temp_kelvin  # light.py
_._attr_max_color_temp_kelvin  # light.py
_._attr_supported_color_modes  # light.py
_.supported_features  # light.py
_.extra_state_attributes  # light.py
_.extra_restore_state_data  # light.py
_.async_entity_id_changed  # light.py, HA 2026.11 entity-id change opt-in
old_entity_id  # light.py, part of that hook's signature
_.async_turn_on  # light.py
_.async_turn_off  # light.py
_.async_set_segment_color  # light.py, entity service registered by name in services.py
_.async_set_segment_color_temp  # light.py, entity service
_.async_set_segment_brightness  # light.py, entity service
_.async_set_dreamview_switch  # light.py, entity service
_.async_set_dreamview_saturation  # light.py, entity service
_.async_set_dreamview_video_settings  # light.py, entity service
_.async_set_dreamview_sound_effects  # light.py, entity service
_.async_set_dreamview_same_brightness  # light.py, entity service
_.async_set_dreamview_member_brightness  # light.py, entity service
_.async_set_dreamview_member_connect  # light.py, entity service
overwrite_confirmed  # light.py, apply_custom_effect field accepted for compatibility
_._attr_translation_key  # select.py
_._attr_options  # select.py, sensor.py
_._attr_entity_registry_visible_default  # select.py
_._attr_entity_registry_enabled_default  # select.py
_.current_option  # select.py
_.async_select_option  # select.py
_.native_value  # sensor.py, number.py
_._attr_mode  # number.py
_._attr_native_min_value  # number.py
_.native_max_value  # number.py
_._attr_native_step  # number.py
_._attr_native_unit_of_measurement  # number.py
_.async_set_native_value  # number.py

# --- Model evidence: read by reviewers and tests/models/check.py ---
_.mirrors  # models/vocab.py

# --- Kaitai fields: set on a generated object, then read by its serializer ---
_.num_records  # protocol/writers/effect_bodies.py
_.num_brightness_blocks
_.scope_start
_.scope_end
_.brightest_retention
_.darkest_retention
_.num_palette
_.padding
_.num_groups
_.num_steps  # protocol/writers scene serializer
_.num_segment_indices
_.segment_indices
_.len_palette
_.seqlen
_.backwards  # protocol/writers/effect_bodies.py _fit
_.brightness_algorithm
_.is_calm  # protocol/writers/early_commands.py music_selector
_.static_sub  # protocol/writers/standard_commands.py
_.rgb_preview
_.unknown_tail
_.style
_.dynamic
_.has_fixed_colour
_.selector  # protocol/writers/standard_queries.py
_.zeros
_.manual  # protocol/writers/video_settings.py
_.num_edges
_.marker  # protocol/writers/native_bodies.py; generated body serializer
_.num_layers
_.num_backgrounds
_.num_colours
_.num_points
_.num_indices
_.len_payload
_.trailing

# --- Effect authoring fields projected from dataclasses into saved JSON ---
_.start_tenths
_.param_1
_.param_2
_.distance
_.enter_exit
_.change_speed
_.scope_high
_.scope_low
_.default_style  # models/authoring.py; read by tests that construct samples from model specs
_.default_speed
_.default_brightness
_.default_colours
templates  # studio/projection.py; catalogue-template contract consumed by tests

# --- Pytest hooks and fixtures are found by name ---
pytest_sessionstart
pytest_unconfigure
hass_config_dir
auto_enable_custom_integrations
enable_custom_integrations
synthetic_models
enable_bluetooth
quick_reads
_lamp_in_range
_registered
tz

# --- Model data read through generic projection ---
_.colour_modes
_.default_colour_mode
STANDARD_MUSIC_MODES
EARLY_GRADUAL_QUERY  # models/vocab.py; query callable for models and tests
POWER_ON_QUERY_2  # models/vocab.py; query callable for models and tests

# --- Kaitai generated classes and fake clients expose these through their generated/runtime protocols ---
_._dirty
_.write_back_handler
_._invalidate_is_success
_.is_connected
