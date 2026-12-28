meta:
  id: h6008
  title: Govee H6008 BLE protocol
  endian: le
  imports:
    - ../../protocol/blocks/framing
    - ../../protocol/blocks/shared_values
    - ../../protocol/blocks/standard_commands
    - ../../protocol/blocks/standard_queries
    - ../../protocol/blocks/standard_status
    - ../../protocol/blocks/lamp_reports
    - ../../protocol/blocks/upload
    - ../../protocol/blocks/effect_bodies
doc: >
  The H6008 Smart LED Bulb is a single RGBWW bulb with whole-bulb dimming,
  RGB colour, 2700–6500 K white, built-in scenes and custom palette effects.
  BLE Wi-Fi component revision reads (0x20 and 0x21) do not govern these controls.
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
            'framing::prefix::query': status_reply
            'framing::prefix::report': lamp_report
            _: ack_reply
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
            'standard_commands::command_op::power': power_cmd
            'standard_commands::command_op::brightness': brightness_cmd
            'standard_commands::command_op::multi': multi
  power_cmd:
    seq:
      - id: is_on
        type: u1
        valid:
          any-of: [0, 1]
      - id: padding
        type: zero_body
  brightness_cmd:
    seq:
      - id: percent
        type: u1
        valid:
          max: 100
      - id: padding
        type: zero_body
  multi:
    seq:
      - id: sub
        type: u1
        enum: standard_commands::multi_sub
        valid:
          any-of:
            - standard_commands::multi_sub::scene
            - standard_commands::multi_sub::diy
            - standard_commands::multi_sub::whole_static
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            'standard_commands::multi_sub::scene': scene_cmd
            'standard_commands::multi_sub::diy': diy_cmd
            'standard_commands::multi_sub::whole_static': colour_cmd
  scene_cmd:
    seq:
      - id: code
        type: u2le
      - id: music_code
        type: u2le
      - id: unknown_tail
        size-eos: true
  diy_cmd:
    seq:
      - id: code
        type: u2le
      - id: padding
        type: zero_body
  colour_cmd:
    seq:
      - id: rgb_direct
        type: shared_values::rgb
      - id: kelvin
        type: u2be
        valid:
          expr: _ == 0 or (_ >= 2700 and _ <= 6500 and _ % 100 == 0)
      - id: rgb_preview
        type: shared_values::rgb
      - id: padding
        type: zero_body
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
            - standard_queries::domain::wifi_hardware
            - standard_queries::domain::wifi_firmware
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_queries::domain::colour_mode': colour_mode_query
            'standard_queries::domain::hardware': hardware_query
            _: zero_body
  colour_mode_query:
    seq:
      - id: selector
        type: u1
        enum: standard_queries::colour_request
        valid:
          any-of: [standard_queries::colour_request::flagged]
      - id: padding
        type: zero_body
  hardware_query:
    seq:
      - id: selector
        contents: [0x03]
      - id: padding
        type: zero_body
  zero_body:
    seq:
      - id: zeros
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
            - standard_status::domain::wifi_hardware
            - standard_status::domain::wifi_firmware
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::power': power_reply
            'standard_status::domain::brightness': brightness_reply
            'standard_status::domain::colour_mode': colour_mode_reply
            'standard_status::domain::firmware': version_reply
            'standard_status::domain::hardware': hardware_reply
            'standard_status::domain::wifi_hardware': version_reply
            'standard_status::domain::wifi_firmware': version_reply
  power_reply:
    seq:
      - id: is_on
        type: u1
      - id: unknown_tail
        size-eos: true
  brightness_reply:
    seq:
      - id: percent
        type: u1
      - id: unknown_tail
        size-eos: true
  colour_mode_reply:
    seq:
      - id: mode
        type: u1
        enum: standard_status::colour_mode
      - id: mode_body
        size: 16
        type:
          switch-on: mode
          cases:
            'standard_status::colour_mode::static_02': standard_status::signed_kelvin_reply
            'standard_status::colour_mode::static_0b': standard_status::signed_kelvin_reply
            'standard_status::colour_mode::whole_static': standard_status::signed_kelvin_reply
            'standard_status::colour_mode::static': standard_status::signed_kelvin_reply
            'standard_status::colour_mode::scene': scene_reply
            'standard_status::colour_mode::diy': diy_reply
            'standard_status::colour_mode::single_music': music_reply
            'standard_status::colour_mode::music_0c': music_reply
            'standard_status::colour_mode::styled_music': music_reply
            'standard_status::colour_mode::masked_music': music_reply
            'standard_status::colour_mode::music': music_reply
            'standard_status::colour_mode::big_endian_static': standard_status::static_indicator
  music_reply:
    seq:
      - id: mode_id
        type: u1
      - id: sensitivity
        type: u1
      - id: unknown_tail
        size-eos: true
  scene_reply:
    seq:
      - id: scene_id
        type: u2le
      - id: unknown_tail
        size-eos: true
  diy_reply:
    seq:
      - id: signed_code
        type: s2le
      - id: unknown_tail
        size-eos: true
    instances:
      code:
        value: signed_code & 0xffff
  version_reply:
    seq:
      - id: text_bytes
        size-eos: true
  hardware_reply:
    seq:
      - id: selector
        contents: [0x03]
        if: first_byte == 0x03
      - id: text_bytes
        size-eos: true
    instances:
      first_byte:
        pos: 0
        type: u1
  lamp_report:
    seq:
      - id: report
        type: u1
        enum: lamp_reports::report
        valid:
          any-of: [lamp_reports::report::brightness]
      - id: body
        size-eos: true
        type:
          switch-on: report
          cases:
            'lamp_reports::report::brightness': brightness_report
  brightness_report:
    seq:
      - id: raw
        type: u1
      - id: unknown_tail
        size-eos: true
    instances:
      value:
        value: 'raw == 0 ? 1 : raw'
  ack_reply:
    seq:
      - id: opcode
        type: u1
      - id: status
        type: u1
      - id: unknown_tail
        size-eos: true
    instances:
      is_success:
        value: status == 0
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
      - id: body
        size-eos: true
        type:
          switch-on: subtype
          cases:
            'effect_bodies::upload_subtype::palette_scene': palette_scene
            'effect_bodies::upload_subtype::palette_diy': palette_diy
  palette_scene:
    seq:
      - id: brightness_flag
        type: b1
      - id: layout
        type: b3
      - id: unknown_flag
        type: b1
      - id: colour_stride
        type: b3
        valid:
          expr: 'layout <= 1 and (colour_stride == 3 or (layout == 1 and colour_stride == 5))'
      - id: num_steps
        type: u1
      - id: steps
        type:
          switch-on: layout
          cases:
            0: palette_step
            1: inline_palette_step
        repeat: expr
        repeat-expr: num_steps
      - id: num_palette
        type: u1
        if: layout == 0
      - id: palette
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_palette
        if: layout == 0
      - id: padding
        type: zero_body
  palette_step:
    seq:
      - id: colour
        type: shared_values::rgb
      - id: value
        type: u2
  inline_palette_step:
    seq:
      - id: step
        type: palette_step
      - id: colour
        type: shared_values::rgb
      - id: unknown_value
        type: u2
        if: _parent.colour_stride == 5
  palette_diy:
    seq:
      - id: family
        type: u1
        enum: palette_family
        valid:
          any-of:
            - palette_family::fade
            - palette_family::jumping
            - palette_family::blinking
            - palette_family::breathe
            - palette_family::combined
      - id: style
        contents: [0]
      - id: speed
        type: u1
        valid:
          max: 100
      - id: len_palette
        type: u1
        valid:
          expr: _ >= 3 and _ <= 24 and _ % 3 == 0
      - id: colours
        type: shared_values::rgb
        repeat: expr
        repeat-expr: len_palette / 3
      - id: combined
        type: combined_families
        if: family == palette_family::combined
      - id: padding
        type: zero_body
  combined_families:
    seq:
      - id: len_families
        type: u1
        valid:
          expr: _ >= 2 and _ <= 8 and _ % 2 == 0
      - id: families
        type: family_style
        repeat: expr
        repeat-expr: len_families / 2
  family_style:
    seq:
      - id: family
        type: u1
        enum: palette_family
        valid:
          any-of:
            - palette_family::fade
            - palette_family::jumping
            - palette_family::blinking
            - palette_family::breathe
      - id: style
        contents: [0]
enums:
  palette_family:
    0: fade
    1: jumping
    2: blinking
    5: breathe
    0xff: combined
