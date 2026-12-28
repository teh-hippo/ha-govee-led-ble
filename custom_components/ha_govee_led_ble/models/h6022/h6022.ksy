meta:
  id: h6022
  title: H6022 BLE protocol
  endian: le
  -builds-messages: true
  imports:
    - ../../protocol/blocks/framing
    - ../../protocol/blocks/effect_bodies
    - ../../protocol/blocks/standard_commands
    - ../../protocol/blocks/standard_status
    - ../../protocol/blocks/lamp_reports
    - ../../protocol/blocks/shared_values
    - ../../protocol/blocks/upload
doc: A colour-changing table lamp for ambient lighting.
enums:
  matrix_marker:
    0x40: catalogue_motion
    0x41: catalogue_layers
    0x5a: upload
  style:
    0: dynamic
    1: soft
  vertical_direction:
    0: up
    1: down
  horizontal_direction:
    0: left
    1: right
  mode_code:
    0x39: energetic
    0x38: rhythm
    0x54: spectrum
    0x55: separation
    0x63: rolling
    0x64: fountain
    0x33: hopping
    0x65: meteor
  command_op:
    0x01: power
    0x04: brightness
    0x05: multi
    0x77: delete_preset
    0x78: reorder_presets
    0xa3: gradual
  domain:
    0x01: power
    0x04: brightness
    0x05: colour_mode
    0x06: firmware
    0x07: hardware
    0x72: preset_count
    0x73: preset_colours
    0x74: preset_scenes
    0xa3: gradual
types:
  breathing_upload:
    doc: A guided breathing programme of inhale, hold and exhale lights, then zero padding to whole frames.
    seq:
      - id: len_programme
        type: u2
      - id: programme
        type: breathing_programme
        size: len_programme
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  breathing_programme:
    seq:
      - id: brightness
        type: u1
        valid:
          min: 20
          max: 100
      - id: rounds
        type: u2
      - id: unknown_first
        type: u1
        valid: 10
      - id: keeps_light_on
        type: u1
        valid:
          max: 1
      - id: unknown_second
        type: u1
        valid: 1
      - id: code
        doc: 1 relaxing, 2 balance, 3 focus, 4 quick.
        type: u1
        valid:
          min: 1
          max: 4
      - id: num_steps
        type: u1
      - id: steps
        type: breathing_step_record
        repeat: expr
        repeat-expr: num_steps
  breathing_step_record:
    seq:
      - id: len_step
        type: u2
      - id: step
        type: breathing_step
        size: len_step
  breathing_step:
    seq:
      - id: kind
        doc: 1 inhale, 2 hold, 3 exhale.
        type: u1
        valid:
          min: 1
          max: 3
      - id: seconds
        type: u1
      - id: unknown_head
        type: u1
        valid: 0
        repeat: expr
        repeat-expr: 2
      - id: num_colours
        type: u1
      - id: colours
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_colours
      - id: unknown_tail
        type: u1
        valid: 0
        repeat: expr
        repeat-expr: 5
  breathing_selector:
    doc: Starts the uploaded breathing programme (1), or stops the one playing (2).
    seq:
      - id: action
        type: u1
        valid:
          min: 1
          max: 2
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  breathing_report:
    doc: Sent unasked while a programme plays; 1 a step, 2 finished, 3 rounds done, 4 interrupted.
    seq:
      - id: kind
        type: u1
      - id: detail
        size-eos: true
  upload_body:
    seq:
      - id: header
        type: upload::header
      - id: subtype
        type: u1
        valid:
          any-of: [0x04, 0x0b, 0x41, 0x58, 0x70]
      - id: body
        type:
          switch-on: subtype
          cases:
            0x04: palette_diy
            0x0b: preset_edit
            0x41: compact_music_body
            0x58: matrix_scene
            0x70: breathing_upload
  matrix_scene:
    seq:
      - id: discriminator
        type: u1
        enum: matrix_marker
        valid: matrix_marker::upload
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
            0x77: delete_preset
            0x78: reorder_presets
            0xa3: flag_cmd
  flag_cmd:
    seq:
      - id: value
        type: u1
        valid:
          any-of: [0, 1]
      - id: padding
        type: zero_body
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
            0x73: preset_page_query
            0x74: preset_page_query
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
  preset_page_query:
    seq:
      - id: group
        type: u1
        valid:
          min: 1
      - id: padding
        size-eos: true
  preset_count_reply:
    seq:
      - id: num_colours
        type: u1
      - id: num_scenes
        type: u1
      - id: padding
        size-eos: true
  preset_colours_reply:
    seq:
      - id: group
        type: u1
      - id: colours
        size: 4
        type: preset_colour
        repeat: expr
        repeat-expr: 4
  preset_colour:
    seq:
      - id: white
        type: u1
      - id: rgb
        type: shared_values::rgb
        if: white == 0
      - id: kelvin
        type: u2be
        if: white != 0
      - id: reserved
        type: u1
        if: white != 0
  preset_scenes_reply:
    seq:
      - id: group
        type: u1
      - id: scenes
        size: 4
        type: preset_scene
        repeat: expr
        repeat-expr: 4
      - id: padding
        size-eos: true
  preset_scene:
    seq:
      - id: scene_code
        type: u2le
      - id: music_code
        type: u2le
  delete_preset:
    seq:
      - id: scene_code
        type: u2le
      - id: padding
        size-eos: true
  reorder_presets:
    seq:
      - id: num_scene_codes
        type: u1
      - id: scene_codes
        type: u2le
        repeat: expr
        repeat-expr: num_scene_codes
      - id: padding
        size-eos: true
  preset_edit:
    seq:
      - id: kind
        type: u1
        valid:
          any-of: [1, 2]
      - id: scene
        type: preset_scene_add
        if: kind == 1
      - id: num_colours
        type: u1
        if: kind == 2
      - id: colours
        type: preset_colour
        repeat: expr
        repeat-expr: num_colours
        if: kind == 2
  preset_scene_add:
    seq:
      - id: scene
        type: preset_scene
      - id: subtype
        type: u1
        valid:
          any-of: [4, 5, 0xff]
      - id: len_data
        type: u2le
        if: subtype != 0xff
      - id: data
        size: len_data
        if: subtype != 0xff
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
            'domain::preset_count': preset_count_reply
            'domain::preset_colours': preset_colours_reply
            'domain::preset_scenes': preset_scenes_reply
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
        value: 'raw_kelvin > 0 ? raw_kelvin : 0'
  mode:
    seq:
      - id: sub
        type: u1
        enum: standard_commands::multi_sub
        valid:
          any-of:
            - standard_commands::multi_sub::breathing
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
            0x20: breathing_selector
  music_selector:
    seq:
      - id: mode
        type: u1
        enum: mode_code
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
      - id: style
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
        type: family_style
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
  family_style:
    seq:
      - id: family
        type: u1
      - id: style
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
      - id: style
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
        enum: mode_code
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
            'mode_code::energetic': style_tail
            'mode_code::rhythm': style_tail
            'mode_code::spectrum': gradient_tail
            'mode_code::separation': gradient_tail
            'mode_code::rolling': directional_tail
            'mode_code::fountain': directional_tail
            'mode_code::hopping': companion_tail
            'mode_code::meteor': direction_tail
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  style_tail:
    seq:
      - id: style
        type: u1
        enum: style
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
        enum: vertical_direction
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
        enum: horizontal_direction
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
    seq:
      - id: mode_id
        type: u1
        enum: mode_code
      - id: sensitivity
        type: u1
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
  version_reply:
    seq:
      - id: text_bytes
        size-eos: true
  hardware_version_reply:
    seq:
      - id: version_bytes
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
            - lamp_reports::report::breathing
      - id: body
        size-eos: true
        type:
          switch-on: report
          cases:
            'lamp_reports::report::brightness': lamp_reports_brightness_reply
            'lamp_reports::report::detail': detail_reply
            'lamp_reports::report::breathing': breathing_report
  lamp_reports_brightness_reply:
    seq:
      - id: value
        doc: As the model's brightness reply carries it.
        type: u1
      - id: unknown_tail
        size-eos: true
  detail_reply:
    seq:
      - id: unknown_prefix
        type: u1
      - id: switches
        type: switches_reply
  switches_reply:
    seq:
      - id: unknown_flags
        type: b7
      - id: is_on
        type: b1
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
