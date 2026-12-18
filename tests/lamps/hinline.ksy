meta:
  id: hinline
  title: Test-only inline video protocol
  endian: le
  imports:
    - /protocol/blocks/standard_commands
    - /protocol/blocks/standard_queries
    - /protocol/blocks/standard_status
    - /protocol/blocks/selectors
    - /protocol/blocks/command_ack
    - /protocol/blocks/video_settings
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
            0x33: command
            0xaa: query
      - id: checksum
        type: u1
  command:
    seq:
      - id: opcode
        type: u1
        enum: standard_commands::command_op
        valid: standard_commands::command_op::multi
      - id: body
        size: 17
        type: multi
  multi:
    seq:
      - id: sub
        type: u1
        enum: standard_commands::multi_sub
        valid: standard_commands::multi_sub::video
      - id: sub_body
        size: 16
        type: selectors::inline_zone_video_selector
  query:
    seq:
      - id: domain
        type: u1
        enum: standard_queries::domain
        valid:
          any-of:
            - standard_queries::domain::power
            - standard_queries::domain::colour_mode
            - standard_queries::domain::relative_brightness
            - standard_queries::domain::firmware
            - standard_queries::domain::hardware
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_queries::domain::power': standard_queries::zero_body
            'standard_queries::domain::colour_mode': standard_queries::colour_mode_query_body
            'standard_queries::domain::relative_brightness': video_settings::relative_brightness_query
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
          any-of: [0x33, 0xaa]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            0x33: command_ack::ack(header)
            0xaa: reply
      - id: checksum
        type: u1
  reply:
    seq:
      - id: domain
        type: u1
        enum: standard_status::domain
        valid:
          any-of:
            - standard_status::domain::power
            - standard_status::domain::colour_mode
            - standard_status::domain::relative_brightness
            - standard_status::domain::firmware
            - standard_status::domain::hardware
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::power': standard_status::power_body
            'standard_status::domain::colour_mode': standard_status::inline_zone_colour_mode_body
            'standard_status::domain::relative_brightness': video_settings::relative_brightness
            'standard_status::domain::firmware': standard_status::version_body
            'standard_status::domain::hardware': standard_status::hardware_version_body
