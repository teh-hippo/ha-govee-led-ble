meta:
  id: hindexed
  title: A test-only lamp with independently switched indexed parts
  imports:
    - /protocol/blocks/parts
    - /protocol/blocks/effect_bodies
    - /protocol/blocks/framing
    - /protocol/blocks/indexed_parts
    - /protocol/blocks/standard_commands
    - /protocol/blocks/standard_queries
    - /protocol/blocks/standard_status
    - /protocol/blocks/lamp_reports
types:
  write:
    seq:
      - id: header
        type: u1
        valid:
          any-of: [0x33, 0xaa]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            0x33: command_write
            0xaa: status_query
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
            'command_op::part_enable': parts::enable
  status_query:
    seq:
      - id: domain
        type: u1
        enum: standard_queries::domain
        valid:
          any-of:
            - standard_queries::domain::power
            - standard_queries::domain::indexed_parts
            - standard_queries::domain::firmware
            - standard_queries::domain::hardware
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_queries::domain::power': standard_queries::zero_body
            'standard_queries::domain::indexed_parts': standard_queries::zero_body
            'standard_queries::domain::firmware': standard_queries::zero_body
            'standard_queries::domain::hardware': standard_queries::hardware_query_body
  notify:
    params:
      - id: segment_count
        type: u1
      - id: segment_group_size
        type: u1
    seq:
      - id: header
        type: u1
        valid:
          any-of: [0x33, 0xaa, 0xee]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            0x33: ack_reply(header)
            0xaa: status_reply
            0xee: packed_report
      - id: checksum
        type: u1
  status_reply:
    seq:
      - id: domain
        type: u1
        enum: standard_status::domain
        valid:
          any-of:
            - standard_status::domain::power
            - standard_status::domain::indexed_parts
            - standard_status::domain::firmware
            - standard_status::domain::hardware
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::power': power_reply
            'standard_status::domain::indexed_parts': flags_reply(3)
            'standard_status::domain::firmware': version_reply
            'standard_status::domain::hardware': payload_version_reply
  packed_report:
    seq:
      - id: report
        type: u1
        enum: lamp_reports::report
        valid: lamp_reports::report::detail
      - id: body
        size: 17
        type: packed_status_reply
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
  power_reply:
    seq:
      - id: is_on
        type: u1
      - id: unknown_tail
        size-eos: true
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
  version_reply:
    seq:
      - id: text_bytes
        size-eos: true
  payload_version_reply:
    seq:
      - id: version_bytes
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
enums:
  command_op:
    0x01: power
    0x36: part_enable
