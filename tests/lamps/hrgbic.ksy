meta:
  id: hrgbic
  title: Test-only HRGBIC protocol
  endian: le
  imports:
    - /protocol/blocks/standard_commands
    - /protocol/blocks/standard_queries
    - /protocol/blocks/standard_status
    - /protocol/blocks/low_blue_light
    - /protocol/blocks/lamp_reports
    - /protocol/blocks/selectors
    - /protocol/blocks/segment_page
    - /protocol/blocks/command_ack
    - /protocol/blocks/upload
    - /protocol/blocks/effect_bodies
    - /protocol/blocks/sized_palette_diy
doc: A test-only lamp for standard RGBIC frames and uploads.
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
            0x33: command_write
            0xaa: status_query
            0xa3: upload::frame_body
      - id: checksum
        type: u1
  notify:
    doc: Every model's notify takes its segment count and the segment page size its rules give.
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
            0xaa: status_reply(segment_count, segment_group_size)
            0xee: lamp_reports
            _: command_ack::ack(header)
      - id: checksum
        type: u1
  command_write:
    seq:
      - id: opcode
        type: u1
        enum: standard_commands::command_op
        valid:
          any-of:
            - standard_commands::command_op::power
            - standard_commands::command_op::brightness
            - standard_commands::command_op::multi
            - standard_commands::command_op::gradual
            - standard_commands::command_op::low_blue_light
      - id: body
        size: 17
        type:
          switch-on: opcode
          cases:
            'standard_commands::command_op::power': standard_commands::power_cmd
            'standard_commands::command_op::brightness': standard_commands::brightness_cmd
            'standard_commands::command_op::multi': multi
            'standard_commands::command_op::gradual': standard_commands::flag_cmd
            'standard_commands::command_op::low_blue_light': low_blue_light::set_body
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
            'standard_commands::multi_sub::scene': selectors::scene_activate
            'standard_commands::multi_sub::diy': selectors::diy_selector
            'standard_commands::multi_sub::music': selectors::music_selector
            'standard_commands::multi_sub::static': standard_commands::static_cmd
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
            - standard_queries::domain::segments
            - standard_queries::domain::low_blue_light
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
            'standard_queries::domain::segments': standard_queries::segment_query_body(5)
            'standard_queries::domain::low_blue_light': low_blue_light::query_body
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
            - standard_status::domain::physical_ic_count
            - standard_status::domain::gradual
            - standard_status::domain::segments
            - standard_status::domain::low_blue_light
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
            'standard_status::domain::physical_ic_count': standard_status::physical_ic_count_body
            'standard_status::domain::gradual': standard_status::flag_body
            'standard_status::domain::segments': segment_page(segment_count, segment_group_size, true)
            'standard_status::domain::low_blue_light': standard_status::low_blue_light_body
  upload_body:
    doc: A reassembled upload, including its zero padding to whole frames.
    seq:
      - id: header
        type: upload::header
      - id: subtype
        type: u1
        enum: effect_bodies::upload_subtype
        valid:
          any-of:
            - effect_bodies::upload_subtype::palette_scene
            - effect_bodies::upload_subtype::layered_effect
            - effect_bodies::upload_subtype::paint_diy
            - effect_bodies::upload_subtype::palette_diy
            - effect_bodies::upload_subtype::graffiti_scene
            - effect_bodies::upload_subtype::music_body
            - effect_bodies::upload_subtype::native_layers
      - id: body
        size-eos: true
        type:
          switch-on: subtype
          cases:
            'effect_bodies::upload_subtype::palette_scene': effect_bodies::palette_scene
            'effect_bodies::upload_subtype::layered_effect': effect_bodies::layered_effect
            'effect_bodies::upload_subtype::paint_diy': effect_bodies::paint_diy
            'effect_bodies::upload_subtype::palette_diy': effect_bodies::palette_diy
            'effect_bodies::upload_subtype::graffiti_scene': effect_bodies::graffiti_scene_body
            'effect_bodies::upload_subtype::music_body': effect_bodies::music_body
            'effect_bodies::upload_subtype::native_layers': sized_palette_upload
  sized_palette_upload:
    seq:
      - id: body
        type: sized_palette_diy
      - id: padding
        type: u1
        valid: 0
        repeat: eos
