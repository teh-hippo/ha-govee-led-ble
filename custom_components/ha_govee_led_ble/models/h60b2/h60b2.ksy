meta:
  id: h60b2
  title: Govee H60B2 BLE protocol
  -builds-messages: true
  imports:
    - ../../protocol/blocks/framing
    - ../../protocol/blocks/shared_values
    - ../../protocol/blocks/effect_bodies
    - ../../protocol/blocks/lamp_reports
    - ../../protocol/blocks/power_on
    - ../../protocol/blocks/standard_commands
    - ../../protocol/blocks/standard_queries
    - ../../protocol/blocks/standard_status
    - ../../protocol/blocks/upload
    - ../../protocol/blocks/dreamview_module
doc: A floor lamp with three adjustable light heads.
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
            'command_op::power': power_cmd
            'command_op::brightness': brightness_cmd
            'command_op::multi': multi
            'command_op::indexed_enable': enable
            'command_op::power_on_behaviour': setting
            'command_op::dreamview_module': music_group_command
        valid:
          expr: 'opcode != command_op::indexed_enable or _.as<enable>.part <= 2'
  multi:
    seq:
      - id: sub
        type: u1
        enum: standard_commands::multi_sub
        valid:
          any-of:
            - standard_commands::multi_sub::scene
            - standard_commands::multi_sub::music
            - standard_commands::multi_sub::diy
            - standard_commands::multi_sub::static
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            'standard_commands::multi_sub::scene': scene_with_music
            'standard_commands::multi_sub::music': music_selector
            'standard_commands::multi_sub::diy': saved_diy
            'standard_commands::multi_sub::static': static_cmd
  music_selector:
    seq:
      - id: mode
        type: u1
        enum: heads_mode
        valid:
          in-enum: true
      - id: sensitivity
        type: u1
      - id: padding
        type: zero_body
  saved_diy:
    seq:
      - id: code
        type: u2le
        valid:
          min: 1
          max: 240
      - id: padding
        type: zero_body
  music_group_command:
    seq:
      - id: setting
        type: u1
        enum: dreamview_module::selector
        valid:
          any-of:
            - dreamview_module::selector::switch
            - dreamview_module::selector::brightness
            - dreamview_module::selector::same_brightness
            - dreamview_module::selector::members
      - id: body
        size-eos: true
        type:
          switch-on: setting
          cases:
            'dreamview_module::selector::brightness': music_group_level
            'dreamview_module::selector::members': music_group_connection
            _: music_group_flag
  music_group_query:
    seq:
      - id: setting
        type: u1
        enum: dreamview_module::selector
        valid:
          any-of:
            - dreamview_module::selector::switch
            - dreamview_module::selector::brightness
            - dreamview_module::selector::same_brightness
            - dreamview_module::selector::members
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
  music_group_reply:
    seq:
      - id: setting
        type: u1
        enum: dreamview_module::selector
        valid:
          any-of:
            - dreamview_module::selector::switch
            - dreamview_module::selector::brightness
            - dreamview_module::selector::same_brightness
            - dreamview_module::selector::members
      - id: body
        size-eos: true
        type:
          switch-on: setting
          cases:
            'dreamview_module::selector::brightness': music_group_levels
            'dreamview_module::selector::members': music_group_connections
            _: music_group_flag
  music_group_report:
    doc: The group was switched on or off elsewhere.
    seq:
      - id: kind
        type: u1
        enum: lamp_reports::dreamview_kind
      - id: is_on
        type: u1
        if: kind == lamp_reports::dreamview_kind::switch
      - id: unknown_tail
        size-eos: true
  music_group_flag:
    seq:
      - id: value
        type: u1
      - id: unknown_tail
        size-eos: true
  music_group_level:
    doc: Sets one position's brightness; position 0 is the lamp itself, or the whole group with one brightness.
    seq:
      - id: level
        type: u1
      - id: position
        type: u1
      - id: unknown_tail
        size-eos: true
  music_group_connection:
    doc: Connects or disconnects one member, numbered from 0 in group order.
    seq:
      - id: member
        type: u1
      - id: connected
        type: u1
      - id: unknown_tail
        size-eos: true
  music_group_levels:
    doc: Brightness by position; position 0 is the lamp itself, then each member in group order.
    seq:
      - id: level
        type: u1
        repeat: eos
  music_group_connections:
    doc: One byte per member slot, in group order; zero means not connected.
    seq:
      - id: connected
        type: u1
        repeat: expr
        repeat-expr: 10
      - id: unknown_tail
        size-eos: true
  status_query:
    seq:
      - id: domain
        type: u1
        enum: standard_queries::domain
        valid:
          any-of:
            - standard_queries::domain::indexed_parts
            - standard_queries::domain::power
            - standard_queries::domain::brightness
            - standard_queries::domain::colour_mode
            - standard_queries::domain::power_on_behaviour
            - standard_queries::domain::segments
            - standard_queries::domain::firmware
            - standard_queries::domain::hardware
            - standard_queries::domain::dreamview_module
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_queries::domain::indexed_parts': zero_body
            'standard_queries::domain::power': zero_body
            'standard_queries::domain::brightness': zero_body
            'standard_queries::domain::colour_mode': mode_query
            'standard_queries::domain::power_on_behaviour': power_on_query
            'standard_queries::domain::segments': segment_query_body(1)
            'standard_queries::domain::firmware': zero_body
            'standard_queries::domain::hardware': hardware_query_body
            'standard_queries::domain::dreamview_module': music_group_query
  mode_query:
    seq:
      - id: selector
        contents: [1]
      - id: padding
        type: zero_body
  power_on_query:
    seq:
      - id: selector
        contents: [0]
      - id: padding
        type: zero_body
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
          any-of: [framing::prefix::command, framing::prefix::query, framing::prefix::byte_index_upload, framing::prefix::report]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            'framing::prefix::query': status_reply(segment_count, segment_group_size)
            'framing::prefix::report': report
            _: ack_reply(header.to_i)
      - id: checksum
        type: u1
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
            - standard_status::domain::indexed_parts
            - standard_status::domain::power
            - standard_status::domain::brightness
            - standard_status::domain::colour_mode
            - standard_status::domain::power_on_behaviour
            - standard_status::domain::segments
            - standard_status::domain::firmware
            - standard_status::domain::hardware
            - standard_status::domain::dreamview_module
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::indexed_parts': flags_reply(3)
            'standard_status::domain::power': power_reply
            'standard_status::domain::brightness': brightness_reply
            'standard_status::domain::colour_mode': colour_mode
            'standard_status::domain::power_on_behaviour': power_on_reply
            'standard_status::domain::segments': segment_page_reply(segment_count, segment_group_size)
            'standard_status::domain::firmware': version_reply
            'standard_status::domain::hardware': payload_version_reply
            'standard_status::domain::dreamview_module': music_group_reply
  power_reply:
    seq:
      - id: value
        type: u1
      - id: unknown_tail
        size-eos: true
    instances:
      is_on:
        value: value == 1
  colour_mode:
    seq:
      - id: selector
        type: u1
        enum: read_mode
        valid:
          in-enum: true
      - id: mode_body
        size: 16
        type:
          switch-on: selector
          cases:
            'read_mode::scene': scene_reply
            'read_mode::diy': diy_reply
            'read_mode::rhythm_flag_music': standard_status::floor_music_reply(99)
            'read_mode::music': standard_status::floor_music_reply(99)
            'read_mode::big_endian_static': static_mode
            'read_mode::static': static_mode
            'read_mode::music_indicator': external_music
    instances:
      mode:
        value: 'selector == read_mode::big_endian_static ? read_mode::static : selector'
  static_mode:
    seq:
      - id: sub
        type: u1
      - id: temperature
        type: s2be
    instances:
      kelvin:
        value: 'temperature > 0 ? temperature : 0'
  external_music:
    seq:
      - id: external_id
        type: u2le
      - id: sensitivity
        type: u1
  report:
    seq:
      - id: report
        type: u1
        enum: lamp_reports::report
        valid:
          any-of:
            - lamp_reports::report::brightness
            - lamp_reports::report::detail
            - lamp_reports::report::dreamview
      - id: body
        size: 17
        type:
          switch-on: report
          cases:
            'lamp_reports::report::brightness': lamp_reports_brightness_reply
            'lamp_reports::report::detail': packed_status_reply
            'lamp_reports::report::dreamview': music_group_report
  upload_body:
    seq:
      - id: header
        type: upload::header
      - id: subtype
        type: u1
        enum: effect_bodies::upload_subtype
        valid:
          any-of:
            - effect_bodies::upload_subtype::layered_effect
            - effect_bodies::upload_subtype::native_layers
            - effect_bodies::upload_subtype::music_body
      - id: body
        size-eos: true
        type:
          switch-on: subtype
          cases:
            'effect_bodies::upload_subtype::layered_effect': layered_effect
            'effect_bodies::upload_subtype::music_body': heads
            'effect_bodies::upload_subtype::native_layers': palette_upload
  palette_upload:
    seq:
      - id: body
        type: palette_body
      - id: padding
        type: zero_body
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
  scene_with_music:
    seq:
      - id: code
        type: u2le
      - id: music_code
        doc: Zero when scene audio is disabled.
        type: u2le
      - id: unknown_tail
        size-eos: true
  zero_body:
    seq:
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
  static_cmd:
    seq:
      - id: static_sub
        type: u1
        enum: standard_commands::static_sub
        valid:
          any-of:
            - standard_commands::static_sub::colour
            - standard_commands::static_sub::brightness
            - standard_commands::static_sub::levels
      - id: static_body
        size: 15
        type:
          switch-on: static_sub
          cases:
            'standard_commands::static_sub::colour': static_colour
            'standard_commands::static_sub::brightness': static_brightness
            'standard_commands::static_sub::levels': static_levels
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
  static_brightness:
    doc: >
      Segment-relative brightness, not the level of a white colour-temperature mode. It compounds with master brightness.
    seq:
      - id: percent
        type: u1
      - id: mask
        type: segment_mask
        size-eos: true
  enable:
    seq:
      - id: part
        type: u1
      - id: enabled
        type: u1
        valid:
          any-of: [0, 1]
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
  hardware_query_body:
    seq:
      - id: selector
        contents: [0x03]
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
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
  heads:
    seq:
      - id: mode
        type: u1
        enum: heads_mode
        valid:
          in-enum: true
      - id: num_palette
        type: u1
      - id: palette
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_palette
      - id: tail
        type:
          switch-on: mode
          cases:
            'heads_mode::stippling': empty
            'heads_mode::rhythm': style
            'heads_mode::hopping': base_brightness
            'heads_mode::colourful': empty
            'heads_mode::luminous': empty
            'heads_mode::rolling': empty
            'heads_mode::bloom': style
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  empty:
    seq: []
  style:
    seq:
      - id: style
        type: u1
        enum: music_style
        valid:
          in-enum: true
  base_brightness:
    seq:
      - id: base_colour
        type: shared_values::rgb
      - id: relative_brightness
        type: u1
  palette_body:
    meta:
      endian: le
    seq:
      - id: len_body
        type: u2
        doc: Counts only the bytes after the length field.
      - id: effect
        type: u1
        enum: palette_effect
        valid:
          in-enum: true
      - id: direction
        type: u1
        enum: palette_direction
        if: has_direction
        valid:
          in-enum: true
      - id: speed
        type: u1
      - id: num_colours
        type: u1
        valid:
          expr: _ >= 1 and len_body == body_size
      - id: colours
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_colours
    instances:
      body_size:
        value: '3 + (has_direction ? 1 : 0) + num_colours * sizeof<shared_values::rgb>'
      encoded_size:
        value: sizeof<u2> + len_body
      has_direction:
        value: effect == palette_effect::marquee or effect == palette_effect::bloom or effect ==
          palette_effect::rainbow
  flags_reply:
    params:
      - id: num_parts
        type: u1
    seq:
      - id: parts
        type: flag_reply
        repeat: expr
        repeat-expr: num_parts
      - id: unknown_tail
        size-eos: true
  flag_reply:
    seq:
      - id: value
        type: u1
    instances:
      enabled:
        value: value == 1
  brightness_reply:
    doc: Only the first byte is the level.
    seq:
      - id: percent
        type: u1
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
  power_on_reply:
    seq:
      - id: unknown_prefix
        type: u1
      - id: state
        type: u1
        enum: power_on::power_on_state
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
  version_reply:
    seq:
      - id: text_bytes
        size-eos: true
  payload_version_reply:
    seq:
      - id: version_bytes
        size-eos: true
  lamp_reports_brightness_reply:
    seq:
      - id: value
        doc: As the model's brightness reply carries it.
        type: u1
      - id: unknown_tail
        size-eos: true
  packed_status_reply:
    seq:
      - id: unknown_prefix
        type: u1
      - id: switches
        type: switches_reply
  switches_reply:
    seq:
      - id: unknown_flags
        type: b4
      - id: part_2
        type: b1
      - id: part_1
        type: b1
      - id: part_0
        type: b1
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
enums:
  palette_effect:
    0: gradient
    1: breathe
    2: jumping
    3: twinkle
    4: marquee
    5: gleam
    6: bloom
    7: rainbow
    8: graffiti
    9: dripping
  palette_direction:
    0x0d: up
    0x0e: down
  heads_mode:
    0x83: stippling
    0x4b: rhythm
    0x48: hopping
    0x63: colourful
    0x51: luminous
    0x49: rolling
    0x43: bloom
  music_style:
    0: dynamic
    1: soft
  read_mode:
    0x04: scene
    0x0a: diy
    0x0f: rhythm_flag_music
    0x13: music
    0x14: big_endian_static
    0x15: static
    0x16: music_indicator
    0xf0: day_sync
  command_op:
    0x01: power
    0x04: brightness
    0x05: multi
    0x36: indexed_enable
    0x41: power_on_behaviour
    0x60: dreamview_module
