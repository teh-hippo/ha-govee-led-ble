meta:
  id: h6099
  title: Govee H6099 BLE protocol
  endian: le
  imports:
    - ../../protocol/blocks/framing
    - ../../protocol/blocks/dreamview
    - ../../protocol/blocks/shared_values
    - ../../protocol/blocks/standard_commands
    - ../../protocol/blocks/standard_queries
    - ../../protocol/blocks/standard_status
    - ../../protocol/blocks/lamp_reports
    - ../../protocol/blocks/dreamview_module
    - ../../protocol/blocks/selectors
    - ../../protocol/blocks/segment_page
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
            'framing::prefix::report': with_dreamview_reply
            _: ack_reply(header.to_i)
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
            'standard_status::domain::power': power_reply
            'standard_status::domain::brightness': brightness_reply
            'standard_status::domain::colour_mode': colour_mode
            'standard_status::domain::firmware': version_reply
            'standard_status::domain::hardware': hardware_version_reply
            'standard_status::domain::wifi_firmware': version_reply
            'standard_status::domain::physical_ic_count': physical_ic_count_reply
            'standard_status::domain::power_on_behaviour': power_on_reply
            'standard_status::domain::gradual': flag_reply
            'standard_status::domain::segments': segment_page_reply(segment_count, segment_group_size)
            'standard_status::domain::camera_position': control_value_reply
            'standard_status::domain::dreamview_module': dreamview_module_reply
            'standard_status::domain::strip_direction': control_value_reply
            'standard_status::domain::camera_status': camera_reply
            'standard_status::domain::display_setting': display_setting_state
            'standard_status::domain::relative_brightness': relative_brightness_reply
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
            'video_settings::display_setting_id::white_balance_position': white_balance_position_reply
            'video_settings::display_setting_id::blank_screen': blank_screen_reply
            'video_settings::display_setting_id::black_border': black_border_reply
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
            'standard_status::colour_mode::video': picture_capture_video_reply
            'standard_status::colour_mode::static': static_reply
            'standard_status::colour_mode::scene': scene_reply
            'standard_status::colour_mode::diy': diy_reply
            'standard_status::colour_mode::music': music_reply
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
  power_reply:
    doc: Only the first byte is power.
    seq:
      - id: is_on
        type: u1
      - id: unknown_tail
        size-eos: true
  brightness_reply:
    doc: Only the first byte is the level.
    seq:
      - id: percent
        type: u1
      - id: unknown_tail
        size-eos: true
  picture_capture_video_reply:
    doc: Signed reported parameters stay raw; the fixed byte is not interpreted or validated.
    seq:
      - id: source
        type: s1
      - id: capture_region
        type: s1
      - id: saturation
        type: s1
      - id: sound_effects
        type: s1
      - id: unknown_fixed
        type: u1
      - id: softness
        type: s1
      - id: unknown_tail
        size-eos: true
  static_reply:
    seq:
      - id: sub
        type: u1
      - id: kelvin
        type: u2be
      - id: unknown_tail
        size-eos: true
  scene_reply:
    seq:
      - id: scene_id
        type: u2le
      - id: unknown_tail
        size-eos: true
  diy_reply:
    doc: The reference reads a signed number. Keep its unsigned wire identity for comparison with outgoing selectors.
    seq:
      - id: signed_code
        type: s2le
      - id: unknown_tail
        size-eos: true
    instances:
      code:
        value: signed_code & 0xffff
  music_reply:
    doc: >
      Modes with an uploaded body report only the mode and sensitivity. The others add a style, and a colour when the fixed-colour
      flag is not zero.
    seq:
      - id: mode_id
        type: u1
        enum: selectors::music_mode
      - id: sensitivity
        type: u1
      - id: style
        type: u1
        if: has_inline_style
      - id: has_fixed_colour
        type: u1
        if: has_inline_style
      - id: rgb
        type: shared_values::rgb
        if: has_inline_style and has_fixed_colour != 0
    instances:
      has_inline_style:
        value: >-
          mode_id == selectors::music_mode::rhythm or mode_id == selectors::music_mode::spectrum or mode_id == selectors::music_mode::energetic
          or mode_id == selectors::music_mode::rolling or mode_id == selectors::music_mode::dynamic or mode_id == selectors::music_mode::soft
  version_reply:
    seq:
      - id: text_bytes
        size-eos: true
  hardware_version_reply:
    seq:
      - id: prefix
        contents: [0x03]
      - id: text_bytes
        size-eos: true
  physical_ic_count_reply:
    seq:
      - id: count
        type: s2be
      - id: unknown_tail
        size-eos: true
  power_on_reply:
    seq:
      - id: unknown_prefix
        type: u1
      - id: state
        type: u1
        enum: power_on::power_on_state
      - id: unknown_tail
        size-eos: true
  flag_reply:
    doc: Only the first byte is the value.
    seq:
      - id: value
        type: u1
      - id: unknown_tail
        size-eos: true
  segment_page_reply:
    doc: |
      Brightness and colour by segment. A page can have more slots than segments;
      the unused bytes are kept but never read as segments.
    params:
      - id: segment_count
        type: u1
      - id: group_size
        type: u1
    seq:
      - id: group
        type: u1
        valid:
          min: 1
          max: (segment_count + group_size - 1) / group_size
      - id: segments
        type: segment_record_reply
        repeat: expr
        repeat-expr: num_segments
      - id: unused
        doc: Bytes of the slots without a segment, zero or not.
        type: u1
        repeat: expr
        repeat-expr: (4 - num_segments) * 4
    instances:
      num_segments:
        doc: Meaningful record count, independent of unused wire slots and record values.
        value: 'group * group_size <= segment_count ? group_size : segment_count - (group - 1) * group_size'
  segment_record_reply:
    seq:
      - id: brightness
        type: u1
      - id: colour
        type: shared_values::rgb
  control_value_reply:
    doc: Strip direction clockwise (0) or anticlockwise (1); camera at the top (0) or bottom (1); gradient off (0) or on (1).
    seq:
      - id: value
        type: u1
      - id: unknown_tail
        size-eos: true
  dreamview_module_reply:
    seq:
      - id: setting
        type: u1
        enum: dreamview_module::selector
        valid:
          in-enum: true
      - id: body
        size-eos: true
        type:
          switch-on: setting
          cases:
            'dreamview_module::selector::switch': dreamview_flag_reply
            'dreamview_module::selector::brightness': levels_reply
            'dreamview_module::selector::same_brightness': dreamview_flag_reply
            'dreamview_module::selector::members': connections_reply
            'dreamview_module::selector::saturation': dreamview_flag_reply
            'dreamview_module::selector::sample': sample_reply
            'dreamview_module::selector::sound': sound_reply
  dreamview_flag_reply:
    doc: DreamView off (0) or on (1); also saturation as a percentage.
    seq:
      - id: value
        type: u1
      - id: unknown_tail
        size-eos: true
  levels_reply:
    doc: Brightness by position; position 0 is the lamp itself, then each member in group order.
    seq:
      - id: level
        type: u1
        repeat: eos
  connections_reply:
    doc: One byte per member slot, in group order; zero means not connected.
    seq:
      - id: connected
        type: u1
        repeat: expr
        repeat-expr: 10
      - id: unknown_tail
        size-eos: true
  sample_reply:
    doc: Which part of the picture the members follow, and for what content.
    seq:
      - id: area
        type: u1
        enum: dreamview::sample_area
      - id: content
        type: u1
        enum: dreamview::sample_content
      - id: unknown_tail
        size-eos: true
  sound_reply:
    seq:
      - id: is_on
        type: u1
      - id: softness
        type: u1
      - id: unknown_tail
        size-eos: true
  camera_reply:
    doc: Whether the camera is connected and one the lamp can use. Only healthy has been seen on a lamp.
    seq:
      - id: status
        type: u1
        enum: camera_controls::camera_status
      - id: unknown_tail
        size-eos: true
  white_balance_position_reply:
    doc: The raw position; a value outside the writable scale stays unknown.
    seq:
      - id: position
        type: u1
  blank_screen_reply:
    doc: Whether a blank screen turns the strip off, how blank is detected, and each detection's delay.
    seq:
      - id: is_on
        type: u1
      - id: detection
        type: u1
        enum: video_settings::blank_screen_detection
      - id: low_brightness_seconds
        type: u2
      - id: same_tone_seconds
        type: u2
  black_border_reply:
    doc: >
      Whether picture borders are ignored. The reply's preceding length byte is not used to locate this value; an invalid
      boolean cannot confirm a setting.
    seq:
      - id: is_on
        type: u1
  relative_brightness_reply:
    doc: Brightness of each screen edge, as a percentage of the strip's.
    seq:
      - id: selector
        contents: [0x01]
      - id: num_edges
        type: u1
      - id: edges
        type: u1
        repeat: expr
        repeat-expr: num_edges
      - id: unknown_tail
        size-eos: true
  with_dreamview_reply:
    seq:
      - id: report
        type: u1
        enum: lamp_reports::report
        valid:
          any-of:
            - lamp_reports::report::brightness
            - lamp_reports::report::detail
            - lamp_reports::report::members
            - lamp_reports::report::dreamview
      - id: body
        size-eos: true
        type:
          switch-on: report
          cases:
            'lamp_reports::report::brightness': lamp_reports_brightness_reply
            'lamp_reports::report::detail': detail_reply
            'lamp_reports::report::members': members_reply
            'lamp_reports::report::dreamview': dreamview_report_reply
  lamp_reports_brightness_reply:
    seq:
      - id: value
        doc: As the model's brightness reply carries it.
        type: u1
      - id: unknown_tail
        size-eos: true
  detail_reply:
    seq:
      - id: kind
        type: u1
        enum: lamp_reports::detail_kind
      - id: body
        size-eos: true
        type:
          switch-on: kind
          cases:
            'lamp_reports::detail_kind::light_status': light_status_reply
  light_status_reply:
    seq:
      - id: unknown_flags
        type: b7
      - id: is_on
        type: b1
      - id: parts
        doc: On a lamp with parts, each part's state by its part number; on other lamps nothing reads these bytes.
        type: part_status_reply
        repeat: eos
  part_status_reply:
    seq:
      - id: unknown_flags
        type: b7
      - id: enabled
        type: b1
  members_reply:
    doc: Each DreamView member's connection, one byte per slot in group order; zero means not connected.
    seq:
      - id: connected
        type: u1
        repeat: expr
        repeat-expr: 10
      - id: unknown_tail
        size-eos: true
  dreamview_report_reply:
    seq:
      - id: kind
        type: u1
        enum: lamp_reports::dreamview_kind
      - id: is_on
        type: u1
        if: kind == lamp_reports::dreamview_kind::switch
      - id: unknown_tail
        size-eos: true
  ack_reply:
    params:
      - id: protocol
        type: u1
    seq:
      - id: opcode
        type: u1
      - id: unknown_upload_prefix
        type: u1
        if: is_upload and (opcode == effect_bodies::upload_subtype::music_body.to_i or opcode == effect_bodies::upload_subtype::native_layers.to_i)
      - id: module_setting
        doc: A module command (DreamView's 0x60) echoes its setting before the status, as the reference matches it.
        type: u1
        if: protocol == framing::prefix::command.to_i and opcode == standard_commands::command_op::dreamview_module.to_i
      - id: status
        type: u1
      - id: unknown_tail
        size-eos: true
    instances:
      is_upload:
        value: protocol == framing::prefix::byte_index_upload.to_i
      is_success:
        value: status == 0
      template_status:
        doc: Absolute byte 3 when byte 2 is a template upload prefix.
        value: unknown_tail[0]
        if: is_upload and opcode == effect_bodies::upload_subtype::layered_effect.to_i
      template_success:
        value: template_status == 0
        if: is_upload and opcode == effect_bodies::upload_subtype::layered_effect.to_i
