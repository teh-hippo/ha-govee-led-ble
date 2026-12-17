meta:
  id: hzcompact
  title: Test-only compact music lamp
  endian: le
  imports:
    - hrgbic
    - /protocol/blocks/compact_music
    - /protocol/blocks/standard_commands
    - /protocol/blocks/lamp_reports
    - /protocol/blocks/command_ack
    - /protocol/blocks/upload
types:
  write:
    seq:
      - id: header
        type: u1
        valid:
          any-of: [0x33, 0xaa, 0xa3]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            0x33: command
            0xaa: hrgbic::status_query
            0xa3: upload::frame_body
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
        valid:
          any-of: [0xaa, 0x33, 0xa3, 0xee]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            0xaa: hrgbic::status_reply(segment_count, segment_group_size)
            0xee: lamp_reports
            _: command_ack::ack(header)
      - id: checksum
        type: u1
  command:
    seq:
      - id: opcode
        type: u1
        enum: standard_commands::command_op
        valid:
          any-of:
            - standard_commands::command_op::power
            - standard_commands::command_op::brightness
            - standard_commands::command_op::multi
      - id: body
        size: 17
        type:
          switch-on: opcode
          cases:
            'standard_commands::command_op::power': standard_commands::power_cmd
            'standard_commands::command_op::brightness': standard_commands::brightness_cmd
            'standard_commands::command_op::multi': multi
  multi:
    seq:
      - id: sub
        type: u1
        enum: standard_commands::multi_sub
        valid:
          any-of:
            - standard_commands::multi_sub::music
            - standard_commands::multi_sub::static
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            'standard_commands::multi_sub::music': selector
            'standard_commands::multi_sub::static': standard_commands::static_cmd
  selector:
    seq:
      - id: mode
        type: u1
        enum: compact_music::mode_code
        valid:
          in-enum: true
      - id: sensitivity
        type: u1
      - id: padding
        size-eos: true
  upload_body:
    seq:
      - id: header
        type: upload::header
      - id: subtype
        type: u1
        valid: 0x41
      - id: body
        type: compact_music
