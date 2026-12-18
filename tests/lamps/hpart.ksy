meta:
  id: hpart
  title: A test-only lamp with two parts
  endian: le
  imports:
    - /protocol/blocks/standard_commands
    - /protocol/blocks/standard_queries
    - /protocol/blocks/standard_status
    - /protocol/blocks/lamp_reports
    - /protocol/blocks/segment_page
    - /protocol/blocks/command_ack
    - /protocol/blocks/light_count
    - /protocol/blocks/parts
    - /protocol/blocks/power_on
doc: |
  Not a real lamp: the shape a lamp with parts takes, for tests of what parts share.
  A panel (part 0) and a ring (part 1) over fifteen segments, each switched by the
  part enable command and reported in the light status report.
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
          any-of: [0xaa, 0x33, 0xee]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            0xaa: status_reply(segment_count, segment_group_size)
            0xee: lamp_reports
            _: command_ack::ack(header)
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
            'command_op::part_enable': parts::enable
            'command_op::combined_enable': parts::combined
            'command_op::swap': parts::empty
            'command_op::power_on_behaviour': power_on::setting
            'command_op::brightness_mode': standard_commands::brightness_mode_cmd
            'command_op::light_count': light_count::operation
            'command_op::gradual': standard_commands::flag_cmd
            'command_op::gradual_early': standard_commands::flag_cmd
            'command_op::current_limit': standard_commands::flag_cmd
  multi:
    seq:
      - id: sub
        type: u1
        enum: standard_commands::multi_sub
        valid:
          any-of:
            - standard_commands::multi_sub::static
      - id: sub_body
        size: 16
        type: standard_commands::static_cmd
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
            - standard_queries::domain::firmware
            - standard_queries::domain::hardware
            - standard_queries::domain::current_limit
            - standard_queries::domain::gradual
            - standard_queries::domain::gradual_early
            - standard_queries::domain::physical_ic_count
            - standard_queries::domain::parts
            - standard_queries::domain::power_on_behaviour
            - standard_queries::domain::brightness_mode
            - standard_queries::domain::segments
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_queries::domain::power': standard_queries::zero_body
            'standard_queries::domain::brightness': standard_queries::zero_body
            'standard_queries::domain::colour_mode': standard_queries::colour_mode_query_body
            'standard_queries::domain::firmware': standard_queries::zero_body
            'standard_queries::domain::hardware': standard_queries::hardware_query_body
            'standard_queries::domain::current_limit': standard_queries::zero_body
            'standard_queries::domain::gradual': standard_queries::zero_body
            'standard_queries::domain::gradual_early': standard_queries::zero_body
            'standard_queries::domain::physical_ic_count': standard_queries::zero_body
            'standard_queries::domain::parts': standard_queries::zero_body
            'standard_queries::domain::power_on_behaviour': power_on::query_body
            'standard_queries::domain::brightness_mode': standard_queries::zero_body
            'standard_queries::domain::segments': standard_queries::segment_query_body(6)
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
            - standard_status::domain::brightness
            - standard_status::domain::colour_mode
            - standard_status::domain::firmware
            - standard_status::domain::hardware
            - standard_status::domain::current_limit
            - standard_status::domain::gradual
            - standard_status::domain::gradual_early
            - standard_status::domain::physical_ic_count
            - standard_status::domain::parts
            - standard_status::domain::power_on_behaviour
            - standard_status::domain::brightness_mode
            - standard_status::domain::segments
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::power': standard_status::power_body
            'standard_status::domain::brightness': standard_status::brightness_body
            'standard_status::domain::colour_mode': standard_status::colour_mode_body
            'standard_status::domain::firmware': standard_status::version_body
            'standard_status::domain::hardware': standard_status::hardware_version_body
            'standard_status::domain::current_limit': standard_status::current_limit_body
            'standard_status::domain::gradual': standard_status::flag_body
            'standard_status::domain::gradual_early': standard_status::flag_body
            'standard_status::domain::physical_ic_count': standard_status::physical_ic_count_body
            'standard_status::domain::parts': standard_status::parts_body
            'standard_status::domain::power_on_behaviour': power_on::reply_body
            'standard_status::domain::brightness_mode': standard_status::brightness_mode_body
            'standard_status::domain::segments': segment_page(segment_count, segment_group_size, true)
enums:
  command_op:
    0x01: power
    0x04: brightness
    0x05: multi
    0x0e: current_limit
    0x14: gradual_early
    0x30: part_enable
    0x33: combined_enable
    0x34: swap
    0x41: power_on_behaviour
    0x45: brightness_mode
    0x46: light_count
    0xa3: gradual
