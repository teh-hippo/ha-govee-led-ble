meta:
  id: h605c
  title: Govee H605C BLE protocol
  endian: le
  imports:
    - ../../protocol/blocks/framing
    - ../../protocol/blocks/early_commands
    - ../../protocol/blocks/shared_values
    - ../../protocol/blocks/standard_commands
    - ../../protocol/blocks/standard_queries
    - ../../protocol/blocks/standard_status
    - ../../protocol/blocks/lamp_reports
    - ../../protocol/blocks/dreamview
    - ../../protocol/blocks/selectors
    - ../../protocol/blocks/upload
    - ../../protocol/blocks/effect_bodies
    - ../../protocol/blocks/camera_controls
    - ../../protocol/blocks/video_settings
doc: A TV backlight that uses a camera to match the colours on screen.
enums:
  command_op:
    0x01: power
    0x04: brightness
    0x05: multi
    0x30: strip_direction
    0x31: camera_position
    0x43: dreamview_members
    0x50: dreamview_brightness
    0x51: dreamview_saturation
    0x52: dreamview_sample
    0x53: dreamview_sound
    0x54: dreamview
    0x60: dreamview_module
    0xa3: gradual
    0xa9: display_setting
    0xae: relative_brightness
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
            'framing::prefix::report': with_dreamview_reply
            _: ack_reply(header.to_i)
      - id: checksum
        type: u1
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
            'command_op::power': power_cmd
            'command_op::brightness': brightness_cmd
            'command_op::multi': multi
            'command_op::dreamview_module': module_state
            'command_op::dreamview_members': member_connection
            'command_op::dreamview_brightness': member_level
            'command_op::dreamview_saturation': flag
            'command_op::dreamview_sample': sample
            'command_op::dreamview_sound': sound
            'command_op::dreamview': flag
            'command_op::strip_direction': control_value
            'command_op::camera_position': control_value
            'command_op::gradual': flag_cmd
            'command_op::display_setting': display_setting
            'command_op::relative_brightness': relative_brightness
  display_setting:
    seq:
      - id: setting
        type: u1
        enum: video_settings::display_setting_id
        valid:
          any-of:
            - video_settings::display_setting_id::white_balance
            - video_settings::display_setting_id::whole_relative_brightness
            - video_settings::display_setting_id::blank_screen
      - id: len
        type: u1
        valid: 'setting == video_settings::display_setting_id::blank_screen ? 6 : setting == video_settings::display_setting_id::white_balance ? 3 : 1'
      - id: payload
        size: len
        type:
          switch-on: setting
          cases:
            'video_settings::display_setting_id::white_balance': white_balance
            'video_settings::display_setting_id::whole_relative_brightness': whole_relative_brightness
            'video_settings::display_setting_id::blank_screen': blank_screen
      - id: unknown_tail
        size-eos: true
  relative_brightness:
    seq:
      - id: selector
        contents: [0x01]
      - id: num_edges
        type: u1
        valid: 4
      - id: edges
        type: u1
        valid:
          min: 1
          max: 100
        repeat: expr
        repeat-expr: num_edges
      - id: unknown_tail
        size-eos: true
  multi:
    seq:
      - id: sub
        type: u1
        enum: standard_commands::multi_sub
        valid:
          any-of:
            - standard_commands::multi_sub::video
            - standard_commands::multi_sub::diy
            - standard_commands::multi_sub::music
            - standard_commands::multi_sub::scene
            - standard_commands::multi_sub::static
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            'standard_commands::multi_sub::video': inline_zone_video_selector
            'standard_commands::multi_sub::diy': diy_selector
            'standard_commands::multi_sub::music': music_selector
            'standard_commands::multi_sub::scene': scene_with_music
            'standard_commands::multi_sub::static': static_cmd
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
            - standard_queries::domain::wifi_firmware
            - standard_queries::domain::wifi_hardware
            - standard_queries::domain::physical_ic_count
            - standard_queries::domain::gradual
            - standard_queries::domain::segments
            - standard_queries::domain::camera_position
            - standard_queries::domain::dreamview_module
            - standard_queries::domain::dreamview_members
            - standard_queries::domain::dreamview_brightness
            - standard_queries::domain::dreamview_saturation
            - standard_queries::domain::dreamview_sample
            - standard_queries::domain::dreamview_sound
            - standard_queries::domain::dreamview
            - standard_queries::domain::strip_direction
            - standard_queries::domain::camera_status
            - standard_queries::domain::display_setting
            - standard_queries::domain::relative_brightness
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_queries::domain::colour_mode': colour_mode_query_body
            'standard_queries::domain::hardware': hardware_query_body
            'standard_queries::domain::dreamview_module': module_query
            'standard_queries::domain::segments': segment_query_body(4)
            'standard_queries::domain::display_setting': display_setting_query
            'standard_queries::domain::relative_brightness': relative_brightness_query
            _: zero_body
  display_setting_query:
    seq:
      - id: setting
        type: u1
        enum: video_settings::display_setting_id
        valid:
          any-of:
            - video_settings::display_setting_id::white_balance
            - video_settings::display_setting_id::whole_relative_brightness
            - video_settings::display_setting_id::blank_screen
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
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
            - standard_status::domain::wifi_firmware
            - standard_status::domain::wifi_hardware
            - standard_status::domain::physical_ic_count
            - standard_status::domain::gradual
            - standard_status::domain::segments
            - standard_status::domain::camera_position
            - standard_status::domain::dreamview_module
            - standard_status::domain::dreamview_members
            - standard_status::domain::dreamview_brightness
            - standard_status::domain::dreamview_saturation
            - standard_status::domain::dreamview_sample
            - standard_status::domain::dreamview_sound
            - standard_status::domain::dreamview
            - standard_status::domain::strip_direction
            - standard_status::domain::camera_status
            - standard_status::domain::display_setting
            - standard_status::domain::relative_brightness
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::power': power_reply
            'standard_status::domain::brightness': brightness_reply
            'standard_status::domain::colour_mode': inline_zone_colour_mode_reply
            'standard_status::domain::wifi_firmware': version_reply
            'standard_status::domain::wifi_hardware': version_reply
            'standard_status::domain::firmware': version_reply
            'standard_status::domain::hardware': hardware_version_reply
            'standard_status::domain::physical_ic_count': physical_ic_count_reply
            'standard_status::domain::gradual': flag_reply
            'standard_status::domain::segments': segment_page_reply(segment_count, segment_group_size)
            'standard_status::domain::camera_position': control_value_reply
            'standard_status::domain::dreamview_module': module_reply
            'standard_status::domain::dreamview_members': connections_reply
            'standard_status::domain::dreamview_brightness': levels_reply
            'standard_status::domain::dreamview_saturation': dreamview_flag_reply
            'standard_status::domain::dreamview_sample': sample_reply
            'standard_status::domain::dreamview_sound': sound_reply
            'standard_status::domain::dreamview': dreamview_flag_reply
            'standard_status::domain::strip_direction': control_value_reply
            'standard_status::domain::camera_status': camera_reply
            'standard_status::domain::display_setting': display_setting_reply
            'standard_status::domain::relative_brightness': relative_brightness_reply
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
            - effect_bodies::upload_subtype::paint_diy
            - effect_bodies::upload_subtype::palette_diy
            - effect_bodies::upload_subtype::music_body
            - effect_bodies::upload_subtype::layered_effect
      - id: body
        size-eos: true
        type:
          switch-on: subtype
          cases:
            'effect_bodies::upload_subtype::palette_scene': palette_scene
            'effect_bodies::upload_subtype::paint_diy': paint_diy
            'effect_bodies::upload_subtype::palette_diy': palette_diy
            'effect_bodies::upload_subtype::music_body': music_body
            'effect_bodies::upload_subtype::layered_effect': layered_effect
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
  inline_zone_video_selector:
    doc: >
      Video mode with a submode and four zone levels. An edit repeats the submode and zones it does not change as the lamp
      reported them, so neither carries a limit here.
    seq:
      - id: submode
        type: u1
      - id: source
        type: u1
        enum: selectors::video_source
        valid:
          any-of:
            - selectors::video_source::movie
            - selectors::video_source::game
      - id: saturation
        type: u1
        valid:
          min: 1
          max: 100
      - id: sound_effects
        type: u1
        valid:
          max: 1
      - id: softness
        type: u1
        valid:
          max: 99
      - id: reserved
        contents: [0]
      - id: zones
        type: u1
        repeat: expr
        repeat-expr: 4
      - id: padding
        contents: [0, 0, 0, 0, 0, 0]
  diy_selector:
    seq:
      - id: code
        type: u2le
  music_selector:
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
  scene_with_music:
    seq:
      - id: code
        type: u2le
      - id: music_code
        doc: Zero when scene audio is disabled.
        type: u2le
      - id: unknown_tail
        size-eos: true
  static_cmd:
    seq:
      - id: static_sub
        type: u1
        enum: standard_commands::static_sub
        valid:
          any-of:
            - standard_commands::static_sub::colour
            - standard_commands::static_sub::brightness
      - id: static_body
        size: 15
        type:
          switch-on: static_sub
          cases:
            'standard_commands::static_sub::colour': static_colour
            'standard_commands::static_sub::brightness': static_brightness
  static_colour:
    doc: >
      A Kelvin write carries constant white as its direct RGB; the device stores the preview colour as the rendered companion.
    seq:
      - id: rgb_direct
        type: shared_values::rgb
      - id: kelvin
        type: u2be
      - id: rgb_preview
        type: shared_values::rgb
      - id: mask
        type: segment_mask
        size-eos: true
  segment_mask:
    doc: >
      Least-significant-bit-first selection of logical segments, little endian over every byte the body has left; a lamp with
      few segments leaves the high bytes zero.
    seq:
      - id: bits
        size-eos: true
  static_brightness:
    doc: >
      Segment-relative brightness, not the level of a white colour-temperature mode. It compounds with master brightness.
    seq:
      - id: percent
        type: u1
        valid:
          max: 100
      - id: mask
        type: segment_mask
        size-eos: true
  module_state:
    seq:
      - id: setting
        type: u1
        enum: dreamview::module_setting
      - id: body
        size-eos: true
        type:
          switch-on: setting
          cases:
            'dreamview::module_setting::same_brightness': flag
  flag:
    doc: DreamView off (0) or on (1); also saturation as a percentage.
    seq:
      - id: value
        type: u1
      - id: unknown_tail
        size-eos: true
  member_connection:
    doc: Connects or disconnects one member, numbered from 0 in group order.
    seq:
      - id: member
        type: u1
      - id: connected
        type: u1
      - id: unknown_tail
        size-eos: true
  member_level:
    doc: Sets one position's brightness; position 0 is the lamp itself, or the whole group with one brightness.
    seq:
      - id: level
        type: u1
      - id: position
        type: u1
      - id: unknown_tail
        size-eos: true
  sample:
    doc: Which part of the picture the members follow, and for what content.
    seq:
      - id: area
        type: u1
        enum: dreamview::sample_area
      - id: content
        type: u1
        enum: dreamview::sample_content
      - id: unknown_tail
        size-eos: true
  sound:
    seq:
      - id: is_on
        type: u1
      - id: softness
        type: u1
      - id: unknown_tail
        size-eos: true
  control_value:
    doc: Strip direction clockwise (0) or anticlockwise (1); camera at the top (0) or bottom (1); gradient off (0) or on (1).
    seq:
      - id: value
        type: u1
      - id: unknown_tail
        size-eos: true
  flag_cmd:
    doc: Boolean register body; byte 0 carries 0 or 1 and the remaining bytes are zero.
    seq:
      - id: value
        type: u1
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  white_balance:
    doc: >
      A position on the lamp's white-balance scale, sent as its red and blue gains. Not manual (0) leaves the gains to the
      lamp.
    seq:
      - id: manual
        type: u1
        valid:
          max: 1
      - id: red
        type: u1
      - id: blue
        type: u1
  whole_relative_brightness:
    seq:
      - id: level
        type: u1
        valid:
          min: 1
          max: 100
  blank_screen:
    doc: Whether a blank screen turns the strip off, how blank is detected, and each detection's delay.
    seq:
      - id: is_on
        type: u1
        valid:
          max: 1
      - id: detection
        type: u1
        enum: video_settings::blank_screen_detection
      - id: low_brightness_seconds
        type: u2
      - id: same_tone_seconds
        type: u2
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
  module_query:
    seq:
      - id: setting
        type: u1
        enum: dreamview::module_setting
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
  segment_query_body:
    doc: Selects one of the model's segment reply groups.
    params:
      - id: group_count
        type: u1
    seq:
      - id: group
        type: u1
        valid:
          min: 1
          max: group_count
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
  relative_brightness_query:
    seq:
      - id: selector
        contents: [0x01]
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
  zero_body:
    seq:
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
  paint_diy:
    doc: Painted DIY body (upload subtype 3).
    seq:
      - id: effect
        type: u1
        enum: effect_bodies::paint_effect
      - id: speed
        type: u1
      - id: brightness
        type: u1
      - id: background
        type: shared_values::rgb
      - id: num_groups
        type: u1
      - id: groups
        type: paint_group
        repeat: expr
        repeat-expr: num_groups
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  paint_group:
    seq:
      - id: num_segment_indices
        type: u1
      - id: fill
        type: shared_values::rgb
      - id: segment_indices
        type: u1
        repeat: expr
        repeat-expr: num_segment_indices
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
  layered_effect:
    instances:
      header_size:
        value: sizeof<u1>
    doc: >
      Layer-record container used by type-2 catalogue scenes and by Workshop uploads. Both use upload subtype 2.
    seq:
      - id: num_records
        type: u1
      - id: records
        type: layer_record
        repeat: expr
        repeat-expr: num_records
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  layer_record:
    instances:
      encoded_size:
        value: sizeof<u1> + len_body
    seq:
      - id: len_body
        type: u1
      - id: body
        type: effect_layer
        size: len_body
  effect_layer:
    instances:
      encoded_size:
        value: 17 + num_brightness_blocks * sizeof<brightness_block> + num_palette * sizeof<shared_values::rgb> + excess.size
    seq:
      - id: applied_area
        type: applied_area
      - id: selection
        type: layer_selection
      - id: layer_flags
        type: layer_flags
      - id: num_brightness_blocks
        type: u1
      - id: brightness_blocks
        type: brightness_block
        repeat: expr
        repeat-expr: num_brightness_blocks
      - id: distribution
        type: distribution
      - id: colour_speed
        type: u1
      - id: colour_retention
        type: u1
      - id: num_palette
        type: u1
      - id: palette
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_palette
      - id: selected_area_movement
        type: movement
      - id: overall_movement
        type: movement
      - id: priority
        type: u1
      - id: excess
        size-eos: true
  applied_area:
    doc: >
      Width 0 is the canonical encoding for width 10; 0x00 and 0xa0 are therefore both full width at index 0 but stay byte-distinct
      and must round-trip unchanged.
    seq:
      - id: width_tenths
        type: b4
      - id: start_tenths
        type: b4
        doc: Zero-based area index.
  layer_selection:
    seq:
      - id: select_type
        type: u1
        enum: shared_values::select_type
      - id: parameters
        type:
          switch-on: select_type
          cases:
            'shared_values::select_type::segment': quantity_selection
            'shared_values::select_type::select_ic_continuously': quantity_selection
            'shared_values::select_type::select_ic_randomly': random_selection
            'shared_values::select_type::customize_segment': custom_selection
            _: unknown_selection
  quantity_selection:
    seq:
      - id: quantity
        type: u2be
  random_selection:
    seq:
      - id: maximum
        type: u1
      - id: minimum
        type: u1
  custom_selection:
    seq:
      - id: piece_ics
        type: u1
      - id: gap_ics
        type: u1
  unknown_selection:
    seq:
      - id: parameters
        size: 2
  layer_flags:
    doc: 'Brightness algorithm 0..2 and brightness type 0..3; other values are preserved.'
    seq:
      - id: brightness_algorithm
        type: b4
      - id: unknown_type_high
        type: b2
      - id: brightness_gradient
        type: b1
      - id: unknown_type_low
        type: b1
  brightness_block:
    seq:
      - id: scope_start
        type: u1
      - id: scope_end
        type: u1
      - id: order
        type: u1
        enum: shared_values::brightness_order
      - id: speed
        type: u1
      - id: brightest_retention
        type: u1
      - id: darkest_retention
        type: u1
  distribution:
    seq:
      - id: backwards
        type: b1
      - id: unknown_extensions
        type: b3
      - id: method
        type: b4
        doc: A colour_distribution value; other values are preserved.
  movement:
    seq:
      - id: flags
        type: movement_flags
      - id: interval
        type: u1
      - id: speed
        type: u1
  movement_flags:
    seq:
      - id: unknown_high
        type: b3
      - id: enabled
        type: b1
      - id: unknown_middle
        type: b1
      - id: enter_exit_effect
        type: b1
      - id: direction
        type: b2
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
  inline_zone_colour_mode_reply:
    seq:
      - id: mode
        type: u1
        enum: standard_status::colour_mode
      - id: mode_body
        size: 16
        type:
          switch-on: mode
          cases:
            'standard_status::colour_mode::video': inline_zone_video_reply
            'standard_status::colour_mode::early_music': music_reply
            'standard_status::colour_mode::whole_static': whole_static_reply
            'standard_status::colour_mode::static': static_reply
            'standard_status::colour_mode::scene': scene_reply
            'standard_status::colour_mode::diy': diy_reply
            'standard_status::colour_mode::rhythm_flag_music': rhythm_flag_music_reply
            'standard_status::colour_mode::music': selectors_music_reply
  inline_zone_video_reply:
    doc: >
      Video mode with a submode and four zone levels. An edit repeats the submode and zones it does not change as the lamp
      reported them, so neither carries a limit here.
    seq:
      - id: submode
        type: u1
      - id: source
        type: u1
        enum: selectors::video_source
      - id: saturation
        type: u1
      - id: sound_effects
        type: u1
      - id: softness
        type: u1
      - id: reserved
        size: 1
      - id: zones
        type: u1
        repeat: expr
        repeat-expr: 4
      - id: unknown_tail
        size-eos: true
  music_reply:
    instances:
      tail_size:
        value: 'mode_id == early_commands::music_mode::energetic ? 14 : (mode_id == early_commands::music_mode::rhythm ? 9
          : 10)'
    doc: Only rhythm code 0x05 carries a calm flag. Energetic carries no fixed colour.
    seq:
      - id: mode_id
        type: u1
        enum: early_commands::music_mode
      - id: sensitivity
        type: u1
      - id: is_calm
        type: u1
        if: mode_id == early_commands::music_mode::rhythm
      - id: has_fixed_colour
        type: u1
        if: mode_id != early_commands::music_mode::energetic
      - id: rgb
        type: shared_values::rgb
        if: mode_id != early_commands::music_mode::energetic
      - id: unknown_tail
        size: tail_size
  whole_static_reply:
    seq:
      - id: rgb
        type: shared_values::rgb
      - id: kelvin
        type: u2be
      - id: companion
        type: shared_values::rgb
      - id: unknown_tail
        size-eos: true
  static_reply:
    seq:
      - id: sub
        type: u1
      - id: kelvin
        type: u2be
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
  rhythm_flag_music_reply:
    doc: >
      Music selector carried under sub-command 0x0f. Inline modes carry their fixed-colour flag and optional RGB inline (rhythm
      also carries a leading dynamic flag: 1 dynamic, 0 calm); companion-backed modes carry only mode and sensitivity.
    seq:
      - id: mode_id
        type: u1
        enum: selectors::rhythm_flag_music_mode
      - id: sensitivity
        type: u1
      - id: dynamic
        type: u1
        if: mode_id == selectors::rhythm_flag_music_mode::rhythm
      - id: has_fixed_colour
        type: u1
        if: has_inline_colour
      - id: rgb
        type: shared_values::rgb
        if: has_inline_colour and has_fixed_colour != 0
    instances:
      has_inline_colour:
        value: >-
          mode_id == selectors::rhythm_flag_music_mode::energetic or mode_id == selectors::rhythm_flag_music_mode::hopping
          or mode_id == selectors::rhythm_flag_music_mode::rhythm or mode_id == selectors::rhythm_flag_music_mode::beat or
          mode_id == selectors::rhythm_flag_music_mode::spray or mode_id == selectors::rhythm_flag_music_mode::bounce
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
  hardware_version_reply:
    seq:
      - id: prefix
        contents: [0x03]
      - id: text_bytes
        size-eos: true
  physical_ic_count_reply:
    seq:
      - id: count
        type: s2be
      - id: unknown_tail
        size-eos: true
  flag_reply:
    doc: Only the first byte is the value.
    seq:
      - id: value
        type: u1
      - id: unknown_tail
        size-eos: true
  segment_page_reply:
    doc: |
      Brightness and colour by segment. A page can have more slots than segments;
      the unused bytes are kept but never read as segments.
    params:
      - id: segment_count
        type: u1
      - id: group_size
        type: u1
    seq:
      - id: group
        type: u1
        valid:
          min: 1
          max: (segment_count + group_size - 1) / group_size
      - id: segments
        type: segment_record_reply
        repeat: expr
        repeat-expr: num_segments
      - id: unused
        doc: Bytes of the slots without a segment, zero or not.
        type: u1
        repeat: expr
        repeat-expr: (4 - num_segments) * 4
    instances:
      num_segments:
        doc: Meaningful record count, independent of unused wire slots and record values.
        value: 'group * group_size <= segment_count ? group_size : segment_count - (group - 1) * group_size'
  segment_record_reply:
    seq:
      - id: brightness
        type: u1
      - id: colour
        type: shared_values::rgb
  control_value_reply:
    doc: Strip direction clockwise (0) or anticlockwise (1); camera at the top (0) or bottom (1); gradient off (0) or on (1).
    seq:
      - id: value
        type: u1
      - id: unknown_tail
        size-eos: true
  module_reply:
    seq:
      - id: setting
        type: u1
        enum: dreamview::module_setting
      - id: body
        size-eos: true
        type:
          switch-on: setting
          cases:
            'dreamview::module_setting::same_brightness': dreamview_flag_reply
  dreamview_flag_reply:
    doc: DreamView off (0) or on (1); also saturation as a percentage.
    seq:
      - id: value
        type: u1
      - id: unknown_tail
        size-eos: true
  connections_reply:
    doc: One byte per member slot, in group order; zero means not connected.
    seq:
      - id: connected
        type: u1
        repeat: expr
        repeat-expr: 10
      - id: unknown_tail
        size-eos: true
  levels_reply:
    doc: Brightness by position; position 0 is the lamp itself, then each member in group order.
    seq:
      - id: level
        type: u1
        repeat: eos
  sample_reply:
    doc: Which part of the picture the members follow, and for what content.
    seq:
      - id: area
        type: u1
        enum: dreamview::sample_area
      - id: content
        type: u1
        enum: dreamview::sample_content
      - id: unknown_tail
        size-eos: true
  sound_reply:
    seq:
      - id: is_on
        type: u1
      - id: softness
        type: u1
      - id: unknown_tail
        size-eos: true
  camera_reply:
    doc: Whether the camera is connected and one the lamp can use. Only healthy has been seen on a lamp.
    seq:
      - id: status
        type: u1
        enum: camera_controls::camera_status
      - id: unknown_tail
        size-eos: true
  display_setting_reply:
    doc: A display setting as the lamp reports it.
    seq:
      - id: setting
        type: u1
        enum: video_settings::display_setting_id
      - id: len
        type: u1
      - id: payload
        size: 'setting == video_settings::display_setting_id::hdr_contrast ? 2 : setting == video_settings::display_setting_id::white_balance_calibrated
          or setting == video_settings::display_setting_id::black_border or setting == video_settings::display_setting_id::white_balance_position
          ? 1 : len'
        type:
          switch-on: setting
          cases:
            'video_settings::display_setting_id::white_balance_calibrated': calibration_reply
            'video_settings::display_setting_id::video_saturation': saturation_reply
            'video_settings::display_setting_id::video_sensitivity': saturation_reply
            'video_settings::display_setting_id::hdmi_input': hdmi_input_reply
            'video_settings::display_setting_id::colour_calibration': colour_calibration_reply
            'video_settings::display_setting_id::hdmi_blank_screen': hdmi_blank_screen_reply
            'video_settings::display_setting_id::white_balance': white_balance_reply
            'video_settings::display_setting_id::whole_relative_brightness': whole_relative_brightness_reply
            'video_settings::display_setting_id::white_balance_position': white_balance_position_reply
            'video_settings::display_setting_id::blank_screen': blank_screen_reply
            'video_settings::display_setting_id::hdr_contrast': hdr_contrast_reply
            'video_settings::display_setting_id::black_border': black_border_reply
      - id: unknown_tail
        size-eos: true
  calibration_reply:
    seq:
      - id: calibrated
        type: u1
  saturation_reply:
    seq:
      - id: level
        type: u1
  hdmi_input_reply:
    seq:
      - id: port
        type: u1
      - id: reserved
        type: b4
      - id: connected
        type: b4
  colour_calibration_reply:
    seq:
      - id: levels
        type: u1
        repeat: eos
  hdmi_blank_screen_reply:
    seq:
      - id: is_on
        type: u1
      - id: seconds
        type: u2
  white_balance_reply:
    doc: The gains a reset restores, then the gains in use.
    seq:
      - id: reset
        type: video_settings_white_balance_reply
      - id: current
        type: video_settings_white_balance_reply
  video_settings_white_balance_reply:
    doc: >
      A position on the lamp's white-balance scale, sent as its red and blue gains. Not manual (0) leaves the gains to the
      lamp.
    seq:
      - id: manual
        type: u1
      - id: red
        type: u1
      - id: blue
        type: u1
  whole_relative_brightness_reply:
    seq:
      - id: level
        type: u1
  white_balance_position_reply:
    doc: The raw position; a value outside the writable scale stays unknown.
    seq:
      - id: position
        type: u1
  blank_screen_reply:
    doc: Whether a blank screen turns the strip off, how blank is detected, and each detection's delay.
    seq:
      - id: is_on
        type: u1
      - id: detection
        type: u1
        enum: video_settings::blank_screen_detection
      - id: low_brightness_seconds
        type: u2
      - id: same_tone_seconds
        type: u2
  hdr_contrast_reply:
    seq:
      - id: enabled
        type: u1
      - id: position
        type: u1
  black_border_reply:
    doc: >
      Whether picture borders are ignored. The reply's preceding length byte is not used to locate this value; an invalid
      boolean cannot confirm a setting.
    seq:
      - id: is_on
        type: u1
  relative_brightness_reply:
    doc: Brightness of each screen edge, as a percentage of the strip's.
    seq:
      - id: selector
        contents: [0x01]
      - id: num_edges
        type: u1
      - id: edges
        type: u1
        repeat: expr
        repeat-expr: num_edges
      - id: unknown_tail
        size-eos: true
  with_dreamview_reply:
    seq:
      - id: report
        type: u1
        enum: lamp_reports::report
        valid:
          any-of:
            - lamp_reports::report::brightness
            - lamp_reports::report::detail
            - lamp_reports::report::members
            - lamp_reports::report::dreamview
      - id: body
        size-eos: true
        type:
          switch-on: report
          cases:
            'lamp_reports::report::brightness': lamp_reports_brightness_reply
            'lamp_reports::report::detail': detail_reply
            'lamp_reports::report::members': members_reply
            'lamp_reports::report::dreamview': dreamview_report_reply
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
  members_reply:
    doc: Each DreamView member's connection, one byte per slot in group order; zero means not connected.
    seq:
      - id: connected
        type: u1
        repeat: expr
        repeat-expr: 10
      - id: unknown_tail
        size-eos: true
  dreamview_report_reply:
    seq:
      - id: kind
        type: u1
        enum: lamp_reports::dreamview_kind
      - id: is_on
        type: u1
        if: kind == lamp_reports::dreamview_kind::switch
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
      - id: module_setting
        doc: A module command (DreamView's 0x60) echoes its setting before the status, as the reference matches it.
        type: u1
        if: protocol == framing::prefix::command.to_i and opcode == standard_commands::command_op::dreamview_module.to_i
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
