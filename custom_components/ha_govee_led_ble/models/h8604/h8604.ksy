meta:
  id: h8604
  title: Govee H8604 BLE protocol
  endian: le
  imports:
  - ../../protocol/blocks/framing
  - ../../protocol/blocks/dreamview
  - ../../protocol/blocks/shared_values
  - ../../protocol/blocks/standard_commands
  - ../../protocol/blocks/standard_queries
  - ../../protocol/blocks/standard_status
  - ../../protocol/blocks/dreamview_module
  - ../../protocol/blocks/lamp_reports
  - ../../protocol/blocks/segment_page
  - ../../protocol/blocks/power_on
  - ../../protocol/blocks/video_settings
  - ../../protocol/blocks/selectors
  - ../../protocol/blocks/upload
  - ../../protocol/blocks/effect_bodies
  - ../../protocol/blocks/hdmi_video
  - ../../protocol/blocks/part_info
doc: An HDMI sync box that matches connected lighting to the colours on screen.
enums:
  command_op:
    1: power
    4: brightness
    5: multi
    96: dreamview_module
    65: power_on_behaviour
    174: relative_brightness
    169: display_setting
    163: gradual
    182: hdmi_box_light
types:
  upload_body:
    seq:
    - id: header
      type: upload::header
    - id: subtype
      type: u1
      enum: effect_bodies::upload_subtype
      valid:
        any-of:
        - effect_bodies::upload_subtype::paint_diy
        - effect_bodies::upload_subtype::palette_scene
        - effect_bodies::upload_subtype::palette_diy
        - effect_bodies::upload_subtype::graffiti_scene
        - effect_bodies::upload_subtype::layered_effect
    - id: body
      size-eos: true
      type:
        switch-on: subtype
        cases:
          effect_bodies::upload_subtype::paint_diy: effect_bodies::paint_diy
          effect_bodies::upload_subtype::palette_scene: effect_bodies::palette_scene
          effect_bodies::upload_subtype::palette_diy: effect_bodies::palette_diy
          effect_bodies::upload_subtype::graffiti_scene: effect_bodies::graffiti_scene_body
          effect_bodies::upload_subtype::layered_effect: effect_bodies::layered_effect
  write:
    seq:
    - id: header
      type: u1
      enum: framing::prefix
      valid:
        any-of:
        - framing::prefix::command
        - framing::prefix::query
        - framing::prefix::byte_index_upload
    - id: body
      size: 18
      type:
        switch-on: header
        cases:
          'framing::prefix::command': command_write
          'framing::prefix::byte_index_upload': upload::frame_body
          'framing::prefix::query': status_query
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
        any-of:
        - framing::prefix::query
        - framing::prefix::command
        - framing::prefix::report
        - framing::prefix::byte_index_upload
    - id: body
      size: 18
      type:
        switch-on: header
        cases:
          'framing::prefix::query': status_reply(segment_count, segment_group_size)
          'framing::prefix::report': lamp_reports_reply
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
          command_op::dreamview_module: dreamview_module::command
          command_op::power: standard_commands::power_cmd
          command_op::brightness: standard_commands::brightness_cmd
          command_op::multi: multi
          command_op::power_on_behaviour: power_on::setting
          command_op::relative_brightness: video_settings::relative_brightness
          command_op::display_setting: display_setting
          command_op::gradual: standard_commands::flag_cmd
          command_op::hdmi_box_light: video_settings::hdmi_box_light
  multi:
    seq:
    - id: sub
      type: u1
      enum: standard_commands::multi_sub
      valid:
        any-of:
        - standard_commands::multi_sub::static
        - standard_commands::multi_sub::video
        - standard_commands::multi_sub::diy
        - standard_commands::multi_sub::music
        - standard_commands::multi_sub::scene
    - id: sub_body
      size: 16
      type:
        switch-on: sub
        cases:
          standard_commands::multi_sub::static: standard_commands::static_cmd
          standard_commands::multi_sub::video: hdmi_video::selector
          standard_commands::multi_sub::diy: selectors::diy_selector
          standard_commands::multi_sub::music: music_command
          standard_commands::multi_sub::scene: selectors::scene_with_music
  status_query:
    seq:
    - id: domain
      type: u1
      enum: standard_queries::domain
      valid:
        any-of:
        - standard_queries::domain::dreamview_module
        - standard_queries::domain::power
        - standard_queries::domain::brightness
        - standard_queries::domain::colour_mode
        - standard_queries::domain::firmware
        - standard_queries::domain::hardware
        - standard_queries::domain::wifi_firmware
        - standard_queries::domain::physical_ic_count
        - standard_queries::domain::power_on_behaviour
        - standard_queries::domain::relative_brightness
        - standard_queries::domain::display_setting
        - standard_queries::domain::gradual
        - standard_queries::domain::segments
        - standard_queries::domain::wifi_hardware
    - id: body
      size: 17
      type:
        switch-on: domain
        cases:
          standard_queries::domain::dreamview_module: dreamview_module::query
          standard_queries::domain::colour_mode: standard_queries::colour_mode_query_body
          standard_queries::domain::relative_brightness: video_settings::relative_brightness_query
          standard_queries::domain::display_setting: display_setting_query
          standard_queries::domain::hardware: part_info::query
          standard_queries::domain::power_on_behaviour: power_on::query_body
          standard_queries::domain::segments: standard_queries::segment_query_body(4)
          _: standard_queries::zero_body
  music_command:
    doc: Energetic carries only its sensitivity. The rest add a style and an optional fixed colour.
    seq:
      - id: mode_id
        type: u1
        enum: selectors::music_mode
      - id: sensitivity
        type: u1
        valid:
          max: 99
      - id: style
        type: u1
        valid:
          max: 1
        if: has_settings
      - id: zero
        contents: [0]
        if: has_settings
      - id: has_fixed_colour
        type: u1
        valid:
          max: 1
        if: has_settings
      - id: rgb
        type: shared_values::rgb
        if: has_settings
    instances:
      has_settings:
        value: mode_id != selectors::music_mode::energetic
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
        - standard_status::domain::dreamview_module
        - standard_status::domain::power
        - standard_status::domain::brightness
        - standard_status::domain::colour_mode
        - standard_status::domain::firmware
        - standard_status::domain::hardware
        - standard_status::domain::wifi_firmware
        - standard_status::domain::physical_ic_count
        - standard_status::domain::power_on_behaviour
        - standard_status::domain::relative_brightness
        - standard_status::domain::display_setting
        - standard_status::domain::gradual
        - standard_status::domain::segments
        - standard_status::domain::wifi_hardware
    - id: body
      size: 17
      type:
        switch-on: domain
        cases:
          standard_status::domain::power: power_reply
          standard_status::domain::brightness: brightness_reply
          standard_status::domain::dreamview_module: dreamview_module_reply
          standard_status::domain::colour_mode: colour_mode
          standard_status::domain::firmware: version_reply
          standard_status::domain::relative_brightness: relative_brightness_reply
          standard_status::domain::display_setting: display_setting_state
          standard_status::domain::hardware: device_info
          standard_status::domain::wifi_firmware: version_reply
          standard_status::domain::physical_ic_count: physical_ic_count_reply
          standard_status::domain::power_on_behaviour: power_on_reply
          standard_status::domain::gradual: standard_status_flag_reply
          standard_status::domain::segments: segment_page_reply(segment_count, segment_group_size)
          standard_status::domain::wifi_hardware: version_reply
  colour_mode:
    seq:
    - id: mode
      type: u1
      enum: standard_status::colour_mode
      valid:
        any-of:
        - standard_status::colour_mode::static
        - standard_status::colour_mode::scene
        - standard_status::colour_mode::diy
        - standard_status::colour_mode::music
        - standard_status::colour_mode::video
    - id: mode_body
      size: 16
      type:
        switch-on: mode
        cases:
          standard_status::colour_mode::static: static_reply
          standard_status::colour_mode::scene: scene_reply
          standard_status::colour_mode::diy: diy_reply
          standard_status::colour_mode::music: music_reply
          standard_status::colour_mode::video: video_state
  device_info:
    seq:
    - id: selector
      type: u1
      valid:
        any-of: [3, 8]
    - id: text_bytes
      size-eos: true
      if: selector == 3
    - id: prefix
      size: 2
      if: selector == 8
    - id: box_light
      type: hdmi_box_light_reply
      if: selector == 8
    - id: tail
      size-eos: true
  video_state:
    seq:
    - id: source
      type: u1
    - id: effect
      type: u1
    - id: saturation
      type: u1
    - id: sound_effects
      type: u1
    - id: reserved
      type: u1
    - id: softness
      type: u1
    - id: unknown_tail
      size-eos: true
  display_setting:
    seq:
    - id: setting
      type: u1
      enum: video_settings::display_setting_id
      valid:
        any-of:
        - video_settings::display_setting_id::hdmi_input
        - video_settings::display_setting_id::video_saturation
        - video_settings::display_setting_id::video_sensitivity
        - video_settings::display_setting_id::colour_calibration
        - video_settings::display_setting_id::black_border
        - video_settings::display_setting_id::hdmi_blank_screen
    - id: len
      type: u1
    - id: payload
      size: len
      type:
        switch-on: setting
        cases:
          video_settings::display_setting_id::hdmi_input: video_settings::hdmi_input
          video_settings::display_setting_id::video_saturation: video_settings::saturation
          video_settings::display_setting_id::video_sensitivity: video_settings::saturation
          video_settings::display_setting_id::colour_calibration: video_settings::colour_calibration
          video_settings::display_setting_id::black_border: video_settings::black_border
          video_settings::display_setting_id::hdmi_blank_screen: video_settings::hdmi_blank_screen
    - id: zeros
      type: u1
      valid: 0
      repeat: eos
  display_setting_query:
    seq:
    - id: setting
      type: u1
      enum: video_settings::display_setting_id
      valid:
        any-of:
        - video_settings::display_setting_id::hdmi_input
        - video_settings::display_setting_id::video_saturation
        - video_settings::display_setting_id::video_sensitivity
        - video_settings::display_setting_id::colour_calibration
        - video_settings::display_setting_id::black_border
        - video_settings::display_setting_id::hdmi_blank_screen
    - id: zeros
      type: u1
      valid: 0
      repeat: eos
  display_setting_state:
    seq:
    - id: setting
      type: u1
      enum: video_settings::display_setting_id
      valid:
        any-of:
        - video_settings::display_setting_id::hdmi_input
        - video_settings::display_setting_id::video_saturation
        - video_settings::display_setting_id::video_sensitivity
        - video_settings::display_setting_id::colour_calibration
        - video_settings::display_setting_id::black_border
        - video_settings::display_setting_id::hdmi_blank_screen
    - id: len
      type: u1
    - id: payload
      size: len
      type:
        switch-on: setting
        cases:
          video_settings::display_setting_id::hdmi_input: hdmi_input_reply
          video_settings::display_setting_id::video_saturation: saturation_reply
          video_settings::display_setting_id::video_sensitivity: saturation_reply
          video_settings::display_setting_id::colour_calibration: colour_calibration_reply
          video_settings::display_setting_id::black_border: black_border_reply
          video_settings::display_setting_id::hdmi_blank_screen: hdmi_blank_screen_reply
    - id: unknown_tail
      size-eos: true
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
            'dreamview_module::selector::switch': flag_reply
            'dreamview_module::selector::brightness': levels_reply
            'dreamview_module::selector::same_brightness': flag_reply
            'dreamview_module::selector::members': connections_reply
            'dreamview_module::selector::saturation': flag_reply
            'dreamview_module::selector::sample': sample_reply
            'dreamview_module::selector::sound': sound_reply
  flag_reply:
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
    seq:
      - id: mode_id
        type: u1
        enum: selectors::music_mode
      - id: sensitivity
        type: u1
      - id: style
        type: u1
      - id: unread
        type: u1
      - id: has_fixed_colour
        type: u1
      - id: rgb
        type: shared_values::rgb
      - id: unknown_tail
        size-eos: true
  version_reply:
    seq:
      - id: text_bytes
        size-eos: true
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
  hdmi_input_reply:
    seq:
      - id: port
        type: u1
      - id: reserved
        type: b4
      - id: connected
        type: b4
  saturation_reply:
    seq:
      - id: level
        type: u1
  colour_calibration_reply:
    seq:
      - id: levels
        type: u1
        repeat: eos
  black_border_reply:
    doc: >
      Whether picture borders are ignored. The reply's preceding length byte is not used to locate this value; an invalid
      boolean cannot confirm a setting.
    seq:
      - id: is_on
        type: u1
  hdmi_blank_screen_reply:
    seq:
      - id: is_on
        type: u1
      - id: seconds
        type: u2
  hdmi_box_light_reply:
    seq:
      - id: enabled
        type: u1
      - id: brightness
        type: u1
      - id: manual
        type: u1
      - id: selection
        type: u1
      - id: tail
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
  standard_status_flag_reply:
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
  lamp_reports_reply:
    doc: |
      What the lamp sends unasked after a change.
    seq:
      - id: report
        type: u1
        enum: lamp_reports::report
        valid:
          any-of:
            - lamp_reports::report::brightness
            - lamp_reports::report::detail
      - id: body
        size-eos: true
        type:
          switch-on: report
          cases:
            'lamp_reports::report::brightness': lamp_reports_brightness_reply
            'lamp_reports::report::detail': detail_reply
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
