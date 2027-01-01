meta:
  id: h1771
  title: Govee H1771 BLE protocol
  -builds-messages: true
  imports:
    - ../../protocol/blocks/framing
    - ../../protocol/blocks/shared_values
    - ../../protocol/blocks/bulk_status
    - ../../protocol/blocks/effect_bodies
    - ../../protocol/blocks/lamp_reports
    - ../../protocol/blocks/power_on
    - ../../protocol/blocks/standard_commands
    - ../../protocol/blocks/standard_queries
    - ../../protocol/blocks/standard_status
    - ../../protocol/blocks/upload
    - ../../protocol/blocks/dreamview_module
doc: A table lamp that lights the room and washes the wall behind it with colour.
types:
  write:
    seq:
      - id: header
        type: u1
        enum: framing::prefix
        valid:
          any-of: [framing::prefix::command, framing::prefix::query, framing::prefix::bulk, framing::prefix::byte_index_upload]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            'framing::prefix::bulk': query_body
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
          expr: 'opcode != command_op::indexed_enable or _.as<enable>.part <= 1'
  multi:
    seq:
      - id: sub
        type: u1
        enum: standard_commands::multi_sub
        valid:
          any-of:
            - standard_commands::multi_sub::scene
            - standard_commands::multi_sub::diy
            - standard_commands::multi_sub::music
            - standard_commands::multi_sub::static
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            'standard_commands::multi_sub::scene': scene_with_music
            'standard_commands::multi_sub::diy': saved_diy
            'standard_commands::multi_sub::music': music_selector
            'standard_commands::multi_sub::static': static_cmd
  music_selector:
    seq:
      - id: mode
        type: u1
        enum: backlight_mode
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
            - standard_queries::domain::power
            - standard_queries::domain::brightness
            - standard_queries::domain::colour_mode
            - standard_queries::domain::segments
            - standard_queries::domain::firmware
            - standard_queries::domain::hardware
            - standard_queries::domain::dreamview_module
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_queries::domain::power': zero_body
            'standard_queries::domain::brightness': zero_body
            'standard_queries::domain::colour_mode': mode_query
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
          any-of: [framing::prefix::command, framing::prefix::query, framing::prefix::bulk, framing::prefix::byte_index_upload, framing::prefix::report]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            'framing::prefix::query': status_reply(segment_count, segment_group_size)
            'framing::prefix::bulk': bulk_status_frame_reply
            'framing::prefix::report': report
            'framing::prefix::byte_index_upload': upload_ack
            _: ack_reply(header.to_i)
      - id: checksum
        type: u1
  upload_ack:
    seq:
      - id: opcode
        type: u1
        valid:
          any-of: [0x41, 0x02, 0x58]
      - id: prefix
        type: u1
        if: opcode == 0x41 or opcode == 0x58
      - id: status
        type: u1
    instances:
      is_success:
        value: status == 0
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
            - standard_status::domain::segments
            - standard_status::domain::firmware
            - standard_status::domain::hardware
            - standard_status::domain::dreamview_module
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::indexed_parts': flags_reply(2)
            'standard_status::domain::power': power_reply
            'standard_status::domain::brightness': brightness_reply
            'standard_status::domain::colour_mode': colour_mode(false)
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
    params:
      - id: combined
        type: bool
    seq:
      - id: selector
        type: u1
        enum: read_mode
        valid:
          in-enum: true
      - id: mode_body
        size-eos: true
        type:
          switch-on: selector
          cases:
            'read_mode::scene': scene_reply
            'read_mode::diy': diy_reply
            'read_mode::section_static': static_mode(false)
            'read_mode::static': static_mode(not combined)
            'read_mode::music': standard_status::short_music_reply(99)
    instances:
      mode:
        value: 'selector == read_mode::section_static ? read_mode::static : selector'
  static_mode:
    params:
      - id: has_temperature
        type: bool
    seq:
      - id: sub
        type: u1
      - id: kelvin
        type: s2be
        if: has_temperature
      - id: unknown_tail
        size-eos: true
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
            'lamp_reports::report::detail': detail_reply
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
            'effect_bodies::upload_subtype::native_layers': native_body
            'effect_bodies::upload_subtype::music_body': backlight
  native_body:
    seq:
      - id: effect
        type: dual_section_body
      - id: padding
        type: zero_body
  query_body:
    instances:
      capacity:
        value: 16
    seq:
      - id: command
        contents: [0x03]
      - id: num_domains
        type: u1
        valid:
          any-of: [1, 4]
      - id: domains
        type:
          switch-on: num_domains
          cases:
            1: single_bulk_domain
            4: settings_and_sections_domains
      - id: padding
        size: capacity - num_domains
  single_bulk_domain:
    seq:
      - id: domain
        type: u1
        enum: bulk_status::domain
        valid:
          any-of: [bulk_status::domain::power_on_behaviour, bulk_status::domain::indexed_parts]
  settings_and_sections_domains:
    doc: The reference reads Gradual with the settings even though it keeps that switch off for this lamp.
    seq:
      - id: domains
        contents: [0x41, 0x36, 0xa3, 0xa5]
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
  dual_section_body:
    meta:
      endian: le
    seq:
      - id: len_body
        type: u2
      - id: body
        size: len_body
        type: sections
    instances:
      encoded_size:
        value: sizeof<u2> + len_body
  sections:
    meta:
      endian: le
    instances:
      encoded_size:
        value: 2 * sizeof<u2> + len_first + len_second + tail.size
    seq:
      - id: len_first
        type: u2
      - id: first
        size: len_first
        type: section(true)
      - id: len_second
        type: u2
      - id: second
        size: len_second
        type: section(false)
      - id: tail
        size-eos: true
  section:
    meta:
      endian: le
    params:
      - id: first
        type: bool
    seq:
      - id: enabled
        type: u1
        valid:
          any-of: [0, 1]
      - id: effect
        type: u1
        if: enabled == 1
        valid:
          expr: 'first ? (_ >= 1 and _ <= 4) : ((_ >= 1 and _ <= 8) or _ == 10 or _ == 11 or (_ >= 13 and _ <= 15))'
      - id: speed
        type: u1
        if: enabled == 1
        valid:
          max: 100
      - id: parameter
        type: u1
        if: has_parameter
      - id: flag
        type: u1
        if: paired
      - id: kelvin
        type: u2
        if: temperature
      - id: background
        type: shared_values::rgb
        if: has_background
      - id: num_colours
        type: u1
        if: enabled == 1 and not temperature
        valid:
          min: 1
          max: 8
      - id: colours
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_colours
        if: enabled == 1 and not temperature
      - id: tail
        size-eos: true
    instances:
      encoded_size:
        value: >-
          1 + tail.size + (enabled == 0 ? 0 : 2 + has_parameter.to_i + paired.to_i + (temperature ? sizeof<u2> : 1 + (num_colours
          + has_background.to_i) * sizeof<shared_values::rgb>))
      has_parameter:
        value: temperature or paired or (enabled == 1 and not first and effect <= 5)
      has_background:
        value: enabled == 1 and not first and effect == 8
      temperature:
        value: 'enabled == 1 and effect == (first ? 1 : 15)'
      paired:
        value: enabled == 1 and not first and (effect == 7 or effect == 10 or effect == 11)
  backlight:
    seq:
      - id: mode
        type: u1
        enum: backlight_mode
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
            'backlight_mode::rhythm': backlight_rhythm
            'backlight_mode::expansion': empty
            'backlight_mode::piano': empty
            'backlight_mode::pulse': empty
            'backlight_mode::flowing': empty
            'backlight_mode::rolling': empty
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  backlight_rhythm:
    seq:
      - id: style
        type: u1
        enum: backlight_style
        valid:
          in-enum: true
  empty:
    seq: []
  bulk_payload:
    params:
      - id: segment_count
        type: u1
      - id: group_size
        type: u1
    seq:
      - id: records
        type: record(segment_count, group_size)
        repeat: eos
  record:
    params:
      - id: segment_count
        type: u1
      - id: group_size
        type: u1
    seq:
      - id: domain
        type: u1
        enum: bulk_status::domain
      - id: length
        type: u1
      - id: body
        size: length
        type:
          switch-on: domain
          cases:
            'bulk_status::domain::power': bulk_status_power_reply
            'bulk_status::domain::brightness': bulk_status_brightness_reply
            'bulk_status::domain::colour_mode': colour_mode(true)
            'bulk_status::domain::indexed_parts': switches_reply
            'bulk_status::domain::power_on_behaviour': power_on_reply
            'bulk_status::domain::gradual': bulk_status_flag_reply
            'bulk_status::domain::segments': segments_reply(segment_count, group_size)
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
  bulk_status_frame_reply:
    seq:
      - id: index
        type: u1
      - id: body
        size: 17
        type:
          switch-on: index
          cases:
            0: first_frame_reply
  first_frame_reply:
    meta:
      endian: le
    seq:
      - id: frame_count
        type: u2
      - id: final_size
        type: u1
      - id: command
        contents: [0x03]
      - id: discriminator
        contents: [0x00]
      - id: payload
        size: 12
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
            'lamp_reports::detail_kind::light_status': switches_reply
    instances:
      switches:
        value: body
        if: kind == lamp_reports::detail_kind::light_status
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
  bulk_status_power_reply:
    seq:
      - id: is_on
        type: u1
      - id: unknown_tail
        size-eos: true
  bulk_status_brightness_reply:
    seq:
      - id: percent
        type: u1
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
  bulk_status_flag_reply:
    seq:
      - id: value
        type: u1
      - id: unknown_tail
        size-eos: true
  segments_reply:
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
        repeat-expr: 'group * group_size <= segment_count ? group_size : segment_count - (group - 1) * group_size'
      - id: unknown_tail
        size-eos: true
enums:
  backlight_mode:
    0x04: rhythm
    0xae: expansion
    0x34: piano
    0x48: pulse
    0x51: flowing
    0x49: rolling
  backlight_style:
    0: soft
    1: dynamic
  read_mode:
    0x04: scene
    0x0a: diy
    0x15: section_static
    0x0d: static
    0x13: music
    0xf0: day_sync
  command_op:
    0x01: power
    0x04: brightness
    0x05: multi
    0x36: indexed_enable
    0x41: power_on_behaviour
    0x60: dreamview_module
