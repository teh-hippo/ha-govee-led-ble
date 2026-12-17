meta:
  id: h6181
  title: H6181 BLE protocol
  endian: le
  imports:
    - ../../protocol/blocks/framing
    - ../../protocol/blocks/standard_commands
    - ../../protocol/blocks/standard_queries
    - ../../protocol/blocks/standard_status
    - ../../protocol/blocks/early_whole_colour
    - ../../protocol/blocks/whole_colour
    - ../../protocol/blocks/lamp_reports
    - ../../protocol/blocks/selectors
    - ../../protocol/blocks/command_ack
    - ../../protocol/blocks/upload
    - ../../protocol/blocks/early_upload
    - ../../protocol/blocks/effect_bodies
doc: An LED strip that adds coloured backlighting behind a TV.
enums:
  mode_selector:
    0x02: flagged_colour
    0x04: scene
    0x0a: diy
    0x0d: whole_static
    0x13: music
types:
  write:
    seq:
      - id: header
        type: u1
        enum: framing::prefix
        valid:
          any-of: [framing::prefix::command, framing::prefix::query, framing::prefix::early_upload, framing::prefix::byte_index_upload]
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
            'framing::prefix::query': status_reply
            'framing::prefix::report': unsolicited
            _: command_ack::ack(header.to_i)
      - id: checksum
        type: u1
  unsolicited:
    seq:
      - id: report
        type: u1
        enum: lamp_reports::report
        valid: lamp_reports::report::brightness
      - id: body
        type: brightness_reply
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
      - id: body
        size: 17
        type:
          switch-on: opcode
          cases:
            'standard_commands::command_op::power': standard_commands::power_cmd
            'standard_commands::command_op::brightness': brightness_write
            'standard_commands::command_op::multi': multi
  brightness_write:
    seq:
      - id: value
        type: u1
        valid:
          max: 254
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  multi:
    seq:
      - id: sub
        type: u1
        enum: mode_selector
        valid:
          in-enum: true
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            'mode_selector::flagged_colour': early_whole_colour::colour
            'mode_selector::whole_static': whole_colour::colour
            'mode_selector::scene': selectors::scene_with_music
            'mode_selector::diy': selectors::diy_selector
            'mode_selector::music': music_selector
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
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_queries::domain::power': standard_queries::zero_body
            'standard_queries::domain::brightness': standard_queries::zero_body
            'standard_queries::domain::colour_mode': mode_query
            'standard_queries::domain::firmware': standard_queries::zero_body
            'standard_queries::domain::hardware': standard_queries::hardware_query_body
  mode_query:
    seq:
      - id: selector
        contents: [0x01]
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  status_reply:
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
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::power': standard_status::power_body
            'standard_status::domain::brightness': brightness_reply
            'standard_status::domain::colour_mode': colour_mode_body
            'standard_status::domain::firmware': standard_status::version_body
            'standard_status::domain::hardware': standard_status::hardware_version_body
  brightness_reply:
    doc: A zero readback is retained as raw data but represents the minimum brightness.
    seq:
      - id: raw_value
        type: u1
      - id: unknown_tail
        size-eos: true
    instances:
      value:
        value: 'raw_value == 0 ? 1 : raw_value'
      percent:
        value: value
  colour_mode_body:
    seq:
      - id: selector
        type: u1
      - id: mode_body
        size: 16
        type:
          switch-on: selector
          cases:
            0x02: static_colour_reply
            0x0d: static_colour_reply
            0x04: standard_status::scene_mode
            0x0a: standard_status::diy_mode
            0x13: reported_music
    instances:
      mode:
        value: 'selector == 0x02 ? 0x0d : selector'
        enum: mode_selector
  static_colour_reply:
    seq:
      - id: colour
        size-eos: true
        type: whole_colour::ambiguous_reply
    instances:
      flagged:
        pos: 0
        type: flagged_colour_reply
      signed_kelvin:
        value: colour.signed_kelvin
  flagged_colour_reply:
    seq:
      - id: colour
        type: whole_colour::flagged_reply
    instances:
      rgb:
        value: colour.rgb
      companion:
        value: colour.companion
      is_kelvin:
        value: colour.is_kelvin
      white_without_temperature:
        value: >-
          colour.is_kelvin and (
            rgb.red == 255 and rgb.green == 255 and rgb.blue == 255 and
            companion.red == 0 and companion.green == 0 and companion.blue == 0
          )
        doc: A white direct colour with a zero companion reports white, not a measured temperature.
  reported_music:
    doc: A music report alone does not establish the complete settings needed to replay the effect.
    seq:
      - id: reported_code
        type: u1
      - id: sensitivity
        type: u1
      - id: unknown_tail
        size-eos: true
  music_selector:
    seq:
      - id: selector
        type: selectors::music_selector
        valid:
          expr: >-
            ((_.mode_id == selectors::music_mode::dynamic or _.mode_id == selectors::music_mode::soft) and
              _.style == 0 and _.has_fixed_colour <= 1 or
              _.mode_id == selectors::music_mode::bloom or _.mode_id == selectors::music_mode::shiny) and
              _.sensitivity <= 99
      - id: padding
        type: standard_queries::zero_body
  early_upload_body:
    seq:
      - id: palette
        type: effect_bodies::early_palette(effect_bodies::destination_policy::fixed)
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
            - effect_bodies::upload_subtype::palette_diy
            - effect_bodies::upload_subtype::music_body
      - id: body
        size-eos: true
        type:
          switch-on: subtype
          cases:
            'effect_bodies::upload_subtype::palette_scene': effect_bodies::palette_scene
            'effect_bodies::upload_subtype::palette_diy': effect_bodies::palette_diy
            'effect_bodies::upload_subtype::music_body': music_upload
  music_upload:
    seq:
      - id: body
        type: effect_bodies::music_body
        valid:
          expr: >-
            (1 <= _.num_palette and _.num_palette <= 8) and
            (_.mode == selectors::music_mode::bloom or _.mode == selectors::music_mode::shiny)
