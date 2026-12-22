meta:
  id: h1771
  title: Govee H1771 BLE protocol
  imports:
    - ../../protocol/blocks/framing
    - ../../protocol/blocks/shared_values
    - ../../protocol/blocks/dual_section
    - ../../protocol/blocks/counted_palette_music
    - ../../protocol/blocks/bulk_status
    - ../../protocol/blocks/effect_bodies
    - ../../protocol/blocks/indexed_parts
    - ../../protocol/blocks/lamp_reports
    - ../../protocol/blocks/parts
    - ../../protocol/blocks/power_on
    - ../../protocol/blocks/segment_page
    - ../../protocol/blocks/selectors
    - ../../protocol/blocks/standard_commands
    - ../../protocol/blocks/standard_queries
    - ../../protocol/blocks/standard_status
    - ../../protocol/blocks/upload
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
            'framing::prefix::bulk': bulk_status::query_body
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
            'command_op::gradual': standard_commands::flag_cmd
            'command_op::power': standard_commands::power_cmd
            'command_op::brightness': standard_commands::brightness_cmd
            'command_op::multi': multi
            'command_op::indexed_enable': parts::enable
            'command_op::power_on_behaviour': power_on::setting
        valid:
          expr: 'opcode != command_op::indexed_enable or _.as<parts::enable>.part <= 1'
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
            'standard_commands::multi_sub::scene': selectors::scene_with_music
            'standard_commands::multi_sub::diy': saved_diy
            'standard_commands::multi_sub::music': music_selector
            'standard_commands::multi_sub::static': standard_commands::static_cmd
  music_selector:
    seq:
      - id: mode
        type: u1
        enum: counted_palette_music::backlight_mode
        valid:
          in-enum: true
      - id: sensitivity
        type: u1
      - id: padding
        type: standard_queries::zero_body
  saved_diy:
    seq:
      - id: code
        type: u2le
        valid:
          min: 1
          max: 240
      - id: padding
        type: standard_queries::zero_body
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
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_queries::domain::power': standard_queries::zero_body
            'standard_queries::domain::brightness': standard_queries::zero_body
            'standard_queries::domain::colour_mode': mode_query
            'standard_queries::domain::segments': standard_queries::segment_query_body(1)
            'standard_queries::domain::firmware': standard_queries::zero_body
            'standard_queries::domain::hardware': standard_queries::hardware_query_body
  mode_query:
    seq:
      - id: selector
        contents: [1]
      - id: padding
        type: standard_queries::zero_body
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
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::indexed_parts': flags_reply(2)
            'standard_status::domain::power': power_reply
            'standard_status::domain::brightness': brightness_reply
            'standard_status::domain::colour_mode': colour_mode
            'standard_status::domain::segments': segment_page_reply(segment_count, segment_group_size)
            'standard_status::domain::firmware': version_reply
            'standard_status::domain::hardware': payload_version_reply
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
        size-eos: true
        type:
          switch-on: selector
          cases:
            'read_mode::scene': scene_reply
            'read_mode::diy': diy_reply
            'read_mode::observed_static': static_mode
            'read_mode::static': static_mode
            'read_mode::music': music_code
    instances:
      mode:
        value: 'selector == read_mode::observed_static ? read_mode::static : selector'
  static_mode:
    seq:
      - id: sub
        type: u1
      - id: kelvin
        type: u2be
  music_code:
    seq:
      - id: mode_id
        type: u1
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
      - id: body
        size: 17
        type:
          switch-on: report
          cases:
            'lamp_reports::report::brightness': lamp_reports_brightness_reply
            'lamp_reports::report::detail': packed_status_reply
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
            'effect_bodies::upload_subtype::layered_effect': effect_bodies::layered_effect
            'effect_bodies::upload_subtype::native_layers': native_body
            'effect_bodies::upload_subtype::music_body': counted_palette_music::backlight
  native_body:
    seq:
      - id: effect
        type: dual_section
      - id: padding
        type: standard_queries::zero_body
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
            'bulk_status::domain::colour_mode': colour_mode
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
  packed_status_reply:
    seq:
      - id: unknown_prefix
        type: u1
      - id: switches
        type: switches_reply
    instances:
      part_2:
        value: switches.part_2
      part_1:
        value: switches.part_1
      part_0:
        value: switches.part_0
      is_on:
        value: switches.is_on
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
  read_mode:
    0x04: scene
    0x0a: diy
    0x15: observed_static
    0x0d: static
    0x13: music
  command_op:
    0x01: power
    0x04: brightness
    0x05: multi
    0x36: indexed_enable
    0x41: power_on_behaviour
    0xa3: gradual
