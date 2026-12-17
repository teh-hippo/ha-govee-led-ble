meta:
  id: h6022
  title: H6022 BLE protocol
  endian: le
  imports:
    - ../../protocol/blocks/framing
    - ../../protocol/blocks/compact_music
    - ../../protocol/blocks/effect_bodies
    - ../../protocol/blocks/matrix_layers
    - ../../protocol/blocks/standard_commands
    - ../../protocol/blocks/standard_queries
    - ../../protocol/blocks/standard_status
    - ../../protocol/blocks/whole_colour
    - ../../protocol/blocks/lamp_reports
    - ../../protocol/blocks/command_ack
    - ../../protocol/blocks/shared_values
    - ../../protocol/blocks/selectors
    - ../../protocol/blocks/upload
doc: A colour-changing table lamp for ambient lighting.
enums:
  command_op:
    0x01: power
    0x04: brightness
    0x05: multi
  domain:
    0x01: power
    0x04: brightness
    0x05: colour_mode
    0x06: firmware
    0x07: hardware
    0xa3: gradual
types:
  upload_body:
    seq:
      - id: header
        type: upload::header
      - id: subtype
        type: u1
        valid:
          any-of: [0x04, 0x41, 0x58]
      - id: body
        type:
          switch-on: subtype
          cases:
            0x04: effect_bodies::palette_diy
            0x41: compact_music
            0x58: matrix_scene
  matrix_scene:
    seq:
      - id: discriminator
        type: u1
        enum: matrix_layers::marker
        valid: matrix_layers::marker::upload
      - id: layers
        type: matrix_layers
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  write:
    seq:
      - id: header
        type: u1
        enum: framing::prefix
        valid:
          any-of: [framing::prefix::command, framing::prefix::byte_index_upload, framing::prefix::query]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            'framing::prefix::command': command
            'framing::prefix::byte_index_upload': upload::frame_body
            'framing::prefix::query': status_query
      - id: checksum
        type: u1
  command:
    seq:
      - id: opcode
        type: u1
        enum: command_op
        valid:
          in-enum: true
      - id: body
        size: 17
        type:
          switch-on: opcode.to_i
          cases:
            0x01: standard_commands::power_cmd
            0x04: standard_commands::brightness_cmd
            0x05: mode
  status_query:
    seq:
      - id: domain
        type: u1
        enum: domain
        valid:
          in-enum: true
      - id: body
        size: 17
        type:
          switch-on: domain.to_i
          cases:
            0x05: mode_query
            0x07: standard_queries::hardware_query_body
            _: standard_queries::zero_body
  mode_query:
    seq:
      - id: selector
        contents: [0x01]
      - id: zeros
        type: standard_queries::zero_body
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
          any-of: [framing::prefix::query, framing::prefix::command, framing::prefix::byte_index_upload, framing::prefix::report]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            'framing::prefix::query': status_reply
            'framing::prefix::report': lamp_reports
            'framing::prefix::byte_index_upload': upload_ack
            _: command_ack::ack(header.to_i)
      - id: checksum
        type: u1
  upload_ack:
    doc: Catalogue matrix scenes use byte 2; authored drawings use byte 3.
    seq:
      - id: opcode
        type: u1
      - id: music_prefix
        type: u1
        if: opcode == 0x41
      - id: status
        type: u1
      - id: tail
        size-eos: true
    instances:
      is_success:
        value: status == 0
      template_success:
        value: tail[0] == 0
        if: opcode == 0x58
  status_reply:
    seq:
      - id: domain
        type: u1
        enum: domain
        valid:
          in-enum: true
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'domain::power': standard_status::power_body
            'domain::brightness': standard_status::brightness_body
            'domain::colour_mode': mode_reply
            'domain::firmware': standard_status::version_body
            'domain::hardware': standard_status::hardware_version_body
            'domain::gradual': standard_status::flag_body
  mode_reply:
    seq:
      - id: mode
        type: u1
        enum: standard_status::colour_mode
        valid:
          any-of:
            - standard_status::colour_mode::whole_static
            - standard_status::colour_mode::scene
            - standard_status::colour_mode::music
            - standard_status::colour_mode::diy
      - id: mode_body
        size: 16
        type:
          switch-on: mode
          cases:
            'standard_status::colour_mode::whole_static': whole_reply
            'standard_status::colour_mode::scene': standard_status::scene_mode
            'standard_status::colour_mode::music': selectors::music_selector
            'standard_status::colour_mode::diy': standard_status::diy_mode
  whole_reply:
    seq:
      - id: rgb
        type: shared_values::rgb
      - id: raw_kelvin
        type: s2be
      - id: companion
        type: shared_values::rgb
      - id: unknown_tail
        size-eos: true
    instances:
      kelvin:
        value: 'raw_kelvin <= 0 ? 0 : (raw_kelvin < 2200 ? 2200 : (raw_kelvin > 6500 ? 6500 : raw_kelvin))'
  mode:
    seq:
      - id: sub
        type: u1
        enum: standard_commands::multi_sub
        valid:
          any-of:
            - standard_commands::multi_sub::scene
            - standard_commands::multi_sub::diy
            - standard_commands::multi_sub::whole_static
            - standard_commands::multi_sub::music
      - id: sub_body
        size: 16
        type:
          switch-on: sub.to_i
          cases:
            0x04: selectors::scene_with_music
            0x0a: selectors::diy_selector
            0x0d: whole_colour::colour
            0x13: music_selector
  music_selector:
    seq:
      - id: mode
        type: u1
        enum: compact_music::mode_code
        valid:
          in-enum: true
      - id: sensitivity
        type: u1
        valid:
          max: 99
