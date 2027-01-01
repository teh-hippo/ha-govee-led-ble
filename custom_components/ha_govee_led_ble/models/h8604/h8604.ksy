meta:
  id: h8604
  title: Govee H8604 BLE protocol
  endian: le
  -builds-messages: true
  imports:
  - ../../protocol/blocks/framing
  - ../../protocol/blocks/dreamview
  - ../../protocol/blocks/shared_values
  - ../../protocol/blocks/standard_commands
  - ../../protocol/blocks/standard_queries
  - ../../protocol/blocks/standard_status
  - ../../protocol/blocks/dreamview_module
  - ../../protocol/blocks/lamp_reports
  - ../../protocol/blocks/power_on
  - ../../protocol/blocks/video_settings
  - ../../protocol/blocks/selectors
  - ../../protocol/blocks/upload
  - ../../protocol/blocks/effect_bodies
doc: An HDMI sync box that matches connected lighting to the colours on screen.
enums:
  command_op:
    1: power
    4: brightness
    5: multi
    48: strip_direction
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
          effect_bodies::upload_subtype::paint_diy: paint_diy
          effect_bodies::upload_subtype::palette_scene: palette_scene
          effect_bodies::upload_subtype::palette_diy: palette_diy
          effect_bodies::upload_subtype::graffiti_scene: graffiti_scene_body
          effect_bodies::upload_subtype::layered_effect: layered_effect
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
          command_op::dreamview_module: command
          command_op::power: power_cmd
          command_op::brightness: brightness_cmd
          command_op::multi: multi
          command_op::power_on_behaviour: setting
          command_op::relative_brightness: relative_brightness
          command_op::display_setting: display_setting
          command_op::gradual: flag_cmd
          command_op::strip_direction: control_value
          command_op::hdmi_box_light: hdmi_box_light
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
          standard_commands::multi_sub::static: static_cmd
          standard_commands::multi_sub::video: selector
          standard_commands::multi_sub::diy: diy_selector
          standard_commands::multi_sub::music: music_command
          standard_commands::multi_sub::scene: scene_with_music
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
        - standard_queries::domain::strip_direction
        - standard_queries::domain::segments
        - standard_queries::domain::wifi_hardware
    - id: body
      size: 17
      type:
        switch-on: domain
        cases:
          standard_queries::domain::dreamview_module: query
          standard_queries::domain::colour_mode: colour_mode_query_body
          standard_queries::domain::relative_brightness: relative_brightness_query
          standard_queries::domain::display_setting: display_setting_query
          standard_queries::domain::hardware: part_info_query
          standard_queries::domain::power_on_behaviour: query_body
          standard_queries::domain::segments: segment_query_body(4)
          _: zero_body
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
        - standard_status::domain::strip_direction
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
          standard_status::domain::relative_brightness: standard_status::relative_brightness_reply
          standard_status::domain::display_setting: display_setting_state
          standard_status::domain::hardware: device_info
          standard_status::domain::wifi_firmware: version_reply
          standard_status::domain::physical_ic_count: physical_ic_count_reply
          standard_status::domain::power_on_behaviour: power_on_reply
          standard_status::domain::gradual: standard_status_flag_reply
          standard_status::domain::strip_direction: control_value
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
        - standard_status::colour_mode::music_indicator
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
          standard_status::colour_mode::music_indicator: mode_indicator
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
        - video_settings::display_setting_id::hdr_calibration
    - id: len
      type: u1
    - id: payload
      size: len
      type:
        switch-on: setting
        cases:
          video_settings::display_setting_id::hdmi_input: hdmi_input
          video_settings::display_setting_id::video_saturation: saturation
          video_settings::display_setting_id::video_sensitivity: saturation
          video_settings::display_setting_id::colour_calibration: colour_calibration
          video_settings::display_setting_id::black_border: black_border
          video_settings::display_setting_id::hdmi_blank_screen: hdmi_blank_screen
          video_settings::display_setting_id::hdr_calibration: hdr_calibration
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
        - video_settings::display_setting_id::hdr_calibration
    - id: zeros
      type: u1
      valid: 0
      repeat: eos
  command:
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
            'dreamview_module::selector::switch': switch_write
            'dreamview_module::selector::brightness': member_level
            'dreamview_module::selector::same_brightness': flag
            'dreamview_module::selector::members': member_connection
            'dreamview_module::selector::saturation': flag
            'dreamview_module::selector::sample': sample
            'dreamview_module::selector::sound': sound
  switch_write:
    seq:
      - id: value
        type: u1
      - id: group_id
        contents: [1]
      - id: unknown_tail
        size-eos: true
  member_level:
    doc: Sets one position's brightness; position 0 is the lamp itself, or the whole group with one brightness.
    seq:
      - id: level
        type: u1
      - id: position
        type: u1
      - id: unknown_tail
        size-eos: true
  flag:
    doc: DreamView off (0) or on (1); also saturation as a percentage.
    seq:
      - id: value
        type: u1
      - id: unknown_tail
        size-eos: true
  member_connection:
    doc: Connects or disconnects one member, numbered from 0 in group order.
    seq:
      - id: member
        type: u1
      - id: connected
        type: u1
      - id: unknown_tail
        size-eos: true
  sample:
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
  sound:
    seq:
      - id: is_on
        type: u1
      - id: softness
        type: u1
      - id: unknown_tail
        size-eos: true
  power_cmd:
    seq:
      - id: is_on
        type: u1
  brightness_cmd:
    seq:
      - id: percent
        type: u1
        valid:
          max: 100
  static_cmd:
    seq:
      - id: static_sub
        type: u1
        enum: standard_commands::static_sub
        valid:
          any-of:
            - standard_commands::static_sub::colour
            - standard_commands::static_sub::brightness
            - standard_commands::static_sub::show_upload
            - standard_commands::static_sub::levels
            - standard_commands::static_sub::grouped_colours
      - id: static_body
        size: 15
        type:
          switch-on: static_sub
          cases:
            'standard_commands::static_sub::colour': static_colour
            'standard_commands::static_sub::brightness': static_brightness
            'standard_commands::static_sub::show_upload': static_show_upload
            'standard_commands::static_sub::levels': static_levels
            'standard_commands::static_sub::grouped_colours': static_grouped_colours
  static_grouped_colours:
    doc: Four consecutive sections; groups count from 1, and places past the last section hold zeros.
    seq:
      - id: group
        type: u1
        valid:
          min: 1
      - id: colours
        type: shared_values::rgb
        repeat: expr
        repeat-expr: 4
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  static_colour:
    doc: >
      A Kelvin write carries constant white as its direct RGB; the device stores the preview colour as the rendered companion.
    seq:
      - id: rgb_direct
        type: shared_values::rgb
      - id: kelvin
        type: u2be
      - id: rgb_preview
        type: shared_values::rgb
      - id: mask
        type: segment_mask
        size-eos: true
  segment_mask:
    doc: >
      Least-significant-bit-first selection of logical segments, little endian over every byte the body has left; a lamp with
      few segments leaves the high bytes zero.
    seq:
      - id: bits
        size-eos: true
  static_levels:
    doc: >
      The level of each section in order, or a group number from 1 and then the levels of that group.
      Places past the last section hold zeros.
    seq:
      - id: values
        type: u1
        repeat: eos
  static_show_upload:
    doc: Show the section colours just sent.
    seq:
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  static_brightness:
    doc: >
      Segment-relative brightness, not the level of a white colour-temperature mode. It compounds with master brightness.
    seq:
      - id: percent
        type: u1
      - id: mask
        type: segment_mask
        size-eos: true
  selector:
    seq:
      - id: reserved
        contents: [0]
      - id: effect
        type: u1
        valid:
          any-of: [8, 9]
      - id: saturation
        type: u1
      - id: sound_effects
        type: u1
        valid:
          max: 1
      - id: source
        contents: [2]
      - id: softness
        type: u1
  diy_selector:
    seq:
      - id: code
        type: u2le
  scene_with_music:
    seq:
      - id: code
        type: u2le
      - id: music_code
        doc: Zero when scene audio is disabled.
        type: u2le
      - id: unknown_tail
        size-eos: true
  setting:
    seq:
      - id: selector
        type: u1
        enum: power_on::request
        valid: power_on::request::state
      - id: state
        type: u1
        enum: power_on::power_on_state
        valid:
          in-enum: true
      - id: unknown_tail
        size: 15
  relative_brightness:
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
  hdmi_input:
    seq:
      - id: port
        type: u1
        valid:
          min: 1
          max: 4
  saturation:
    seq:
      - id: level
        type: u1
        valid:
          min: 1
          max: 100
  colour_calibration:
    seq:
      - id: levels
        type: u1
        repeat: eos
        valid:
          max: 100
  black_border:
    doc: >
      Whether picture borders are ignored. The reply's preceding length byte is not used to locate this value; an invalid
      boolean cannot confirm a setting.
    seq:
      - id: is_on
        type: u1
        valid:
          max: 1
  hdr_calibration:
    doc: Starts the lamp's own calibration; it takes no value.
  hdmi_blank_screen:
    seq:
      - id: is_on
        type: u1
        valid:
          max: 1
      - id: seconds
        type: u2
  control_value:
    doc: Installation diagrams one to four as the settings page shows them, written 3, 4, 2 and 5.
    seq:
      - id: value
        type: u1
      - id: unknown_tail
        size-eos: true
  flag_cmd:
    doc: Boolean register body; byte 0 carries 0 or 1 and the remaining bytes are zero.
    seq:
      - id: value
        type: u1
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  hdmi_box_light:
    seq:
      - id: enabled
        type: u1
        valid:
          max: 1
      - id: brightness
        type: u1
        valid:
          min: 1
      - id: manual
        type: u1
        valid:
          max: 1
      - id: selection
        type: u1
        valid:
          expr: manual == 0 or (_ >= 1 and _ <= 10)
      - id: tail
        size-eos: true
  query:
    seq:
      - id: setting
        type: u1
        enum: dreamview_module::selector
        valid:
          in-enum: true
      - id: group_id
        contents: [1]
        if: setting == dreamview_module::selector::switch
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
  colour_mode_query_body:
    seq:
      - id: selector
        type: u1
        enum: standard_queries::colour_request
        valid:
          in-enum: true
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
  relative_brightness_query:
    seq:
      - id: selector
        contents: [0x01]
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
  part_info_query:
    instances:
      light_status:
        value: selector == 8
    seq:
      - id: selector
        type: u1
        valid:
          any-of: [3, 8]
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
  query_body:
    seq:
      - id: selector
        type: u1
        enum: power_on::request
        valid:
          in-enum: true
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
  segment_query_body:
    doc: Selects one of the model's segment reply groups.
    params:
      - id: group_count
        type: u1
    seq:
      - id: group
        type: u1
        valid:
          min: 1
          max: group_count
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
  zero_body:
    seq:
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
  paint_diy:
    doc: Painted DIY body (upload subtype 3).
    seq:
      - id: effect
        type: u1
        enum: effect_bodies::paint_effect
      - id: speed
        type: u1
      - id: brightness
        type: u1
      - id: background
        type: shared_values::rgb
      - id: num_groups
        type: u1
      - id: groups
        type: paint_group
        repeat: expr
        repeat-expr: num_groups
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  paint_group:
    seq:
      - id: num_segment_indices
        type: u1
      - id: fill
        type: shared_values::rgb
      - id: segment_indices
        type: u1
        repeat: expr
        repeat-expr: num_segment_indices
  palette_scene:
    doc: Type-1 catalogue scene body (upload subtype 1).
    seq:
      - id: brightness_flag
        type: b1
      - id: layout
        type: b3
        doc: >
          Packed colour stride, layout and brightness flag. Only layout 0 is accepted: parser support alone does not show that
          this lamp applies layout 1.
      - id: unknown_flag
        type: b1
      - id: colour_stride
        type: b3
        valid:
          expr: 'layout <= 1 and (colour_stride == 3 or (layout == 1 and colour_stride == 5))'
      - id: num_steps
        type: u1
      - id: steps
        type:
          switch-on: layout
          cases:
            0: palette_step
            1: palette_step_inline_colour
        repeat: expr
        repeat-expr: num_steps
      - id: num_palette
        type: u1
        if: layout == 0
      - id: palette
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_palette
        if: layout == 0
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  palette_step:
    seq:
      - id: colour
        type: shared_values::rgb
      - id: value
        type: u2
  palette_step_inline_colour:
    seq:
      - id: param
        type: palette_step
      - id: colour
        type: shared_values::rgb
      - id: unknown_step_tail
        type: u2
        if: _parent.colour_stride == 5
  palette_diy:
    doc: Single-family (family != 0xff) and combined-family DIY bodies (upload subtype 4).
    seq:
      - id: family
        type: u1
        enum: effect_bodies::diy_family
      - id: body
        type:
          switch-on: family
          cases:
            'effect_bodies::diy_family::combined': combined_diy
            'effect_bodies::diy_family::strike': strike_diy
            _: single_diy
  combined_diy:
    seq:
      - id: style
        type: u1
      - id: speed
        type: u1
      - id: len_palette
        type: u1
        valid:
          expr: _ % 3 == 0
      - id: palette
        type: diy_palette
        size: len_palette
      - id: seqlen
        type: u1
        valid:
          expr: _ % 2 == 0
      - id: pairs
        type: family_style
        repeat: expr
        repeat-expr: seqlen / 2
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  diy_palette:
    seq:
      - id: colours
        type: shared_values::rgb
        repeat: eos
  family_style:
    seq:
      - id: family
        type: u1
      - id: style
        type: u1
  strike_diy:
    seq:
      - id: speed
        type: u1
        valid:
          max: 100
      - id: len_palette
        type: u1
        valid:
          expr: _ % 3 == 0 and _ <= 24
      - id: palette
        type: diy_palette
        size: len_palette
      - id: parameter_min
        type: u1
        valid: 20
      - id: parameter_max
        type: u1
        valid: 80
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  single_diy:
    seq:
      - id: style
        type: u1
      - id: speed
        type: u1
      - id: len_palette
        type: u1
        valid:
          expr: _ % 3 == 0
      - id: palette
        type: diy_palette
        size: len_palette
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  graffiti_scene_body:
    seq:
      - id: unknown_header
        size: 6
      - id: num_records
        type: u1
      - id: records
        type: graffiti_scene_record
        repeat: expr
        repeat-expr: num_records
      - id: trailing
        size-eos: true
  graffiti_scene_record:
    doc: >
      The reference checks each record's length byte but does not check the end of the final record. Keep the remaining bytes
      when its length overruns.
    seq:
      - id: len_record
        type: u1
      - id: record
        size: '(len_record + 3 < _io.size - _io.pos) ? len_record + 3 : _io.size - _io.pos'
  layered_effect:
    instances:
      header_size:
        value: sizeof<u1>
    doc: >
      Layer-record container used by type-2 catalogue scenes and by Workshop uploads. Both use upload subtype 2.
    seq:
      - id: num_records
        type: u1
      - id: records
        type: layer_record
        repeat: expr
        repeat-expr: num_records
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  layer_record:
    instances:
      encoded_size:
        value: sizeof<u1> + len_body
    seq:
      - id: len_body
        type: u1
      - id: body
        type: effect_layer
        size: len_body
  effect_layer:
    instances:
      encoded_size:
        value: 17 + num_brightness_blocks * sizeof<brightness_block> + num_palette * sizeof<shared_values::rgb> + excess.size
    seq:
      - id: applied_area
        type: applied_area
      - id: selection
        type: layer_selection
      - id: layer_flags
        type: layer_flags
      - id: num_brightness_blocks
        type: u1
      - id: brightness_blocks
        type: brightness_block
        repeat: expr
        repeat-expr: num_brightness_blocks
      - id: distribution
        type: distribution
      - id: colour_speed
        type: u1
      - id: colour_retention
        type: u1
      - id: num_palette
        type: u1
      - id: palette
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_palette
      - id: selected_area_movement
        type: movement
      - id: overall_movement
        type: movement
      - id: priority
        type: u1
      - id: excess
        size-eos: true
  applied_area:
    doc: >
      Width 0 is the canonical encoding for width 10; 0x00 and 0xa0 are therefore both full width at index 0 but stay byte-distinct
      and must round-trip unchanged.
    seq:
      - id: width_tenths
        type: b4
      - id: start_tenths
        type: b4
        doc: Zero-based area index.
  layer_selection:
    seq:
      - id: select_type
        type: u1
        enum: shared_values::select_type
      - id: parameters
        type:
          switch-on: select_type
          cases:
            'shared_values::select_type::segment': quantity_selection
            'shared_values::select_type::select_ic_continuously': quantity_selection
            'shared_values::select_type::select_ic_randomly': random_selection
            'shared_values::select_type::customize_segment': custom_selection
            _: unknown_selection
  quantity_selection:
    seq:
      - id: quantity
        type: u2be
  random_selection:
    seq:
      - id: maximum
        type: u1
      - id: minimum
        type: u1
  custom_selection:
    seq:
      - id: piece_ics
        type: u1
      - id: gap_ics
        type: u1
  unknown_selection:
    seq:
      - id: parameters
        size: 2
  layer_flags:
    doc: 'Brightness algorithm 0..2 and brightness type 0..3; other values are preserved.'
    seq:
      - id: brightness_algorithm
        type: b4
      - id: unknown_type_high
        type: b2
      - id: brightness_gradient
        type: b1
      - id: unknown_type_low
        type: b1
  brightness_block:
    seq:
      - id: scope_start
        type: u1
      - id: scope_end
        type: u1
      - id: order
        type: u1
        enum: shared_values::brightness_order
      - id: speed
        type: u1
      - id: brightest_retention
        type: u1
      - id: darkest_retention
        type: u1
  distribution:
    seq:
      - id: backwards
        type: b1
      - id: unknown_extensions
        type: b3
      - id: method
        type: b4
        doc: A colour_distribution value; other values are preserved.
  movement:
    seq:
      - id: flags
        type: movement_flags
      - id: interval
        type: u1
      - id: speed
        type: u1
  movement_flags:
    seq:
      - id: unknown_high
        type: b3
      - id: enabled
        type: b1
      - id: unknown_middle
        type: b1
      - id: enter_exit_effect
        type: b1
      - id: direction
        type: b2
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
        - video_settings::display_setting_id::hdr_calibration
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
          video_settings::display_setting_id::hdr_calibration: hdr_calibration_reply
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
  mode_indicator:
    seq:
      - id: unknown_tail
        size-eos: true
  static_reply:
    seq:
      - id: sub
        type: u1
      - id: kelvin
        type: s2be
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
      - id: raw_sensitivity
        type: u1
      - id: style
        type: u1
      - id: unread
        type: u1
      - id: colour_flag
        type: u1
      - id: rgb
        type: shared_values::rgb
        if: has_fixed_colour
      - id: unknown_tail
        size-eos: true
    instances:
      sensitivity:
        value: 'raw_sensitivity > 99 ? 99 : raw_sensitivity'
      has_fixed_colour:
        value: colour_flag == 1
  version_reply:
    seq:
      - id: text_bytes
        size-eos: true
  hdmi_input_reply:
    seq:
      - id: port
        type: u1
      - id: connected
        type: b4
      - id: reserved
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
  hdr_calibration_reply:
    doc: The saturation and colour levels the calibration chose.
    seq:
      - id: saturation
        type: u1
      - id: levels
        type: u1
        repeat: expr
        repeat-expr: 4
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
        type: s1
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
            'lamp_reports::detail_kind::hdmi_input': hdmi_input_report
    instances:
      switches:
        value: body
        if: kind == lamp_reports::detail_kind::light_status
  hdmi_input_report:
    doc: Sent when the selected or connected HDMI inputs change, laid out as the setting's own reply.
    seq:
      - id: len
        type: u1
      - id: port
        type: u1
      - id: connected
        type: b4
      - id: reserved
        type: b4
      - id: unknown_tail
        size-eos: true
  light_status_reply:
    seq:
      - id: unknown_flags
        type: b7
      - id: is_on
        type: b1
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
