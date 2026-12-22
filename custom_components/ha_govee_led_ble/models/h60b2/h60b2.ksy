meta:
  id: h60b2
  title: Govee H60B2 BLE protocol
  imports:
    - ../../protocol/blocks/framing
    - ../../protocol/blocks/shared_values
    - ../../protocol/blocks/counted_palette_music
    - ../../protocol/blocks/sized_palette_diy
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
            'command_op::power': standard_commands::power_cmd
            'command_op::brightness': standard_commands::brightness_cmd
            'command_op::multi': multi
            'command_op::indexed_enable': parts::enable
            'command_op::power_on_behaviour': power_on::setting
        valid:
          expr: 'opcode != command_op::indexed_enable or _.as<parts::enable>.part <= 2'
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
            'standard_commands::multi_sub::scene': selectors::scene_with_music
            'standard_commands::multi_sub::music': music_selector
            'standard_commands::multi_sub::diy': saved_diy
            'standard_commands::multi_sub::static': standard_commands::static_cmd
  music_selector:
    seq:
      - id: mode
        type: u1
        enum: counted_palette_music::heads_mode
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
            - standard_queries::domain::indexed_parts
            - standard_queries::domain::power
            - standard_queries::domain::brightness
            - standard_queries::domain::colour_mode
            - standard_queries::domain::power_on_behaviour
            - standard_queries::domain::segments
            - standard_queries::domain::firmware
            - standard_queries::domain::hardware
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_queries::domain::indexed_parts': standard_queries::zero_body
            'standard_queries::domain::power': standard_queries::zero_body
            'standard_queries::domain::brightness': standard_queries::zero_body
            'standard_queries::domain::colour_mode': mode_query
            'standard_queries::domain::power_on_behaviour': power_on_query
            'standard_queries::domain::segments': standard_queries::segment_query_body(1)
            'standard_queries::domain::firmware': standard_queries::zero_body
            'standard_queries::domain::hardware': standard_queries::hardware_query_body
  mode_query:
    seq:
      - id: selector
        contents: [1]
      - id: padding
        type: standard_queries::zero_body
  power_on_query:
    seq:
      - id: selector
        contents: [0]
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
            'read_mode::rhythm_flag_music': legacy_music_code
            'read_mode::big_endian_static': static_mode
            'read_mode::static': static_mode
            'read_mode::music': music_code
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
  legacy_music_code:
    doc: Only the one-byte mode identifies the effect. Reported sensitivity can exceed the write range.
    seq:
      - id: mode_id
        type: u1
      - id: sensitivity
        type: u1
  music_code:
    seq:
      - id: mode_id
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
            'effect_bodies::upload_subtype::music_body': counted_palette_music::heads
            'effect_bodies::upload_subtype::native_layers': sized_body
  sized_body:
    seq:
      - id: body
        type: sized_palette_diy
      - id: padding
        type: standard_queries::zero_body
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
enums:
  read_mode:
    0x04: scene
    0x0a: diy
    0x0f: rhythm_flag_music
    0x14: big_endian_static
    0x15: static
    0x16: music
  command_op:
    0x01: power
    0x04: brightness
    0x05: multi
    0x36: indexed_enable
    0x41: power_on_behaviour
