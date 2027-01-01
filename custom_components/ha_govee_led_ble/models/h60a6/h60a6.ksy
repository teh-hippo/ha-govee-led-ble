meta:
  id: h60a6
  title: Govee H60A6 BLE protocol
  endian: le
  -builds-messages: true
  imports:
    - ../../protocol/blocks/framing
    - ../../protocol/blocks/shared_values
    - ../../protocol/blocks/standard_commands
    - ../../protocol/blocks/standard_queries
    - ../../protocol/blocks/standard_status
    - ../../protocol/blocks/lamp_reports
    - ../../protocol/blocks/bulk_status
    - ../../protocol/blocks/power_on
    - ../../protocol/blocks/upload
    - ../../protocol/blocks/upload16
    - ../../protocol/blocks/effect_bodies
doc: A ceiling light that combines white room lighting with multicolour effects.
types:
  write:
    seq:
      - id: header
        type: u1
        enum: framing::prefix
        valid:
          any-of: [framing::prefix::command, framing::prefix::query, framing::prefix::bulk, framing::prefix::byte_index_upload, framing::prefix::word_index_upload]
      - id: body
        size: _io.size - 2
        type:
          switch-on: header
          cases:
            'framing::prefix::bulk': query_body
            'framing::prefix::byte_index_upload': upload::frame_body
            'framing::prefix::word_index_upload': upload16::frame_body
            'framing::prefix::command': command_write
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
          any-of: [framing::prefix::query, framing::prefix::command, framing::prefix::report, framing::prefix::bulk, framing::prefix::byte_index_upload, framing::prefix::word_index_upload]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            'framing::prefix::bulk': bulk_status_frame_reply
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
            'command_op::power': power_cmd
            'command_op::brightness': brightness_cmd
            'command_op::multi': multi
            'command_op::part_enable': enable
            'command_op::power_on_behaviour': setting
            'command_op::ring_calibration': ring_calibration
  multi:
    seq:
      - id: sub
        type: u1
        enum: standard_commands::multi_sub
        valid:
          any-of:
            - standard_commands::multi_sub::scene
            - standard_commands::multi_sub::diy
            - standard_commands::multi_sub::whole_static
            - standard_commands::multi_sub::static
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            'standard_commands::multi_sub::static': static_cmd
            'standard_commands::multi_sub::whole_static': colour
            'standard_commands::multi_sub::scene': scene_with_music
            'standard_commands::multi_sub::diy': diy_selector
  status_query:
    seq:
      - id: domain
        type: u1
        enum: standard_queries::domain
        valid:
          any-of:
            - standard_queries::domain::power
            - standard_queries::domain::colour_mode
            - standard_queries::domain::firmware
            - standard_queries::domain::hardware
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_queries::domain::power': zero_body
            'standard_queries::domain::colour_mode': colour_mode_query_body
            'standard_queries::domain::firmware': zero_body
            'standard_queries::domain::hardware': hardware_query_body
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
            - standard_status::domain::colour_mode
            - standard_status::domain::firmware
            - standard_status::domain::hardware
            - standard_status::domain::segments
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::power': power_reply
            'standard_status::domain::colour_mode': mode_reply
            'standard_status::domain::firmware': version_reply
            'standard_status::domain::hardware': hardware_version_reply
            'standard_status::domain::segments': segment_page_reply(segment_count, segment_group_size)
  bulk_payload:
    params:
      - id: segment_count
        type: u1
      - id: group_size
        type: u1
    seq:
      - id: records
        type: bulk_status_record_reply(segment_count, group_size)
        repeat: eos
  upload_body:
    seq:
      - id: header
        type: upload::header
      - id: subtype
        type: u1
        enum: effect_bodies::upload_subtype
        valid: effect_bodies::upload_subtype::native_layers
      - id: body
        type: native_layers_body
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  word_indexed_upload_body:
    seq:
      - id: header
        type: upload16::header
      - id: subtype
        type: u1
        enum: effect_bodies::upload_subtype
        valid: effect_bodies::upload_subtype::native_layers
      - id: body
        type: point_layers_body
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
          max: capacity
      - id: domains
        type: u1
        enum: bulk_status::domain
        valid:
          any-of: [bulk_status::domain::power_on_behaviour, bulk_status::domain::parts, bulk_status::domain::segments]
        repeat: expr
        repeat-expr: num_domains
      - id: padding
        size: capacity - num_domains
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
  colour:
    meta:
      endian: be
    seq:
      - id: rgb_direct
        type: shared_values::rgb
      - id: kelvin
        type: u2
      - id: rgb_preview
        type: shared_values::rgb
      - id: unknown_tail
        size: 8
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
  ring_calibration:
    doc: Lines the ring's light positions up with the fitting, one step at a time.
    seq:
      - id: step
        type: u1
        enum: calibration_step
        valid:
          in-enum: true
      - id: turn
        type: u1
        enum: ring_turn
        valid:
          in-enum: true
        if: step == calibration_step::turn
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  zero_body:
    seq:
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
          any-of: [standard_queries::colour_request::flagged]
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
  native_layers_body:
    doc: |
      Length-bounded layers retain unknown parameters and extension bytes.
    seq:
      - id: len_payload
        type: u2
        doc: Byte length of the complete body following this field.
      - id: payload
        type: payload
        size: len_payload
  payload:
    seq:
      - id: num_layers
        type: u1
      - id: num_backgrounds
        type: u1
      - id: backgrounds
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_backgrounds
      - id: background_brightness
        type: u1
      - id: layers
        type: layer
        repeat: expr
        repeat-expr: num_layers
      - id: unknown_tail
        size-eos: true
  layer:
    seq:
      - id: length
        type: u2
        doc: Number of bytes following this field, including the kind byte.
      - id: kind
        type: u1
        enum: layer_kind
      - id: body
        size: length - 1
        type:
          switch-on: kind
          cases:
            'layer_kind::area_flow': area_flow
            'layer_kind::line_flow': line_flow
            'layer_kind::spread_gather': spread_gather
            'layer_kind::rotation': rotation
            'layer_kind::random_breathing': random_breathing
            'layer_kind::meteor': meteor
            'layer_kind::random_gradient': random_gradient
            'layer_kind::fade': single_parameter
            'layer_kind::breathing': single_parameter
            'layer_kind::flashing': single_parameter
            _: unknown_body
  area_flow:
    seq:
      - id: speed
        type: u1
      - id: start_x
        type: s1
      - id: start_y
        type: s1
      - id: width
        type: u1
      - id: height
        type: u1
      - id: direction
        type: u1
      - id: point_1_x
        type: s1
      - id: point_1_y
        type: s1
      - id: point_2_x
        type: s1
      - id: point_2_y
        type: s1
      - id: scale_start
        type: u1
      - id: scale_end
        type: u1
      - id: mode
        type: u1
      - id: rebound
        type: u1
      - id: palette
        type: palette
      - id: unknown_tail
        size-eos: true
  palette:
    seq:
      - id: num_colours
        type: u1
      - id: colours
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_colours
  line_flow:
    seq:
      - id: speed
        type: u1
      - id: direction
        type: u1
      - id: random_points
        type: u1
      - id: num_points
        type: u1
        valid:
          min: 1
      - id: points
        type: u1
        repeat: expr
        repeat-expr: num_points
      - id: range_start
        type: u1
      - id: range_end
        type: u1
      - id: mode
        type: u1
      - id: colourful
        type: u1
      - id: rebound
        type: u1
      - id: palette
        type: palette
      - id: unknown_tail
        size-eos: true
  spread_gather:
    seq:
      - id: speed
        type: u1
      - id: mode
        type: u1
      - id: laps
        type: u1
      - id: direction
        type: u1
      - id: range_start
        type: u1
      - id: range_end
        type: u1
      - id: style
        type: u1
      - id: rebound
        type: u1
      - id: palette
        type: palette
      - id: unknown_tail
        size-eos: true
  rotation:
    seq:
      - id: speed
        type: u1
      - id: direction
        type: u1
      - id: angle
        type: u2
      - id: rebound
        type: u1
      - id: palette
        type: palette
      - id: unknown_tail
        size-eos: true
  random_breathing:
    seq:
      - id: speed
        type: u1
      - id: led_count
        type: u1
      - id: synchronised
        type: u1
      - id: palette
        type: palette
      - id: unknown_tail
        size-eos: true
  meteor:
    seq:
      - id: speed
        type: u1
      - id: direction
        type: u1
      - id: led_count
        type: u1
      - id: trail_length
        type: u1
      - id: interval_seconds
        type: u1
      - id: mode
        type: u1
      - id: palette
        type: palette
      - id: unknown_tail
        size-eos: true
  random_gradient:
    seq:
      - id: speed
        type: u1
      - id: block_min
        type: u1
      - id: block_max
        type: u1
      - id: palette
        type: palette
      - id: unknown_tail
        size-eos: true
  single_parameter:
    seq:
      - id: speed
        type: u1
      - id: mode
        type: u1
      - id: palette
        type: palette
      - id: unknown_tail
        size-eos: true
  unknown_body:
    seq:
      - id: data
        size-eos: true
  point_layers_body:
    doc: |
      Length-bounded layers retain unknown parameters and extension bytes.
    seq:
      - id: format
        contents: [0x20]
      - id: background
        type: shared_values::rgb
      - id: background_brightness
        type: u1
      - id: show_type
        type: u1
      - id: num_layers
        type: u1
      - id: layers
        type: point_layers_layer
        repeat: expr
        repeat-expr: num_layers
      - id: unknown_tail
        size-eos: true
  point_layers_layer:
    seq:
      - id: length
        type: u2
        doc: Number of bytes following this field, including the kind byte.
      - id: kind
        type: u1
        enum: point_layer_kind
      - id: body
        size: length - 1
        type:
          switch-on: kind
          cases:
            'point_layer_kind::point_groups': point_groups
            _: point_layers_unknown_body
  point_groups:
    seq:
      - id: len_data
        type: u2
        doc: Byte length of the group count and colour groups.
      - id: data
        type: colour_groups
        size: len_data
      - id: action
        type: u1
        enum: point_action
      - id: speed
        type: u1
      - id: brightness
        type: u1
      - id: priority
        type: u1
      - id: duration
        type: u2
      - id: unknown_tail
        size: 4
      - id: trailing
        size-eos: true
  colour_groups:
    seq:
      - id: num_groups
        type: u2
      - id: groups
        type: colour_group
        repeat: expr
        repeat-expr: num_groups
      - id: unknown_tail
        size-eos: true
  colour_group:
    seq:
      - id: num_indices
        type: u2
      - id: colour
        type: shared_values::rgb
      - id: indices
        type: u1
        repeat: expr
        repeat-expr: num_indices
  point_layers_unknown_body:
    seq:
      - id: data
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
  power_reply:
    doc: Only the first byte is power.
    seq:
      - id: is_on
        type: u1
      - id: unknown_tail
        size-eos: true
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
            'lamp_reports::report::brightness': brightness_reply
            'lamp_reports::report::detail': detail_reply
  brightness_reply:
    seq:
      - id: value
        doc: As the model's brightness reply carries it.
        type: u1
      - id: unknown_tail
        size-eos: true
  detail_reply:
    seq:
      - id: unknown_prefix
        type: u1
      - id: switches
        type: switches_reply
  switches_reply:
    seq:
      - id: unknown_flags
        type: b7
      - id: is_on
        type: b1
      - id: unknown_part_0_flags
        type: b7
      - id: part_0
        type: b1
      - id: unknown_part_1_flags
        type: b7
      - id: part_1
        type: b1
      - id: unknown_tail
        size-eos: true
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
  bulk_status_record_reply:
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
            'bulk_status::domain::colour_mode': mode_reply
            'bulk_status::domain::parts': parts_reply
            'bulk_status::domain::power_on_behaviour': power_on_reply
            'bulk_status::domain::gradual': flag_reply
            'bulk_status::domain::segments': segments_reply(segment_count, group_size)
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
  mode_reply:
    seq:
      - id: mode
        type: u1
        enum: standard_status::colour_mode
      - id: mode_body
        size-eos: true
        type:
          switch-on: mode
          cases:
            'standard_status::colour_mode::scene': scene_reply
            'standard_status::colour_mode::diy': diy_reply
            'standard_status::colour_mode::music': music_reply
            'standard_status::colour_mode::static': static_reply
            'standard_status::colour_mode::whole_static': colour_reply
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
        if: not _io.eof
      - id: raw_sensitivity
        type: u1
        if: not _io.eof
      - id: unknown_tail
        size-eos: true
  static_reply:
    seq:
      - id: temperature_selected
        type: u1
      - id: temperature
        type: s2be
      - id: unknown_tail
        size-eos: true
    instances:
      kelvin:
        value: 'temperature_selected == 1 and temperature > 0 ? temperature : 0'
  colour_reply:
    seq:
      - id: rgb
        type: shared_values::rgb
      - id: temperature
        type: s2be
      - id: unknown_tail
        size-eos: true
    instances:
      kelvin:
        value: 'temperature > 0 ? temperature : 0'
  parts_reply:
    seq:
      - id: parts
        type: part_status_reply
        repeat: eos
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
  layer_kind:
    1: area_flow
    2: line_flow
    3: spread_gather
    4: rotation
    5: random_breathing
    6: meteor
    7: random_gradient
    8: fade
    9: breathing
    10: flashing
  point_layer_kind:
    3: point_groups
  point_action:
    1: action_1
    2: action_2
    3: action_3
    4: action_4
    5: action_5
    6: action_6
    7: action_7
  command_op:
    0x41: power_on_behaviour
    0x01: power
    0x04: brightness
    0x05: multi
    0x30: part_enable
    0x42: ring_calibration
  calibration_step:
    0x00: leave
    0x01: enter
    0x02: turn
    0xff: save
  ring_turn:
    0x01: right
    0x02: left
