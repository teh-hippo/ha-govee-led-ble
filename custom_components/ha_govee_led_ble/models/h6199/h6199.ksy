meta:
  id: h6199
  title: Govee H6199 BLE protocol
  endian: le
  imports:
    - ../../protocol/blocks/framing
    - ../../protocol/blocks/standard_commands
    - ../../protocol/blocks/standard_queries
    - ../../protocol/blocks/standard_status
    - ../../protocol/blocks/lamp_reports
    - ../../protocol/blocks/selectors
    - ../../protocol/blocks/segment_page
    - ../../protocol/blocks/colour_segment_page
    - ../../protocol/blocks/command_ack
    - ../../protocol/blocks/upload
    - ../../protocol/blocks/early_upload
    - ../../protocol/blocks/early_commands
    - ../../protocol/blocks/video_settings
    - ../../protocol/blocks/camera_controls
    - ../../protocol/blocks/dreamview
    - ../../protocol/blocks/effect_bodies
doc: A TV backlight that uses a camera to match the colours on screen.
types:
  write:
    seq:
      - id: header
        type: u1
        enum: framing::prefix
        valid:
          any-of: [framing::prefix::command, framing::prefix::query, framing::prefix::byte_index_upload, framing::prefix::early_upload]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            'framing::prefix::command': command_write
            'framing::prefix::query': status_query
            'framing::prefix::byte_index_upload': upload::frame_body
            'framing::prefix::early_upload': early_upload::frame_body
      - id: checksum
        type: u1
  notify:
    params:
      - id: segment_count
        type: u1
      - id: segment_group_size
        type: u1
    seq:
      - id: header
        type: u1
        enum: framing::prefix
        valid:
          any-of: [framing::prefix::query, framing::prefix::command, framing::prefix::byte_index_upload, framing::prefix::early_upload, framing::prefix::report]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            'framing::prefix::query': status_reply(segment_count, segment_group_size)
            'framing::prefix::report': lamp_reports::with_dreamview
            _: command_ack::ack(header.to_i)
      - id: checksum
        type: u1
  command_write:
    seq:
      - id: opcode
        type: u1
        enum: standard_commands::command_op
        valid:
          any-of:
            - standard_commands::command_op::power
            - standard_commands::command_op::brightness
            - standard_commands::command_op::multi
            - standard_commands::command_op::display_setting
            - standard_commands::command_op::relative_brightness
            - standard_commands::command_op::strip_direction
            - standard_commands::command_op::camera_position
            - standard_commands::command_op::gradual
            - standard_commands::command_op::dreamview
            - standard_commands::command_op::dreamview_members
            - standard_commands::command_op::dreamview_brightness
            - standard_commands::command_op::dreamview_saturation
            - standard_commands::command_op::dreamview_sample
            - standard_commands::command_op::dreamview_sound
            - standard_commands::command_op::dreamview_module
      - id: body
        size: 17
        type:
          switch-on: opcode
          cases:
            'standard_commands::command_op::power': standard_commands::power_cmd
            'standard_commands::command_op::brightness': early_commands::brightness_register
            'standard_commands::command_op::multi': multi
            'standard_commands::command_op::display_setting': display_setting
            'standard_commands::command_op::relative_brightness': video_settings::relative_brightness
            'standard_commands::command_op::strip_direction': camera_controls::control_value
            'standard_commands::command_op::camera_position': camera_controls::control_value
            'standard_commands::command_op::gradual': camera_controls::control_value
            'standard_commands::command_op::dreamview': dreamview::flag
            'standard_commands::command_op::dreamview_members': dreamview::member_connection
            'standard_commands::command_op::dreamview_brightness': dreamview::member_level
            'standard_commands::command_op::dreamview_saturation': dreamview::flag
            'standard_commands::command_op::dreamview_sample': dreamview::sample
            'standard_commands::command_op::dreamview_sound': dreamview::sound
            'standard_commands::command_op::dreamview_module': dreamview::module_state
  display_setting:
    seq:
      - id: setting
        type: u1
        enum: video_settings::display_setting_id
        valid:
          any-of:
            - video_settings::display_setting_id::white_balance
            - video_settings::display_setting_id::whole_relative_brightness
            - video_settings::display_setting_id::blank_screen
      - id: len
        type: u1
      - id: payload
        size: len
        type:
          switch-on: setting
          cases:
            'video_settings::display_setting_id::white_balance': video_settings::white_balance
            'video_settings::display_setting_id::whole_relative_brightness': video_settings::whole_relative_brightness
            'video_settings::display_setting_id::blank_screen': video_settings::blank_screen
      - id: unknown_tail
        size-eos: true
  multi:
    seq:
      - id: sub
        type: u1
        enum: standard_commands::multi_sub
        valid:
          any-of:
            - standard_commands::multi_sub::video
            - standard_commands::multi_sub::scene
            - standard_commands::multi_sub::diy
            - standard_commands::multi_sub::music
            - standard_commands::multi_sub::static
            - standard_commands::multi_sub::early_static_colour
            - standard_commands::multi_sub::early_music
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            'standard_commands::multi_sub::video': video_command
            'standard_commands::multi_sub::scene': selectors::scene_with_music
            'standard_commands::multi_sub::diy': selectors::diy_selector
            'standard_commands::multi_sub::music': selectors::music_selector
            'standard_commands::multi_sub::static': standard_commands::static_cmd
            'standard_commands::multi_sub::early_static_colour': early_commands::static_colour
            'standard_commands::multi_sub::early_music': early_commands::music_selector
  video_command:
    doc: >
      Every setting travels together, so an edit repeats the others as the lamp reported them. The fields repeated
      unchanged carry no limit here; what a user may ask for is limited by the model's video contract.
    seq:
      - id: capture
        doc: Part of the screen (0) or the whole screen (1).
        type: u1
      - id: source
        type: u1
        enum: selectors::video_source
        valid:
          any-of: [selectors::video_source::movie, selectors::video_source::game]
      - id: saturation
        type: u1
        valid:
          min: 1
          max: 100
      - id: sound_effects
        type: u1
        valid:
          max: 1
      - id: softness
        type: u1
      - id: brightness
        doc: A brightness for the whole strip in video mode; lamps that do not offer it keep what they report.
        type: u1
      - id: padding
        size: 10
  status_query:
    seq:
      - id: domain
        type: u1
        enum: standard_queries::domain
        valid:
          any-of:
            - standard_queries::domain::power
            - standard_queries::domain::brightness
            - standard_queries::domain::colour_mode
            - standard_queries::domain::firmware
            - standard_queries::domain::hardware
            - standard_queries::domain::segments
            - standard_queries::domain::colour_segments
            - standard_queries::domain::strip_direction
            - standard_queries::domain::camera_position
            - standard_queries::domain::camera_status
            - standard_queries::domain::gradual
            - standard_queries::domain::wifi_hardware
            - standard_queries::domain::wifi_firmware
            - standard_queries::domain::display_setting
            - standard_queries::domain::relative_brightness
            - standard_queries::domain::dreamview_members
            - standard_queries::domain::dreamview_brightness
            - standard_queries::domain::dreamview_saturation
            - standard_queries::domain::dreamview_sample
            - standard_queries::domain::dreamview_sound
            - standard_queries::domain::dreamview
            - standard_queries::domain::dreamview_module
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_queries::domain::power': standard_queries::zero_body
            'standard_queries::domain::brightness': standard_queries::zero_body
            'standard_queries::domain::colour_mode': standard_queries::colour_mode_query_body
            'standard_queries::domain::firmware': standard_queries::zero_body
            'standard_queries::domain::hardware': standard_queries::hardware_query_body
            'standard_queries::domain::segments': standard_queries::segment_query_body(4)
            'standard_queries::domain::colour_segments': standard_queries::segment_query_body(4)
            'standard_queries::domain::strip_direction': standard_queries::zero_body
            'standard_queries::domain::camera_position': standard_queries::zero_body
            'standard_queries::domain::camera_status': standard_queries::zero_body
            'standard_queries::domain::gradual': standard_queries::zero_body
            'standard_queries::domain::wifi_hardware': standard_queries::zero_body
            'standard_queries::domain::wifi_firmware': standard_queries::zero_body
            'standard_queries::domain::display_setting': display_setting_query
            'standard_queries::domain::relative_brightness': video_settings::relative_brightness_query
            'standard_queries::domain::dreamview_members': standard_queries::zero_body
            'standard_queries::domain::dreamview_brightness': standard_queries::zero_body
            'standard_queries::domain::dreamview_saturation': standard_queries::zero_body
            'standard_queries::domain::dreamview_sample': standard_queries::zero_body
            'standard_queries::domain::dreamview_sound': standard_queries::zero_body
            'standard_queries::domain::dreamview': standard_queries::zero_body
            'standard_queries::domain::dreamview_module': dreamview::module_query
  display_setting_query:
    seq:
      - id: setting
        type: u1
        enum: video_settings::display_setting_id
        valid:
          any-of:
            - video_settings::display_setting_id::white_balance
            - video_settings::display_setting_id::whole_relative_brightness
            - video_settings::display_setting_id::blank_screen
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
  status_reply:
    params:
      - id: segment_count
        type: u1
      - id: segment_group_size
        type: u1
    seq:
      - id: domain
        type: u1
        enum: standard_status::domain
        valid:
          any-of:
            - standard_status::domain::power
            - standard_status::domain::brightness
            - standard_status::domain::colour_mode
            - standard_status::domain::firmware
            - standard_status::domain::hardware
            - standard_status::domain::segments
            - standard_status::domain::colour_segments
            - standard_status::domain::strip_direction
            - standard_status::domain::camera_position
            - standard_status::domain::camera_status
            - standard_status::domain::gradual
            - standard_status::domain::wifi_hardware
            - standard_status::domain::wifi_firmware
            - standard_status::domain::display_setting
            - standard_status::domain::relative_brightness
            - standard_status::domain::dreamview_members
            - standard_status::domain::dreamview_brightness
            - standard_status::domain::dreamview_saturation
            - standard_status::domain::dreamview_sample
            - standard_status::domain::dreamview_sound
            - standard_status::domain::dreamview
            - standard_status::domain::dreamview_module
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::power': standard_status::power_body
            'standard_status::domain::brightness': standard_status::brightness_body
            'standard_status::domain::colour_mode': colour_mode_reply
            'standard_status::domain::firmware': standard_status::version_body
            'standard_status::domain::hardware': standard_status::hardware_version_body
            'standard_status::domain::segments': segment_page(segment_count, segment_group_size, false)
            'standard_status::domain::colour_segments': colour_segment_page(segment_count, segment_group_size)
            'standard_status::domain::strip_direction': camera_controls::control_value
            'standard_status::domain::camera_position': camera_controls::control_value
            'standard_status::domain::camera_status': camera_controls::camera_state
            'standard_status::domain::gradual': camera_controls::control_value
            'standard_status::domain::wifi_hardware': standard_status::version_body
            'standard_status::domain::wifi_firmware': standard_status::version_body
            'standard_status::domain::display_setting': video_settings::display_setting_state
            'standard_status::domain::relative_brightness': video_settings::relative_brightness
            'standard_status::domain::dreamview_members': dreamview::connections
            'standard_status::domain::dreamview_brightness': dreamview::levels
            'standard_status::domain::dreamview_saturation': dreamview::flag
            'standard_status::domain::dreamview_sample': dreamview::sample
            'standard_status::domain::dreamview_sound': dreamview::sound
            'standard_status::domain::dreamview': dreamview::flag
            'standard_status::domain::dreamview_module': dreamview::module_state
  colour_mode_reply:
    doc: The modes this lamp reports. Any other mode is left opaque.
    seq:
      - id: mode
        type: u1
        enum: standard_status::colour_mode
      - id: mode_body
        size: 16
        type:
          switch-on: mode
          cases:
            'standard_status::colour_mode::video': video_reply
            'standard_status::colour_mode::static': standard_status::static_mode
            'standard_status::colour_mode::scene': standard_status::scene_mode
            'standard_status::colour_mode::diy': standard_status::diy_mode
            'standard_status::colour_mode::music': selectors::music_selector
            'standard_status::colour_mode::early_music': early_commands::music_reply
  video_reply:
    doc: Values as reported. Saturation is signed, and sound is on only for 1.
    seq:
      - id: capture
        type: u1
      - id: source
        type: u1
        enum: selectors::video_source
      - id: saturation
        type: s1
      - id: sound_effects
        type: u1
      - id: softness
        type: u1
      - id: brightness
        type: u1
      - id: unread
        size-eos: true
  upload_body:
    doc: A reassembled upload, including its zero padding to whole frames.
    seq:
      - id: header
        type: upload::header
      - id: subtype
        type: u1
        enum: effect_bodies::upload_subtype
        valid:
          any-of:
            - effect_bodies::upload_subtype::palette_scene
            - effect_bodies::upload_subtype::layered_effect
            - effect_bodies::upload_subtype::palette_diy
      - id: body
        size-eos: true
        type:
          switch-on: subtype
          cases:
            'effect_bodies::upload_subtype::palette_scene': effect_bodies::palette_scene
            'effect_bodies::upload_subtype::layered_effect': effect_bodies::layered_effect
            'effect_bodies::upload_subtype::palette_diy': effect_bodies::palette_diy
  early_upload_body:
    seq:
      - id: palette
        type: effect_bodies::early_palette(effect_bodies::destination_policy::fixed)
