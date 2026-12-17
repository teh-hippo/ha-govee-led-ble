meta:
  id: hindexed
  title: A test-only lamp with independently switched indexed parts
  imports:
    - /protocol/blocks/parts
    - /protocol/blocks/indexed_parts
    - /protocol/blocks/standard_commands
    - /protocol/blocks/standard_queries
    - /protocol/blocks/standard_status
    - /protocol/blocks/lamp_reports
    - /protocol/blocks/command_ack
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
            - standard_queries::domain::indexed_parts
            - standard_queries::domain::firmware
            - standard_queries::domain::hardware
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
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
            0x33: command_ack::ack(header)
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
            - standard_status::domain::indexed_parts
            - standard_status::domain::firmware
            - standard_status::domain::hardware
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::indexed_parts': indexed_parts::flags(3)
            'standard_status::domain::firmware': standard_status::version_body
            'standard_status::domain::hardware': standard_status::payload_version_body
  packed_report:
    seq:
      - id: report
        type: u1
        enum: lamp_reports::report
        valid: lamp_reports::report::detail
      - id: body
        size: 17
        type: indexed_parts::packed_status
enums:
  command_op:
    0x01: power
    0x36: part_enable
