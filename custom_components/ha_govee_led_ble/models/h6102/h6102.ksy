meta:
  id: h6102
  title: Govee H6102 BLE protocol
  endian: le
  imports:
    - ../../protocol/blocks/framing
    - ../../protocol/blocks/standard_commands
    - ../../protocol/blocks/early_commands
    - ../../protocol/blocks/early_whole_colour
    - ../../protocol/blocks/masked_colour
    - ../../protocol/blocks/masked_music
    - ../../protocol/blocks/retained_music
    - ../../protocol/blocks/standard_queries
    - ../../protocol/blocks/standard_status
    - ../../protocol/blocks/selectors
    - ../../protocol/blocks/whole_colour
    - ../../protocol/blocks/segment_page
    - ../../protocol/blocks/colour_segment_page
    - ../../protocol/blocks/lamp_reports
    - ../../protocol/blocks/command_ack
    - ../../protocol/blocks/upload
    - ../../protocol/blocks/early_upload
    - ../../protocol/blocks/effect_bodies
doc: An LED strip that lights the wall behind a TV in several colours at once.
enums:
  command_op:
    0x01: power
    0x04: brightness
    0x05: multi
    0x0e: current_limit
    0x14: gradual_early
    0xa3: gradual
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
  command_write:
    seq:
      - id: opcode
        type: u1
        enum: command_op
        valid:
          any-of: [command_op::power, command_op::brightness, command_op::multi, command_op::current_limit, command_op::gradual_early, command_op::gradual]
      - id: body
        size: 17
        type:
          switch-on: opcode
          cases:
            'command_op::power': standard_commands::power_cmd
            'command_op::brightness': early_commands::brightness_register
            'command_op::multi': multi
            'command_op::current_limit': standard_commands::flag_cmd
            'command_op::gradual_early': standard_commands::flag_cmd
            'command_op::gradual': standard_commands::flag_cmd
  multi:
    seq:
      - id: sub
        type: u1
        valid:
          any-of: [0x01, 0x02, 0x04, 0x0a, 0x0b, 0x11, 0x13, 0x15]
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            0x01: retained_music::music_selector
            0x02: early_whole_colour::colour
            0x04: selectors::scene_with_music
            0x0a: selectors::diy_selector
            0x0b: masked_colour::colour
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
            - standard_queries::domain::colour_segments
            - standard_queries::domain::segments
            - standard_queries::domain::current_limit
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
            'standard_queries::domain::colour_segments': standard_queries::segment_query_body(4)
            'standard_queries::domain::segments': standard_queries::segment_query_body(5)
            'standard_queries::domain::current_limit': standard_queries::zero_body
            'standard_queries::domain::gradual': standard_queries::zero_body
            'standard_queries::domain::gradual_early': standard_queries::zero_body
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
          any-of: [framing::prefix::query, framing::prefix::command, framing::prefix::byte_index_upload, framing::prefix::early_upload, framing::prefix::report]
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
            - standard_status::domain::colour_segments
            - standard_status::domain::segments
            - standard_status::domain::current_limit
            - standard_status::domain::gradual
            - standard_status::domain::gradual_early
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::power': standard_status::power_body
            'standard_status::domain::brightness': standard_status::brightness_body
            'standard_status::domain::colour_mode': mode_reply
            'standard_status::domain::firmware': standard_status::version_body
            'standard_status::domain::hardware': standard_status::hardware_version_body
            'standard_status::domain::colour_segments': colour_segment_page(segment_count, 4)
            'standard_status::domain::segments': segment_page(segment_count, segment_group_size, false)
            'standard_status::domain::current_limit': standard_status::current_limit_body
            'standard_status::domain::gradual': standard_status::flag_body
            'standard_status::domain::gradual_early': standard_status::flag_body
  mode_reply:
    seq:
      - id: selector
        type: u1
        valid:
          any-of: [0x02, 0x0b, 0x0d, 0x15, 0x04, 0x0a, 0x01, 0x11, 0x13]
      - id: mode_body
        size: 16
        type:
          switch-on: selector
          cases:
            0x02: colour_reply
            0x0b: colour_reply
            0x0d: colour_reply
            0x15: standard_status::static_mode
            0x04: scene_reply
            0x0a: standard_status::diy_mode
            0x01: retained_music::music_selector
            0x11: music_reply
            0x13: music_reply
    instances:
      mode:
        value: 'selector == 0x02 or selector == 0x0b or selector == 0x0d ? standard_status::colour_mode::whole_static : (selector == 0x15 ? standard_status::colour_mode::static : (selector == 0x04 ? standard_status::colour_mode::scene : (selector == 0x0a ? standard_status::colour_mode::diy : standard_status::colour_mode::music)))'
  scene_reply:
    doc: Firmware before 1.03.01 reads only the first byte. The remapped controller reads both.
    seq:
      - id: scene_id
        type: u2le
      - id: unknown_tail
        size-eos: true
    instances:
      legacy_scene_id:
        pos: 0
        type: u1
  colour_reply:
    doc: |
      Standalone colour chooses the flagged interpretation by resolved identity.
      Sectioned colour comes from pages; retain both raw Kelvin layouts without
      choosing one from the mode tag.
    instances:
      flagged:
        pos: 0
        type: whole_colour::flagged_reply
      signed_kelvin:
        pos: 0
        type: whole_colour::signed_kelvin_reply
      modern:
        pos: 0
        type: modern_colour_reply
  modern_colour_reply:
    seq:
      - id: flag
        type: u1
      - id: kelvin
        type: s2be
      - id: unknown_tail
        size-eos: true
  music_reply:
    doc: Mode and sensitivity are retained; firmware-dependent style and RGB tails stay opaque.
    seq:
      - id: mode_id
        type: u1
      - id: sensitivity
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
        type: effect_bodies::early_palette(effect_bodies::destination_policy::numbered)
