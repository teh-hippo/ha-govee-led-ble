meta:
  id: h6099
  title: Govee H6099 BLE protocol
  endian: le
  imports:
    - ../../protocol/blocks/framing
    - ../../protocol/blocks/standard_commands
    - ../../protocol/blocks/standard_queries
    - ../../protocol/blocks/standard_status
    - ../../protocol/blocks/lamp_reports
    - ../../protocol/blocks/dreamview_module
    - ../../protocol/blocks/selectors
    - ../../protocol/blocks/segment_page
    - ../../protocol/blocks/command_ack
    - ../../protocol/blocks/upload
    - ../../protocol/blocks/effect_bodies
    - ../../protocol/blocks/power_on
    - ../../protocol/blocks/camera_controls
    - ../../protocol/blocks/video_settings
doc: A TV backlight that uses a camera to match the colours on screen.
enums:
  command_op:
    0x01: power
    0x04: brightness
    0x05: multi
    0x30: strip_direction
    0x31: camera_position
    0x41: power_on_behaviour
    0x60: dreamview_module
    0xa3: gradual
    0xa9: display_setting
    0xae: relative_brightness
types:
  write:
    seq:
      - id: header
        type: u1
        enum: framing::prefix
        valid:
          any-of: [framing::prefix::command, framing::prefix::query, framing::prefix::byte_index_upload]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            'framing::prefix::command': command_write
            'framing::prefix::query': status_query
            'framing::prefix::byte_index_upload': upload::frame_body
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
          any-of: [framing::prefix::query, framing::prefix::command, framing::prefix::byte_index_upload, framing::prefix::report]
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
        enum: command_op
        valid:
          in-enum: true
      - id: body
        size: 17
        type:
          switch-on: opcode
          cases:
            'command_op::power': standard_commands::power_cmd
            'command_op::brightness': standard_commands::brightness_cmd
            'command_op::multi': multi
            'command_op::dreamview_module': dreamview_module::command
            'command_op::strip_direction': camera_controls::control_value
            'command_op::camera_position': camera_controls::control_value
            'command_op::power_on_behaviour': power_on::setting
            'command_op::gradual': standard_commands::flag_cmd
            'command_op::display_setting': display_setting
            'command_op::relative_brightness': relative_brightness
  display_setting:
    seq:
      - id: setting
        type: u1
        enum: video_settings::display_setting_id
        valid:
          any-of:
            - video_settings::display_setting_id::white_balance_position
            - video_settings::display_setting_id::blank_screen
            - video_settings::display_setting_id::black_border
      - id: len
        type: u1
        valid: 'setting == video_settings::display_setting_id::blank_screen ? 6 : 1'
      - id: payload
        size: len
        type:
          switch-on: setting
          cases:
            'video_settings::display_setting_id::white_balance_position': video_settings::white_balance_position
            'video_settings::display_setting_id::blank_screen': video_settings::blank_screen
            'video_settings::display_setting_id::black_border': video_settings::black_border
      - id: unknown_tail
        size-eos: true
  relative_brightness:
    seq:
      - id: selector
        contents: [0x01]
      - id: num_edges
        type: u1
        valid: 4
      - id: edges
        type: u1
        valid:
          min: 1
          max: 100
        repeat: expr
        repeat-expr: num_edges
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
            - standard_commands::multi_sub::diy
            - standard_commands::multi_sub::music
            - standard_commands::multi_sub::scene
            - standard_commands::multi_sub::static
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            'standard_commands::multi_sub::video': selectors::picture_capture_video_selector
            'standard_commands::multi_sub::diy': selectors::diy_selector
            'standard_commands::multi_sub::music': selectors::music_selector
            'standard_commands::multi_sub::scene': selectors::scene_with_music
            'standard_commands::multi_sub::static': standard_commands::static_cmd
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
            - standard_queries::domain::wifi_firmware
            - standard_queries::domain::physical_ic_count
            - standard_queries::domain::power_on_behaviour
            - standard_queries::domain::gradual
            - standard_queries::domain::segments
            - standard_queries::domain::camera_position
            - standard_queries::domain::dreamview_module
            - standard_queries::domain::strip_direction
            - standard_queries::domain::camera_status
            - standard_queries::domain::display_setting
            - standard_queries::domain::relative_brightness
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_queries::domain::colour_mode': standard_queries::colour_mode_query_body
            'standard_queries::domain::hardware': standard_queries::hardware_query_body
            'standard_queries::domain::power_on_behaviour': power_on::query_body
            'standard_queries::domain::dreamview_module': dreamview_module::query
            'standard_queries::domain::segments': standard_queries::segment_query_body(4)
            'standard_queries::domain::display_setting': display_setting_query
            'standard_queries::domain::relative_brightness': video_settings::relative_brightness_query
            _: standard_queries::zero_body
  display_setting_query:
    seq:
      - id: setting
        type: u1
        enum: video_settings::display_setting_id
        valid:
          any-of:
            - video_settings::display_setting_id::white_balance_position
            - video_settings::display_setting_id::blank_screen
            - video_settings::display_setting_id::black_border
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
            - standard_status::domain::wifi_firmware
            - standard_status::domain::physical_ic_count
            - standard_status::domain::power_on_behaviour
            - standard_status::domain::gradual
            - standard_status::domain::segments
            - standard_status::domain::camera_position
            - standard_status::domain::dreamview_module
            - standard_status::domain::strip_direction
            - standard_status::domain::camera_status
            - standard_status::domain::display_setting
            - standard_status::domain::relative_brightness
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::power': standard_status::power_body
            'standard_status::domain::brightness': standard_status::brightness_body
            'standard_status::domain::colour_mode': colour_mode
            'standard_status::domain::firmware': standard_status::version_body
            'standard_status::domain::hardware': standard_status::hardware_version_body
            'standard_status::domain::wifi_firmware': standard_status::version_body
            'standard_status::domain::physical_ic_count': standard_status::physical_ic_count_body
            'standard_status::domain::power_on_behaviour': power_on::reply_body
            'standard_status::domain::gradual': standard_status::flag_body
            'standard_status::domain::segments': segment_page(segment_count, segment_group_size, false)
            'standard_status::domain::camera_position': camera_controls::control_value
            'standard_status::domain::dreamview_module': dreamview_module::reply
            'standard_status::domain::strip_direction': camera_controls::control_value
            'standard_status::domain::camera_status': camera_controls::camera_state
            'standard_status::domain::display_setting': display_setting_state
            'standard_status::domain::relative_brightness': video_settings::relative_brightness
  display_setting_state:
    seq:
      - id: setting
        type: u1
        enum: video_settings::display_setting_id
        valid:
          any-of:
            - video_settings::display_setting_id::white_balance_position
            - video_settings::display_setting_id::blank_screen
            - video_settings::display_setting_id::black_border
      - id: len
        type: u1
      - id: payload
        size: 'setting == video_settings::display_setting_id::blank_screen ? len : 1'
        type:
          switch-on: setting
          cases:
            'video_settings::display_setting_id::white_balance_position': video_settings::white_balance_position_state
            'video_settings::display_setting_id::blank_screen': video_settings::blank_screen
            'video_settings::display_setting_id::black_border': video_settings::black_border
      - id: unknown_tail
        size-eos: true
  colour_mode:
    seq:
      - id: mode
        type: u1
        enum: standard_status::colour_mode
        valid:
          any-of:
            - standard_status::colour_mode::video
            - standard_status::colour_mode::static
            - standard_status::colour_mode::scene
            - standard_status::colour_mode::diy
            - standard_status::colour_mode::music
      - id: mode_body
        size: 16
        type:
          switch-on: mode
          cases:
            'standard_status::colour_mode::video': selectors::picture_capture_video_state
            'standard_status::colour_mode::static': standard_status::static_mode
            'standard_status::colour_mode::scene': standard_status::scene_mode
            'standard_status::colour_mode::diy': standard_status::diy_mode
            'standard_status::colour_mode::music': selectors::music_selector
  upload_body:
    seq:
      - id: header
        type: upload::header
      - id: subtype
        type: u1
        enum: effect_bodies::upload_subtype
        valid:
          any-of:
            - effect_bodies::upload_subtype::palette_scene
            - effect_bodies::upload_subtype::paint_diy
            - effect_bodies::upload_subtype::palette_diy
            - effect_bodies::upload_subtype::music_body
            - effect_bodies::upload_subtype::layered_effect
      - id: body
        size-eos: true
        type:
          switch-on: subtype
          cases:
            'effect_bodies::upload_subtype::palette_scene': effect_bodies::palette_scene
            'effect_bodies::upload_subtype::paint_diy': effect_bodies::paint_diy
            'effect_bodies::upload_subtype::palette_diy': effect_bodies::palette_diy
            'effect_bodies::upload_subtype::music_body': effect_bodies::music_body
            'effect_bodies::upload_subtype::layered_effect': effect_bodies::layered_effect
