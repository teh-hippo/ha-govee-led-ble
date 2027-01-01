meta:
  id: h607c
  title: Govee H607C BLE protocol
  endian: le
  -builds-messages: true
  imports:
    - ../../protocol/blocks/framing
    - ../../protocol/blocks/dreamview
    - ../../protocol/blocks/shared_values
    - ../../protocol/blocks/standard_commands
    - ../../protocol/blocks/standard_queries
    - ../../protocol/blocks/standard_status
    - ../../protocol/blocks/lamp_reports
    - ../../protocol/blocks/upload
    - ../../protocol/blocks/effect_bodies
    - ../../protocol/blocks/power_on
    - ../../protocol/blocks/dreamview_module
doc: A floor lamp with separately controlled lighting in the pole and base.
enums:
  section_layout:
    0x99: paired
  pole_mode:
    0x00: none
    0x08: strike
    0x33: hopping
    0x4f: fusion
    0x50: torch
    0x51: luminous
    0x72: rhythm
    0x73: touching
    0x74: fantasy
    0x82: paired
    0x83: stippling
    0x84: splash
    0x85: spring
  command_op:
    0x01: power
    0x04: brightness
    0x05: multi
    0x30: part_enable
    0x41: power_on_behaviour
    0x60: dreamview_module
    0xa3: gradual
    0xa4: remote_pairing
    0xa6: leave_remote_pairing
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
            'framing::prefix::report': report_body
            _: ack_reply(header.to_i)
      - id: checksum
        type: u1
  report_body:
    seq:
      - id: report
        type: u1
        enum: lamp_reports::report
        valid:
          any-of: [lamp_reports::report::brightness, lamp_reports::report::detail, lamp_reports::report::members, lamp_reports::report::dreamview, lamp_reports::report::breathing, lamp_reports::report::remote_pairing]
      - id: body
        size: 17
        type:
          switch-on: report
          cases:
            'lamp_reports::report::brightness': lamp_reports_brightness_reply
            'lamp_reports::report::detail': packed_status_reply
            'lamp_reports::report::members': members_reply
            'lamp_reports::report::dreamview': dreamview_report_reply
            'lamp_reports::report::breathing': breathing_report
            'lamp_reports::report::remote_pairing': standard_status_flag_reply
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
            'command_op::part_enable': enable
            'command_op::power_on_behaviour': setting
            'command_op::dreamview_module': command
            'command_op::gradual': flag_cmd
            'command_op::remote_pairing': flag_cmd
            'command_op::leave_remote_pairing': zero_body
        valid:
          expr: 'opcode != command_op::part_enable or _.as<enable>.part <= 1'
  multi:
    seq:
      - id: sub
        type: u1
        enum: standard_commands::multi_sub
        valid:
          any-of:
            - standard_commands::multi_sub::breathing
            - standard_commands::multi_sub::scene
            - standard_commands::multi_sub::diy
            - standard_commands::multi_sub::music
            - standard_commands::multi_sub::static
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            'standard_commands::multi_sub::breathing': breathing_selector
            'standard_commands::multi_sub::scene': scene_with_music
            'standard_commands::multi_sub::diy': diy_selector
            'standard_commands::multi_sub::music': music_selector
            'standard_commands::multi_sub::static': static_cmd
  music_selector:
    seq:
      - id: mode
        type: u1
        enum: pole_mode
        valid:
          in-enum: true
      - id: sensitivity
        type: u1
      - id: padding
        type: zero_body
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
            - standard_queries::domain::preset_count
            - standard_queries::domain::preset_colours
            - standard_queries::domain::power_on_behaviour
            - standard_queries::domain::dreamview_module
            - standard_queries::domain::gradual
            - standard_queries::domain::remote_pairing
            - standard_queries::domain::segments
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_queries::domain::power': zero_body
            'standard_queries::domain::brightness': zero_body
            'standard_queries::domain::colour_mode': colour_mode_query_body
            'standard_queries::domain::firmware': zero_body
            'standard_queries::domain::hardware': query
            'standard_queries::domain::preset_count': zero_body
            'standard_queries::domain::preset_colours': preset_page_query
            'standard_queries::domain::power_on_behaviour': zero_body
            'standard_queries::domain::dreamview_module': music_group_query
            'standard_queries::domain::gradual': zero_body
            'standard_queries::domain::remote_pairing': zero_body
            'standard_queries::domain::segments': segment_query_body(4)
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
            - standard_status::domain::preset_count
            - standard_status::domain::preset_colours
            - standard_status::domain::power_on_behaviour
            - standard_status::domain::dreamview_module
            - standard_status::domain::gradual
            - standard_status::domain::remote_pairing
            - standard_status::domain::segments
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::power': power_reply
            'standard_status::domain::brightness': brightness_reply
            'standard_status::domain::colour_mode': colour_mode_reply
            'standard_status::domain::firmware': version_reply
            'standard_status::domain::hardware': part_info_reply
            'standard_status::domain::preset_count': preset_count_reply
            'standard_status::domain::preset_colours': preset_colours_reply
            'standard_status::domain::power_on_behaviour': power_on_reply
            'standard_status::domain::dreamview_module': dreamview_module_reply
            'standard_status::domain::gradual': standard_status_flag_reply
            'standard_status::domain::remote_pairing': standard_status_flag_reply
            'standard_status::domain::segments': segment_page_reply(segment_count, segment_group_size)
  preset_page_query:
    seq:
      - id: group
        type: u1
        valid:
          min: 1
      - id: padding
        size-eos: true
  preset_count_reply:
    seq:
      - id: num_colours
        type: u1
      - id: padding
        size-eos: true
  preset_colours_reply:
    seq:
      - id: group
        type: u1
      - id: colours
        size: 4
        type: preset_colour
        repeat: expr
        repeat-expr: 4
  preset_colour:
    seq:
      - id: white
        type: u1
      - id: rgb
        type: shared_values::rgb
        if: white == 0
      - id: kelvin
        type: u2be
        if: white != 0
      - id: reserved
        type: u1
        if: white != 0
  preset_edit:
    seq:
      - id: kind
        type: u1
        valid:
          any-of: [2]
      - id: num_colours
        type: u1
        if: kind == 2
      - id: colours
        type: preset_colour
        repeat: expr
        repeat-expr: num_colours
        if: kind == 2
  breathing_upload:
    doc: A guided breathing programme of inhale, hold and exhale lights, then zero padding to whole frames.
    seq:
      - id: len_programme
        type: u2
      - id: programme
        type: breathing_programme
        size: len_programme
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  breathing_programme:
    seq:
      - id: brightness
        type: u1
        valid:
          min: 20
          max: 100
      - id: rounds
        type: u2
      - id: unknown_first
        type: u1
        valid: 10
      - id: keeps_light_on
        type: u1
        valid:
          max: 1
      - id: unknown_second
        type: u1
        valid: 1
      - id: code
        doc: 1 relaxing, 2 balance, 3 focus, 4 quick.
        type: u1
        valid:
          min: 1
          max: 4
      - id: num_steps
        type: u1
      - id: steps
        type: breathing_step_record
        repeat: expr
        repeat-expr: num_steps
  breathing_step_record:
    seq:
      - id: len_step
        type: u2
      - id: step
        type: breathing_step
        size: len_step
  breathing_step:
    seq:
      - id: kind
        doc: 1 inhale, 2 hold, 3 exhale.
        type: u1
        valid:
          min: 1
          max: 3
      - id: seconds
        type: u1
      - id: unknown_head
        type: u1
        valid: 0
        repeat: expr
        repeat-expr: 2
      - id: num_colours
        type: u1
      - id: colours
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_colours
      - id: unknown_tail
        type: u1
        valid: 0
        repeat: expr
        repeat-expr: 5
  breathing_selector:
    doc: Starts the uploaded breathing programme (1), or stops the one playing (2).
    seq:
      - id: action
        type: u1
        valid:
          min: 1
          max: 2
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  breathing_report:
    doc: Sent unasked while a programme plays; 1 a step, 2 finished, 3 rounds done, 4 interrupted.
    seq:
      - id: kind
        type: u1
      - id: detail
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
            - effect_bodies::upload_subtype::compose_scene
            - effect_bodies::upload_subtype::layered_effect
            - effect_bodies::upload_subtype::lamp_presets
            - effect_bodies::upload_subtype::section_palette
            - effect_bodies::upload_subtype::paint_diy
            - effect_bodies::upload_subtype::music_body
            - effect_bodies::upload_subtype::breathing
      - id: body
        size-eos: true
        type:
          switch-on: subtype
          cases:
            'effect_bodies::upload_subtype::compose_scene': layered_effect
            'effect_bodies::upload_subtype::layered_effect': layered_effect
            'effect_bodies::upload_subtype::lamp_presets': preset_edit
            'effect_bodies::upload_subtype::section_palette': section_palette_body
            'effect_bodies::upload_subtype::paint_diy': paint_diy
            'effect_bodies::upload_subtype::music_body': music_body
            'effect_bodies::upload_subtype::breathing': breathing_upload
  music_body:
    seq:
      - id: effect
        type:
          switch-on: mode
          cases:
            'pole_mode::paired': pole_pair
            _: pole
    instances:
      mode:
        pos: 0
        type: u1
        enum: pole_mode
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
  diy_selector:
    seq:
      - id: code
        type: u2le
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
  command:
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
            'dreamview_module::selector::brightness': member_level
            'dreamview_module::selector::members': member_connection
            _: flag
  member_connection:
    doc: Connects or disconnects one member, numbered from 0 in group order.
    seq:
      - id: member
        type: u1
      - id: connected
        type: u1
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
  flag_cmd:
    doc: Boolean register body; byte 0 carries 0 or 1 and the remaining bytes are zero.
    seq:
      - id: value
        type: u1
      - id: padding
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
  query:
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
  part_info_reply:
    seq:
      - id: selector
        type: u1
        valid:
          any-of: [3, 8]
      - id: text_bytes
        size-eos: true
        if: selector == 3
      - id: status
        type: packed_status_reply
        if: selector == 8
      - id: padding
        size-eos: true
  section_palette_body:
    seq:
      - id: marker
        contents: [0x0b]
      - id: family
        type: u1
      - id: single
        type: settings(family)
        if: family != section_layout::paired.to_i
      - id: sections
        type: section
        if: family == section_layout::paired.to_i
        repeat: expr
        repeat-expr: section_count
      - id: padding
        type: u1
        valid: 0
        repeat: eos
    instances:
      section_count:
        value: 2
      encoded_size:
        value: '2 + (family == section_layout::paired.to_i ? sections[0].encoded_size + sections[1].encoded_size
          : single.encoded_size) + padding.size'
  settings:
    instances:
      has_secondary:
        value: family == 110 or family == 113
      encoded_size:
        value: '2 + primary.encoded_size + (has_secondary ? secondary.encoded_size : 0)'
    params:
      - id: family
        type: u1
    seq:
      - id: style
        type: u1
      - id: speed
        type: u1
        valid:
          expr: '_ >= 1 and _ <= 100 and (family != 113 or _ == 50)'
      - id: secondary
        type: palette
        if: has_secondary
      - id: primary
        type: palette
  palette:
    instances:
      encoded_size:
        value: 1 + num_colours * sizeof<shared_values::rgb>
    seq:
      - id: num_colours
        type: u1
        valid:
          min: 1
          max: 8
      - id: colours
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_colours
  section:
    instances:
      encoded_size:
        value: 2 + len_body
    seq:
      - id: family
        type: u1
      - id: len_body
        type: u1
        valid:
          expr: '(family == 0 and _ == 0) or (family != 0 and _ >= 6)'
      - id: body
        type: settings(family)
        size: len_body
        if: family != 0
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
  pole_pair:
    seq:
      - id: mode
        type: u1
        enum: pole_mode
        valid: pole_mode::paired
      - id: pole
        type: pole_part
      - id: base
        type: pole_part
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  pole_part:
    seq:
      - id: mode
        type: u1
        enum: pole_mode
        valid:
          in-enum: true
      - id: len_body
        type: u1
      - id: body
        type: pole_palette(mode, true)
        size: len_body
  pole_palette:
    params:
      - id: mode
        type: u1
        enum: pole_mode
      - id: paired
        type: bool
    seq:
      - id: num_palette
        type: u1
        valid:
          expr: mode != pole_mode::paired and _ >= 1 and _ <= 8
      - id: palette
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_palette
      - id: tail
        type:
          switch-on: mode
          cases:
            'pole_mode::touching': touching
            'pole_mode::rhythm': pole_rhythm
            'pole_mode::hopping': hopping_range
            'pole_mode::fusion': empty
            'pole_mode::luminous': pole_luminous
            'pole_mode::fantasy': empty
            'pole_mode::stippling': empty
            'pole_mode::splash': empty
            'pole_mode::spring': empty
            'pole_mode::torch': empty
            'pole_mode::strike': empty
            'pole_mode::none': empty
      - id: padding
        type: u1
        valid:
          expr: not paired and _ == 0
        repeat: eos
  touching:
    seq:
      - id: style
        type: u1
  pole_rhythm:
    seq:
      - id: style
        type: u1
      - id: gradient
        type: u1
      - id: colour
        type: u1
  hopping_range:
    seq:
      - id: base_colour
        type: shared_values::rgb
      - id: relative_brightness
        type: u1
      - id: speed
        type: u1
      - id: length_min
        type: u1
      - id: length_max
        type: u1
      - id: count_min
        type: u1
      - id: count_max
        type: u1
  empty:
    seq: []
  pole_luminous:
    seq:
      - id: point
        type: u1
      - id: gradient
        type: u1
  pole:
    seq:
      - id: mode
        type: u1
        enum: pole_mode
        valid:
          in-enum: true
      - id: body
        type: pole_palette(mode, false)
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
            'standard_status::colour_mode::static': static_reply
            'standard_status::colour_mode::scene': scene_reply
            'standard_status::colour_mode::diy': diy_reply
            'standard_status::colour_mode::music': music_reply
  music_reply:
    seq:
      - id: mode_id
        type: u1
      - id: reported_sensitivity
        type: u1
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
  version_reply:
    seq:
      - id: text_bytes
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
      - id: unread
        type: u1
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
      - id: own_is_on
        type: b1
      - id: unknown_tail
        size-eos: true
    instances:
      is_on:
        doc: The lamp is on while either part is, whatever its own flag says.
        value: part_0 or part_1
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
        doc: Absolute byte 3, the answer of an upload whose route reads it there.
        value: unknown_tail[0]
        if: is_upload
      template_success:
        value: template_status == 0
        if: is_upload
