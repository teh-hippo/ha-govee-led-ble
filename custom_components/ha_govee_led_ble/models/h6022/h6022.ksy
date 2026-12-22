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
    - ../../protocol/blocks/standard_status
    - ../../protocol/blocks/lamp_reports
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
            0x04: palette_diy
            0x41: compact_music_body
            0x58: matrix_scene
  matrix_scene:
    seq:
      - id: discriminator
        type: u1
        enum: matrix_layers::marker
        valid: matrix_layers::marker::upload
      - id: layers
        type: matrix_layers_body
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
            0x01: power_cmd
            0x04: brightness_cmd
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
            0x07: hardware_query_body
            _: zero_body
  mode_query:
    seq:
      - id: selector
        contents: [0x01]
      - id: zeros
        type: zero_body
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
            'framing::prefix::report': lamp_reports_reply
            'framing::prefix::byte_index_upload': upload_ack
            _: ack_reply(header.to_i)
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
            'domain::power': power_reply
            'domain::brightness': brightness_reply
            'domain::colour_mode': mode_reply
            'domain::firmware': version_reply
            'domain::hardware': hardware_version_reply
            'domain::gradual': flag_reply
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
            'standard_status::colour_mode::scene': scene_reply
            'standard_status::colour_mode::music': music_reply
            'standard_status::colour_mode::diy': diy_reply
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
            0x04: scene_with_music
            0x0a: diy_selector
            0x0d: colour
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
  power_cmd:
    seq:
      - id: is_on
        type: u1
  brightness_cmd:
    seq:
      - id: percent
        type: u1
        valid:
          max: 100
  scene_with_music:
    seq:
      - id: code
        type: u2le
      - id: music_code
        doc: Zero when scene audio is disabled.
        type: u2le
      - id: unknown_tail
        size-eos: true
  diy_selector:
    seq:
      - id: code
        type: u2le
  colour:
    meta:
      endian: be
    seq:
      - id: rgb_direct
        type: shared_values::rgb
      - id: kelvin
        type: u2
      - id: rgb_preview
        type: shared_values::rgb
      - id: unknown_tail
        size: 8
  zero_body:
    seq:
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
  hardware_query_body:
    seq:
      - id: selector
        contents: [0x03]
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
  palette_diy:
    doc: Single-family (family != 0xff) and combined-family DIY bodies (upload subtype 4).
    seq:
      - id: family
        type: u1
        enum: effect_bodies::diy_family
      - id: body
        type:
          switch-on: family
          cases:
            'effect_bodies::diy_family::combined': combined_diy
            'effect_bodies::diy_family::strike': strike_diy
            _: single_diy
  combined_diy:
    seq:
      - id: variant
        type: u1
      - id: speed
        type: u1
      - id: len_palette
        type: u1
        valid:
          expr: _ % 3 == 0
      - id: palette
        type: diy_palette
        size: len_palette
      - id: seqlen
        type: u1
        valid:
          expr: _ % 2 == 0
      - id: pairs
        type: family_variant
        repeat: expr
        repeat-expr: seqlen / 2
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  diy_palette:
    seq:
      - id: colours
        type: shared_values::rgb
        repeat: eos
  family_variant:
    seq:
      - id: family
        type: u1
      - id: variant
        type: u1
  strike_diy:
    seq:
      - id: speed
        type: u1
        valid:
          max: 100
      - id: len_palette
        type: u1
        valid:
          expr: _ % 3 == 0 and _ <= 24
      - id: palette
        type: diy_palette
        size: len_palette
      - id: parameter_min
        type: u1
        valid: 20
      - id: parameter_max
        type: u1
        valid: 80
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  single_diy:
    seq:
      - id: variant
        type: u1
      - id: speed
        type: u1
      - id: len_palette
        type: u1
        valid:
          expr: _ % 3 == 0
      - id: palette
        type: diy_palette
        size: len_palette
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  compact_music_body:
    seq:
      - id: mode
        type: u1
        enum: compact_music::mode_code
        valid:
          in-enum: true
      - id: num_palette
        type: u1
      - id: palette
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_palette
      - id: tail
        type:
          switch-on: mode
          cases:
            'compact_music::mode_code::energetic': style_tail
            'compact_music::mode_code::rhythm': style_tail
            'compact_music::mode_code::spectrum': gradient_tail
            'compact_music::mode_code::separation': gradient_tail
            'compact_music::mode_code::rolling': directional_tail
            'compact_music::mode_code::fountain': directional_tail
            'compact_music::mode_code::hopping': companion_tail
            'compact_music::mode_code::meteor': direction_tail
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  style_tail:
    seq:
      - id: style
        type: u1
        enum: compact_music::style
        valid:
          in-enum: true
      - id: reserved
        contents: [0]
  gradient_tail:
    seq:
      - id: gradient
        type: u1
        valid:
          any-of: [0, 1]
      - id: reserved
        contents: [0]
  directional_tail:
    seq:
      - id: gradient
        type: u1
        valid:
          any-of: [0, 1]
      - id: direction
        type: u1
        enum: compact_music::vertical_direction
        valid:
          in-enum: true
      - id: reserved
        contents: [0]
  companion_tail:
    seq:
      - id: gradient
        type: u1
        valid:
          any-of: [0, 1]
      - id: companion
        type: u1
  direction_tail:
    seq:
      - id: direction
        type: u1
        enum: compact_music::horizontal_direction
        valid:
          in-enum: true
  matrix_layers_body:
    seq:
      - id: background
        type: shared_values::rgb
      - id: background_brightness
        type: u1
      - id: show_type
        type: u1
        enum: shared_values::drawing_mode
      - id: num_layers
        type: u1
      - id: layers
        type: layer
        repeat: expr
        repeat-expr: num_layers
  layer:
    seq:
      - id: length
        type: u2
      - id: kind
        contents: [3]
      - id: body
        type: coordinate_layer
        size: length - 1
  coordinate_layer:
    seq:
      - id: len_data
        type: u2
      - id: data
        type: colour_groups
        size: len_data
      - id: speed
        type: u1
      - id: brightness
        type: u1
      - id: action
        type: u1
      - id: show_type
        type: u1
      - id: priority
        type: u1
      - id: duration
        type: u2
      - id: reserved
        contents: [0, 0, 0, 0]
  colour_groups:
    seq:
      - id: num_groups
        type: u1
      - id: groups
        type: colour_group
        repeat: expr
        repeat-expr: num_groups
  colour_group:
    seq:
      - id: num_indices
        type: u1
      - id: colour
        type: shared_values::rgb
      - id: indices
        type: u1
        repeat: expr
        repeat-expr: num_indices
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
  scene_reply:
    seq:
      - id: scene_id
        type: u2le
      - id: unknown_tail
        size-eos: true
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
  flag_reply:
    doc: Only the first byte is the value.
    seq:
      - id: value
        type: u1
      - id: unknown_tail
        size-eos: true
  lamp_reports_reply:
    doc: |
      What the lamp sends unasked after a change.
    seq:
      - id: report
        type: u1
        enum: lamp_reports::report
        valid:
          any-of:
            - lamp_reports::report::brightness
            - lamp_reports::report::detail
      - id: body
        size-eos: true
        type:
          switch-on: report
          cases:
            'lamp_reports::report::brightness': lamp_reports_brightness_reply
            'lamp_reports::report::detail': detail_reply
  lamp_reports_brightness_reply:
    seq:
      - id: value
        doc: As the model's brightness reply carries it.
        type: u1
      - id: unknown_tail
        size-eos: true
  detail_reply:
    seq:
      - id: kind
        type: u1
        enum: lamp_reports::detail_kind
      - id: body
        size-eos: true
        type:
          switch-on: kind
          cases:
            'lamp_reports::detail_kind::light_status': light_status_reply
  light_status_reply:
    seq:
      - id: unknown_flags
        type: b7
      - id: is_on
        type: b1
      - id: parts
        doc: On a lamp with parts, each part's state by its part number; on other lamps nothing reads these bytes.
        type: part_status_reply
        repeat: eos
  part_status_reply:
    seq:
      - id: unknown_flags
        type: b7
      - id: enabled
        type: b1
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
