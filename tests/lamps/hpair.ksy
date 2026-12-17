meta:
  id: hpair
  title: Test-only paired light protocol
  endian: be
  imports:
    - /protocol/blocks/paired_colour
    - /protocol/blocks/paired_music
    - /protocol/blocks/standard_status
    - /protocol/blocks/standard_commands
    - /protocol/blocks/standard_queries
    - /protocol/blocks/command_ack
    - /protocol/blocks/segment_page
types:
  upload_body:
    doc: No upload can reach this type; write accepts no upload frames.
    seq: []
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
            0x33: command
            0xaa: query
      - id: checksum
        type: u1
  command:
    seq:
      - id: opcode
        type: u1
        enum: standard_commands::command_op
        valid:
          any-of:
            - standard_commands::command_op::multi
            - standard_commands::command_op::power
      - id: body
        size: 17
        type:
          switch-on: opcode
          cases:
            'standard_commands::command_op::multi': multi
            'standard_commands::command_op::power': standard_commands::power_cmd
  multi:
    seq:
      - id: sub
        type: u1
        valid:
          any-of: [0x0c, 0x0d, 0x13]
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            0x0d: paired_colour::colour_write
            0x0c: paired_music::music_write(sub)
            0x13: paired_music::music_write(sub)
  query:
    seq:
      - id: domain
        type: u1
        enum: standard_queries::domain
        valid: standard_queries::domain::colour_mode
      - id: body
        type: standard_queries::colour_mode_query_body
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
          any-of: [0x33, 0xaa]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            0x33: command_ack::ack(header)
            0xaa: reply(segment_count, segment_group_size)
      - id: checksum
        type: u1
  reply:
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
            - standard_status::domain::colour_mode
            - standard_status::domain::segments
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::colour_mode': mode
            'standard_status::domain::segments': segment_page(segment_count, segment_group_size, true)
  mode:
    seq:
      - id: mode
        type: u1
        enum: standard_status::colour_mode
      - id: mode_body
        size: 16
        type:
          switch-on: mode
          cases:
            'standard_status::colour_mode::whole_static': paired_colour::ambiguous_reply
            'standard_status::colour_mode::static': paired_colour::segmented_reply
