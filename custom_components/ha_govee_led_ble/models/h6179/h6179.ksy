meta:
  id: h6179
  title: Govee H6179 BLE protocol
  endian: le
  imports:
    - ../../protocol/blocks/framing
    - ../../protocol/blocks/standard_commands
    - ../../protocol/blocks/standard_queries
    - ../../protocol/blocks/standard_status
    - ../../protocol/blocks/lamp_reports
    - ../../protocol/blocks/selectors
    - ../../protocol/blocks/early_upload
    - ../../protocol/blocks/upload
    - ../../protocol/blocks/effect_bodies
    - ../../protocol/blocks/shared_values
doc: An LED strip that adds coloured backlighting behind a TV.
types:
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
            'effect_bodies::upload_subtype::palette_scene': palette_scene
            'effect_bodies::upload_subtype::palette_diy': palette_diy
            'effect_bodies::upload_subtype::music_body': music_upload
  music_upload:
    seq:
      - id: body
        type: music_body
        valid:
          expr: >-
            (1 <= _.num_palette and _.num_palette <= 8) and
            (_.mode == selectors::music_mode::bloom or _.mode == selectors::music_mode::shiny)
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
            'framing::prefix::early_upload': early_upload::frame_body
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
          any-of: [framing::prefix::query, framing::prefix::command, framing::prefix::early_upload, framing::prefix::byte_index_upload, framing::prefix::report]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            'framing::prefix::query': status_reply
            'framing::prefix::report': lamp_reports_reply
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
            - standard_commands::command_op::current_limit
      - id: body
        size: 17
        type:
          switch-on: opcode
          cases:
            'standard_commands::command_op::power': power_cmd
            'standard_commands::command_op::brightness': brightness_register
            'standard_commands::command_op::multi': multi
            'standard_commands::command_op::current_limit': flag_cmd
  multi:
    seq:
      - id: sub
        type: u1
        valid:
          any-of: [0x04, 0x0a, 0x0d, 0x0e, 0x13]
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            0x04: scene_with_music
            0x0a: diy_selector
            0x0d: colour
            0x0e: styled_music(false)
            0x13: music_selector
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
            - standard_queries::domain::current_limit
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_queries::domain::power': zero_body
            'standard_queries::domain::brightness': zero_body
            'standard_queries::domain::colour_mode': colour_mode_query_body
            'standard_queries::domain::firmware': zero_body
            'standard_queries::domain::hardware': hardware_query_body
            'standard_queries::domain::current_limit': zero_body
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
            - standard_status::domain::current_limit
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::power': power_reply
            'standard_status::domain::brightness': brightness_reply
            'standard_status::domain::colour_mode': mode_reply
            'standard_status::domain::firmware': version_reply
            'standard_status::domain::hardware': device_info_reply
            'standard_status::domain::current_limit': current_limit_reply
  mode_reply:
    seq:
      - id: selector
        type: u1
        valid:
          any-of: [0x02, 0x04, 0x0a, 0x0d, 0x0e, 0x13]
      - id: mode_body
        size: 16
        type:
          switch-on: selector
          cases:
            0x02: ambiguous_reply
            0x0d: ambiguous_reply
            0x04: scene_reply
            0x0a: diy_reply
            0x0e: music_reply
            0x13: selectors_music_reply
    instances:
      mode:
        value: |
          selector == 0x02 or selector == 0x0d ? standard_status::colour_mode::whole_static :
          selector == 0x0e or selector == 0x13 ? standard_status::colour_mode::music :
          selector == 0x04 ? standard_status::colour_mode::scene : standard_status::colour_mode::diy
  music_reply:
    seq:
      - id: mode_id
        type: u1
      - id: raw_sensitivity
        type: u1
      - id: style
        type: u1
        if: mode_id == 4
      - id: has_fixed_colour
        type: u1
      - id: rgb
        type: shared_values::rgb
        if: has_fixed_colour != 0
      - id: unknown_tail
        size-eos: true
    instances:
      sensitivity:
        value: 'raw_sensitivity > 99 ? 99 : raw_sensitivity'
  early_upload_body:
    seq:
      - id: palette
        type: early_palette(effect_bodies::destination_policy::fixed)
  music_selector:
    seq:
      - id: selector
        type: selectors_music_selector
        valid:
          expr: >-
            ((_.mode_id == selectors::music_mode::dynamic or _.mode_id == selectors::music_mode::soft) and
              _.style == 0 and _.has_fixed_colour <= 1 or
              _.mode_id == selectors::music_mode::bloom or _.mode_id == selectors::music_mode::shiny) and
              _.sensitivity <= 99
      - id: padding
        type: zero_body
  power_cmd:
    seq:
      - id: is_on
        type: u1
  brightness_register:
    instances:
      tail_size:
        value: 16
    doc: A register the lamp scales to its own range, not a percentage.
    seq:
      - id: register
        type: u1
      - id: unknown_tail
        size: tail_size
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
  styled_music:
    params:
      - id: allow_uploaded_modes
        type: bool
    seq:
      - id: mode_id
        type: u1
        enum: selectors::music_mode
        valid:
          expr: has_inline_colour or (allow_uploaded_modes and (_ == selectors::music_mode::bloom or _ == selectors::music_mode::shiny))
      - id: sensitivity
        type: u1
        valid:
          max: 99
      - id: has_fixed_colour
        type: u1
        valid:
          max: 1
        if: has_inline_colour
      - id: rgb
        type: shared_values::rgb
        if: has_inline_colour and has_fixed_colour == 1
      - id: unknown_tail
        size-eos: true
    instances:
      has_inline_colour:
        value: mode_id == selectors::music_mode::dynamic or mode_id == selectors::music_mode::soft
  selectors_music_selector:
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
  zero_body:
    seq:
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
  flag_cmd:
    doc: Boolean register body; byte 0 carries 0 or 1 and the remaining bytes are zero.
    seq:
      - id: value
        type: u1
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  colour_mode_query_body:
    seq:
      - id: selector
        type: u1
        enum: standard_queries::colour_request
        valid:
          in-enum: true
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
  palette_scene:
    doc: Type-1 catalogue scene body (upload subtype 1).
    seq:
      - id: brightness_flag
        type: b1
      - id: layout
        type: b3
        doc: >
          Packed colour stride, layout and brightness flag. Layout 1 is present in historical cross-SKU data, including stride-5
          inline records on downlight/backlight catalogues, while a crafted 0x93 body was acknowledged without replacing the
          active layout-0 body. Layout-1 support is therefore rejected rather than inferred from parser structure.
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
            1: palette_step_inline_colour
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
        type: u1
        valid: 0
        repeat: eos
  palette_step:
    seq:
      - id: colour
        type: shared_values::rgb
      - id: value
        type: u2
  palette_step_inline_colour:
    seq:
      - id: param
        type: palette_step
      - id: colour
        type: shared_values::rgb
      - id: unknown_extra
        type: u2
        if: _parent.colour_stride == 5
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
  music_body:
    doc: >
      Music companion body (upload subtype 0x41). Preset bytes and the palette-relative layout are evidenced; the per-mode
      tail field names are reconstructed. A structurally valid alternative palette or tail does not qualify model-specific
      bounds, defaults, style, companion values or physical IC geometry.
    seq:
      - id: mode
        type: u1
        enum: selectors::music_mode
      - id: num_palette
        type: u1
      - id: palette
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_palette
      - id: tail
        size: tail_len
        type:
          switch-on: mode
          cases:
            'selectors::music_mode::energetic': energetic_tail
            'selectors::music_mode::bloom': bloom_tail
            'selectors::music_mode::shiny': shiny_tail
            'selectors::music_mode::separation': separation_tail
            'selectors::music_mode::hopping': hopping_tail
            'selectors::music_mode::piano_keys': piano_keys_tail
            'selectors::music_mode::piano_keys_alternate': piano_keys_tail
            'selectors::music_mode::fountain': fountain_tail
            'selectors::music_mode::day_and_night': day_and_night_tail
            'selectors::music_mode::sprawl': sprawl_tail
      - id: padding
        type: u1
        valid: 0
        repeat: eos
    instances:
      encoded_size:
        value: 2 + num_palette * sizeof<shared_values::rgb> + tail_len + padding.size
      tail_len:
        value: >-
          mode == selectors::music_mode::hopping ? sizeof<hopping_tail> : (mode == selectors::music_mode::piano_keys or mode
          == selectors::music_mode::piano_keys_alternate) ? sizeof<piano_keys_tail> : mode == selectors::music_mode::fountain
          ? sizeof<fountain_tail> : mode == selectors::music_mode::separation ? sizeof<separation_tail> : mode == selectors::music_mode::shiny
          ? sizeof<shiny_tail> : mode == selectors::music_mode::day_and_night ? sizeof<day_and_night_tail> : mode == selectors::music_mode::energetic
          ? sizeof<energetic_tail> : mode == selectors::music_mode::bloom ? sizeof<bloom_tail> : mode == selectors::music_mode::sprawl
          ? sizeof<sprawl_tail> : 0
  energetic_tail:
    doc: 'The fixed colour is truncated to the low byte of its packed RGB value.'
    seq:
      - id: fixed_colour
        type: u1
      - id: colour_low_byte
        type: u1
  bloom_tail:
    doc: 'Bloom tail; explicit styles set both speeds. Variable no-rhythm speed is reconstructed.'
    seq:
      - id: no_rhythm_speed
        type: u1
      - id: rhythm_speed
        type: u1
  shiny_tail:
    doc: 'Shiny tail: minimum brightness, maximum brightness and speed (speed reconstructed).'
    seq:
      - id: minimum_brightness
        type: u1
      - id: maximum_brightness
        type: u1
      - id: speed
        type: u1
  separation_tail:
    doc: 'Separation tail; gradient speed depends on physical IC count.'
    seq:
      - id: point
        type: u1
      - id: gradient
        type: u1
      - id: speed
        type: u1
  hopping_tail:
    doc: 'Hopping tail: background RGB, relative brightness, speed and piece bounds (speed and piece ranges reconstructed).'
    seq:
      - id: background
        type: shared_values::rgb
      - id: rel_brightness
        type: u1
      - id: speed
        type: u1
      - id: piece_length_min
        type: u1
      - id: piece_length_max
        type: u1
      - id: piece_count_min
        type: u1
      - id: piece_count_max
        type: u1
  piano_keys_tail:
    doc: 'Piano Keys tail; off_maximum = max(off_minimum, key_count / 2). Speed and off-minimum are reconstructed.'
    seq:
      - id: gradient
        type: u1
      - id: key_count
        type: u1
      - id: speed
        type: u1
      - id: off_minimum
        type: u1
      - id: off_maximum
        type: u1
  fountain_tail:
    doc: 'Fountain tail: start point, piece length (reconstructed), piece count and speed.'
    seq:
      - id: start_point
        type: u1
      - id: piece_len
        type: u1
      - id: piece_num
        type: u1
      - id: speed
        type: u1
        doc: |
          A 0x10/0x50/0x10/0x50 comparison established a visible speed difference
          and return to baseline. 0x50 is used below 30 physical ICs; that
          threshold and alternative geometry remain unqualified. Extreme 0xf0
          changed fill density, not evidence of linear speed scaling.
  day_and_night_tail:
    doc: 'Day and Night tail; piece count is not logical segment count.'
    seq:
      - id: piece_count
        type: u1
      - id: speed
        type: u1
      - id: gradient
        type: u1
  sprawl_tail:
    seq:
      - id: start_point
        type: u1
        enum: effect_bodies::music_start_point
        valid:
          in-enum: true
  early_palette:
    params:
      - id: allowed
        type: u1
        enum: effect_bodies::destination_policy
    seq:
      - id: destination
        type: u1
        valid:
          expr: >-
            _ == effect_bodies::diy_destination::fixed.to_i or allowed == effect_bodies::destination_policy::unrestricted
            or (allowed == effect_bodies::destination_policy::numbered and _ >= 1 and _ <= 240)
      - id: body
        type: palette_diy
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
  ambiguous_reply:
    doc: The same mode tag can carry either a companion flag or a signed Kelvin value.
    instances:
      flagged:
        pos: 0
        type: flagged_reply
      signed_kelvin:
        pos: 0
        type: signed_kelvin_reply
  flagged_reply:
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
  signed_kelvin_reply:
    meta:
      endian: be
    seq:
      - id: rgb
        type: shared_values::rgb
      - id: kelvin
        type: s2
      - id: companion
        type: shared_values::rgb
      - id: unknown_tail
        size-eos: true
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
  selectors_music_reply:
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
  device_info_reply:
    doc: Selector 0x02 carries an 8-byte serial; selector 0x03 carries the ASCII hardware version.
    seq:
      - id: selector
        type: u1
        valid:
          any-of: [0x02, 0x03]
      - id: serial
        size: 8
        if: selector == 0x02
      - id: text_bytes
        if: selector == 0x03
        size-eos: true
      - id: unknown_tail
        size-eos: true
  current_limit_reply:
    doc: Only a first byte of 1 enables the current limit; the reference ignores the remaining bytes.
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
