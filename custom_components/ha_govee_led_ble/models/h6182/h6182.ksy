meta:
  id: h6182
  title: H6182 BLE protocol
  endian: le
  imports:
    - ../../protocol/blocks/framing
    - ../../protocol/blocks/lamp_reports
    - ../../protocol/blocks/standard_commands
    - ../../protocol/blocks/standard_queries
    - ../../protocol/blocks/standard_status
    - ../../protocol/blocks/shared_values
    - ../../protocol/blocks/early_whole_colour
    - ../../protocol/blocks/whole_colour
    - ../../protocol/blocks/whole_music
    - ../../protocol/blocks/selectors
    - ../../protocol/blocks/upload
    - ../../protocol/blocks/early_upload
    - ../../protocol/blocks/effect_bodies
doc: An LED strip that adds coloured backlighting behind a TV.
enums:
  mode_selector:
    0x02: flagged_colour
    0x03: single_music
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
            'framing::prefix::report': brightness_only_reply
            _: ack_reply(header.to_i)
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
      - id: body
        size: 17
        type:
          switch-on: opcode
          cases:
            'standard_commands::command_op::power': standard_commands::power_cmd
            'standard_commands::command_op::brightness': brightness_write
            'standard_commands::command_op::multi': multi
  brightness_write:
    doc: A percentage, or a register from 20 to 254 on original Telink boards.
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
            'mode_selector::single_music': whole_music::single_music
            'mode_selector::music': music_selector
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
            'standard_status::domain::power': power_reply
            'standard_status::domain::brightness': brightness_reply
            'standard_status::domain::colour_mode': colour_mode_body
            'standard_status::domain::firmware': version_reply
            'standard_status::domain::hardware': hardware_version_reply
  colour_mode_body:
    seq:
      - id: selector
        type: u1
      - id: mode_body
        size: 16
        type:
          switch-on: selector
          cases:
            0x02: static_colour_mode
            0x0d: static_colour_mode
            0x03: single_music_reply
            0x04: scene_reply
            0x0a: diy_reply
            0x13: music_mode_body
    instances:
      mode:
        value: 'selector == 0x02 ? 0x0d : selector == 0x03 ? 0x13 : selector'
        enum: mode_selector
  static_colour_mode:
    doc: |
      The original controller sends a Kelvin flag after the direct RGB, 1 when
      the companion RGB carries a temperature. The 2/1 controller sends the
      Kelvin value there instead, whose high byte is never 1 within 2000 to 9000.
    seq:
      - id: rgb
        type: shared_values::rgb
      - id: kelvin_flag
        type: u1
      - id: companion
        type: shared_values::rgb
      - id: unknown_tail
        size-eos: true
    instances:
      is_kelvin:
        value: kelvin_flag == 1
      kelvin:
        value: 'kelvin_flag > 1 ? kelvin_flag << 8 | companion.red : 0'
  music_mode_body:
    seq:
      - id: selector
        type: music_reply
      - id: unknown_tail
        size-eos: true
    instances:
      mode_id:
        value: selector.mode_id
        if: >-
          selector.mode_id == selectors::music_mode::dynamic or selector.mode_id == selectors::music_mode::soft or
          selector.mode_id == selectors::music_mode::bloom or selector.mode_id == selectors::music_mode::shiny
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
          expr: '_.mode == selectors::music_mode::bloom or _.mode == selectors::music_mode::shiny'
  power_reply:
    doc: Only the first byte is power.
    seq:
      - id: is_on
        type: u1
      - id: unknown_tail
        size-eos: true
  brightness_reply:
    doc: Only the first byte is the level.
    seq:
      - id: percent
        type: u1
      - id: unknown_tail
        size-eos: true
  single_music_reply:
    doc: The only music mode, so its reply carries no mode code; it is dynamic, code 0.
    seq:
      - id: colour_flag
        type: u1
      - id: raw_sensitivity
        type: u1
      - id: rgb
        type: shared_values::rgb
        if: colour_flag != 0
      - id: unknown_tail
        size-eos: true
    instances:
      sensitivity:
        value: 'raw_sensitivity > 99 ? 99 : raw_sensitivity'
      mode_id:
        value: 0
  scene_reply:
    seq:
      - id: scene_id
        type: u2le
      - id: unknown_tail
        size-eos: true
  diy_reply:
    doc: The reference reads a signed number. Keep its unsigned wire identity for comparison with outgoing selectors.
    seq:
      - id: signed_code
        type: s2le
      - id: unknown_tail
        size-eos: true
    instances:
      code:
        value: signed_code & 0xffff
  music_reply:
    doc: >
      Modes with an uploaded body report only the mode and sensitivity. The others add a style, and a colour when the fixed-colour
      flag is not zero.
    seq:
      - id: mode_id
        type: u1
        enum: selectors::music_mode
      - id: sensitivity
        type: u1
      - id: style
        type: u1
        if: has_inline_style
      - id: has_fixed_colour
        type: u1
        if: has_inline_style
      - id: rgb
        type: shared_values::rgb
        if: has_inline_style and has_fixed_colour != 0
    instances:
      has_inline_style:
        value: >-
          mode_id == selectors::music_mode::rhythm or mode_id == selectors::music_mode::spectrum or mode_id == selectors::music_mode::energetic
          or mode_id == selectors::music_mode::rolling or mode_id == selectors::music_mode::dynamic or mode_id == selectors::music_mode::soft
  version_reply:
    seq:
      - id: text_bytes
        size-eos: true
  hardware_version_reply:
    seq:
      - id: prefix
        contents: [0x03]
      - id: text_bytes
        size-eos: true
  brightness_only_reply:
    seq:
      - id: report
        type: u1
        enum: lamp_reports::report
        valid: lamp_reports::report::brightness
      - id: body
        type: lamp_reports_brightness_reply
  lamp_reports_brightness_reply:
    seq:
      - id: value
        doc: As the model's brightness reply carries it.
        type: u1
      - id: unknown_tail
        size-eos: true
  ack_reply:
    params:
      - id: protocol
        type: u1
    seq:
      - id: opcode
        type: u1
      - id: unknown_upload_prefix
        type: u1
        if: is_upload and (opcode == effect_bodies::upload_subtype::music_body.to_i or opcode == effect_bodies::upload_subtype::native_layers.to_i)
      - id: status
        type: u1
      - id: unknown_tail
        size-eos: true
    instances:
      is_upload:
        value: protocol == framing::prefix::byte_index_upload.to_i
      is_success:
        value: status == 0
      template_status:
        doc: Absolute byte 3 when byte 2 is a template upload prefix.
        value: unknown_tail[0]
        if: is_upload and opcode == effect_bodies::upload_subtype::layered_effect.to_i
      template_success:
        value: template_status == 0
        if: is_upload and opcode == effect_bodies::upload_subtype::layered_effect.to_i
