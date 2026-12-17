meta:
  id: hpicture
  title: Test-only picture and capture video selector
  endian: le
  imports:
    - /protocol/blocks/standard_commands
    - /protocol/blocks/standard_queries
    - /protocol/blocks/standard_status
    - /protocol/blocks/selectors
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
        type: selectors::picture_capture_video_selector
  status_query:
    seq:
      - id: domain
        type: u1
        enum: standard_queries::domain
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_queries::domain::colour_mode': standard_queries::colour_mode_query_body
            'standard_queries::domain::hardware': standard_queries::hardware_query_body
            _: standard_queries::zero_body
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
          any-of: [0xaa, 0x33]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            0xaa: status_reply
            _: command_ack::ack(header)
      - id: checksum
        type: u1
  status_reply:
    seq:
      - id: domain
        type: u1
        enum: standard_status::domain
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::colour_mode': colour_mode
            'standard_status::domain::firmware': standard_status::version_body
            'standard_status::domain::hardware': standard_status::hardware_version_body
            'standard_status::domain::power': standard_status::power_body
            'standard_status::domain::brightness': standard_status::brightness_body
  colour_mode:
    seq:
      - id: mode
        type: u1
        enum: standard_status::colour_mode
        valid:
          in-enum: true
      - id: mode_body
        size: 16
        type:
          switch-on: mode
          cases:
            'standard_status::colour_mode::video': selectors::picture_capture_video_state
            'standard_status::colour_mode::static': standard_status::static_mode
            'standard_status::colour_mode::scene': standard_status::scene_mode
            'standard_status::colour_mode::diy': selectors::diy_selector
            'standard_status::colour_mode::music': selectors::music_selector
