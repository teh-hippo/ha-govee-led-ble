meta:
  id: h7025
  title: H7025 BLE protocol
  endian: le
  imports:
    - ../../protocol/blocks/framing
    - ../../protocol/blocks/bulb_music
    - ../../protocol/blocks/bulb_palette
    - ../../protocol/blocks/command_ack
    - ../../protocol/blocks/effect_bodies
    - ../../protocol/blocks/lamp_reports
    - ../../protocol/blocks/power_on
    - ../../protocol/blocks/segment_page
    - ../../protocol/blocks/selectors
    - ../../protocol/blocks/shared_values
    - ../../protocol/blocks/standard_commands
    - ../../protocol/blocks/standard_queries
    - ../../protocol/blocks/standard_status
    - ../../protocol/blocks/upload
doc: A string of colour-changing outdoor bulbs for patios and gardens.
enums:
  command_op:
    0x01: power
    0x04: brightness
    0x05: multi
    0x41: power_on_behaviour
types:
  write:
    seq:
      - id: header
        type: u1
        enum: framing::prefix
        valid:
          any-of: [framing::prefix::command, framing::prefix::query, framing::prefix::byte_index_upload]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            'framing::prefix::command': command_write
            'framing::prefix::query': status_query
            'framing::prefix::byte_index_upload': upload::frame_body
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
        enum: framing::prefix
        valid:
          any-of: [framing::prefix::query, framing::prefix::command, framing::prefix::byte_index_upload, framing::prefix::report]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            'framing::prefix::query': status_reply(segment_count, segment_group_size)
            'framing::prefix::report': lamp_reports
            'framing::prefix::byte_index_upload': upload_ack
            _: command_ack::ack(header.to_i)
      - id: checksum
        type: u1
  upload_ack:
    seq:
      - id: opcode
        type: u1
      - id: prefix
        type: u1
        if: opcode == 0x41 or opcode == 0x58
      - id: status
        type: u1
      - id: template_status
        type: u1
        if: opcode == 2
    instances:
      is_success:
        value: status == 0
      template_success:
        value: template_status == 0
        if: opcode == 2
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
            'command_op::power_on_behaviour': power_on::setting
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
            'standard_commands::multi_sub::scene': selectors::scene_with_music
            'standard_commands::multi_sub::diy': selectors::diy_selector
            'standard_commands::multi_sub::music': music_selector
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
            - standard_queries::domain::configured_strings
            - standard_queries::domain::power_on_behaviour
            - standard_queries::domain::segments
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_queries::domain::colour_mode': standard_queries::colour_mode_query_body
            'standard_queries::domain::hardware': standard_queries::hardware_query_body
            'standard_queries::domain::segments': standard_queries::segment_query_body(8)
            _: standard_queries::zero_body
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
            - standard_status::domain::configured_strings
            - standard_status::domain::power_on_behaviour
            - standard_status::domain::segments
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::power': standard_status::power_body
            'standard_status::domain::brightness': standard_status::brightness_body
            'standard_status::domain::colour_mode': colour_mode
            'standard_status::domain::firmware': standard_status::version_body
            'standard_status::domain::hardware': standard_status::hardware_version_body
            'standard_status::domain::configured_strings': standard_status::configured_strings_body
            'standard_status::domain::power_on_behaviour': power_on::reply_body
            'standard_status::domain::segments': segment_page(segment_count, segment_group_size, false)
  colour_mode:
    seq:
      - id: mode
        type: u1
        enum: standard_status::colour_mode
      - id: mode_body
        size: 16
        type:
          switch-on: mode
          cases:
            'standard_status::colour_mode::static': standard_status::static_mode
            'standard_status::colour_mode::scene': standard_status::scene_mode
            'standard_status::colour_mode::diy': standard_status::diy_mode
            'standard_status::colour_mode::music': music_mode
  music_selector:
    seq:
      - id: mode_id
        type: u1
        enum: bulb_music::mode_code
        valid:
          in-enum: true
      - id: sensitivity
        type: u1
      - id: style
        type: u1
        if: mode_id == bulb_music::mode_code::rhythm
      - id: has_fixed_colour
        type: u1
        if: mode_id == bulb_music::mode_code::rhythm
      - id: rgb
        type: shared_values::rgb
        if: mode_id == bulb_music::mode_code::rhythm and has_fixed_colour != 0
  music_mode:
    seq:
      - id: mode_id
        type: u1
      - id: sensitivity
        type: u1
  upload_body:
    seq:
      - id: header
        type: upload::header
      - id: subtype
        type: u1
        enum: effect_bodies::upload_subtype
        valid:
          any-of:
            - effect_bodies::upload_subtype::layered_effect
            - effect_bodies::upload_subtype::palette_diy
            - effect_bodies::upload_subtype::music_body
            - effect_bodies::upload_subtype::native_layers
      - id: body
        size-eos: true
        type:
          switch-on: subtype
          cases:
            'effect_bodies::upload_subtype::layered_effect': effect_bodies::layered_effect
            'effect_bodies::upload_subtype::palette_diy': effect_bodies::palette_diy
            'effect_bodies::upload_subtype::music_body': bulb_music
            'effect_bodies::upload_subtype::native_layers': bulb_palette
