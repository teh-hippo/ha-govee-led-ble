meta:
  id: h6125
  title: Govee H6125 BLE protocol
  endian: le
  imports:
    - ../../protocol/blocks/framing
    - ../../protocol/blocks/standard_commands
    - ../../protocol/blocks/standard_queries
    - ../../protocol/blocks/standard_status
    - ../../protocol/blocks/lamp_reports
    - ../../protocol/blocks/selectors
    - ../../protocol/blocks/segment_page
    - ../../protocol/blocks/colour_segment_page
    - ../../protocol/blocks/command_ack
    - ../../protocol/blocks/upload
    - ../../protocol/blocks/early_upload
    - ../../protocol/blocks/early_commands
    - ../../protocol/blocks/masked_music
    - ../../protocol/blocks/masked_colour
    - ../../protocol/blocks/effect_bodies
doc: An LED strip that can display different colours along its length.
types:
  write:
    seq:
      - id: header
        type: u1
        enum: framing::prefix
        valid:
          any-of: [framing::prefix::command, framing::prefix::query, framing::prefix::byte_index_upload, framing::prefix::early_upload]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            'framing::prefix::command': command_write
            'framing::prefix::query': status_query
            'framing::prefix::byte_index_upload': upload::frame_body
            'framing::prefix::early_upload': early_upload::frame_body
      - id: checksum
        type: u1
  notify:
    doc: Segment-page cardinality and layout follow the resolved model identity.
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
          any-of: [framing::prefix::query, framing::prefix::command, framing::prefix::early_upload, framing::prefix::byte_index_upload, framing::prefix::report]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            'framing::prefix::query': status_reply(segment_count, segment_group_size)
            'framing::prefix::report': lamp_reports
            _: command_ack::ack(header.to_i)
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
            - standard_commands::command_op::gradual_early
      - id: body
        size: 17
        type:
          switch-on: opcode
          cases:
            'standard_commands::command_op::power': standard_commands::power_cmd
            'standard_commands::command_op::brightness': early_commands::brightness_register
            'standard_commands::command_op::multi': multi
            'standard_commands::command_op::gradual': standard_commands::flag_cmd
            'standard_commands::command_op::gradual_early': standard_commands::flag_cmd
  multi:
    seq:
      - id: sub
        type: u1
        valid:
          any-of:
            - 0x04
            - 0x0a
            - 0x0b
            - 0x0c
            - 0x11
            - 0x13
            - 0x15
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            0x04: selectors::scene_with_music
            0x0a: selectors::diy_selector
            0x0b: masked_colour::colour
            0x0c: early_commands::music_selector
            0x11: masked_music::music_selector
            0x13: selectors::music_selector
            0x15: standard_commands::static_cmd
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
            - standard_queries::domain::colour_segments
            - standard_queries::domain::gradual
            - standard_queries::domain::gradual_early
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
            'standard_queries::domain::colour_segments': standard_queries::segment_query_body(4)
            'standard_queries::domain::gradual': standard_queries::zero_body
            'standard_queries::domain::gradual_early': standard_queries::zero_body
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
            - standard_status::domain::segments
            - standard_status::domain::colour_segments
            - standard_status::domain::gradual
            - standard_status::domain::gradual_early
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::power': standard_status::power_body
            'standard_status::domain::brightness': standard_status::brightness_body
            'standard_status::domain::colour_mode': colour_mode_body
            'standard_status::domain::firmware': standard_status::version_body
            'standard_status::domain::hardware': standard_status::hardware_version_body
            'standard_status::domain::segments': segment_page(segment_count, segment_group_size, segment_group_size == 3)
            'standard_status::domain::colour_segments': colour_segment_page(segment_count, segment_group_size)
            'standard_status::domain::gradual': standard_status::flag_body
            'standard_status::domain::gradual_early': standard_status::flag_body
  colour_mode_body:
    seq:
      - id: selector
        type: u1
        valid:
          any-of: [0x04, 0x0a, 0x0b, 0x0c, 0x11, 0x13, 0x15]
      - id: mode_body
        size: 16
        type:
          switch-on: selector
          cases:
            0x0b: standard_status::static_mode
            0x0c: music_reply
            0x15: standard_status::static_mode
            0x04: standard_status::scene_mode
            0x0a: standard_status::diy_mode
            0x11: music_reply
            0x13: music_reply
    instances:
      mode:
        value: 'selector == 0x0b or selector == 0x15 ? standard_status::colour_mode::static : (selector == 0x04 ? standard_status::colour_mode::scene : (selector == 0x0a ? standard_status::colour_mode::diy : standard_status::colour_mode::music))'
  music_reply:
    seq:
      - id: mode_id
        type: u1
      - id: unknown_tail
        size-eos: true
  upload_body:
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
            - effect_bodies::upload_subtype::music_body
      - id: body
        size-eos: true
        type:
          switch-on: subtype
          cases:
            'effect_bodies::upload_subtype::palette_scene': effect_bodies::palette_scene
            'effect_bodies::upload_subtype::layered_effect': effect_bodies::layered_effect
            'effect_bodies::upload_subtype::paint_diy': effect_bodies::paint_diy
            'effect_bodies::upload_subtype::palette_diy': effect_bodies::palette_diy
            'effect_bodies::upload_subtype::music_body': effect_bodies::music_body
  early_upload_body:
    seq:
      - id: palette
        type: effect_bodies::early_palette(effect_bodies::destination_policy::unrestricted)
