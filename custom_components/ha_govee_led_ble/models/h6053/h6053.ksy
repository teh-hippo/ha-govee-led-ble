meta:
  id: h6053
  title: Govee H6053 BLE protocol
  -builds-messages: true
  endian: le
  imports:
    - ../../protocol/blocks/framing
    - ../../protocol/blocks/shared_values
    - ../../protocol/blocks/standard_commands
    - ../../protocol/blocks/standard_queries
    - ../../protocol/blocks/standard_status
    - ../../protocol/blocks/selectors
    - ../../protocol/blocks/upload
    - ../../protocol/blocks/early_upload
    - ../../protocol/blocks/effect_bodies
    - ../../protocol/blocks/dreamview_module
    - ../../protocol/blocks/lamp_reports
doc: A pair of Flow light bars for ambient lighting around a screen.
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
            'framing::prefix::report': report
            _: ack_reply(header.to_i)
      - id: checksum
        type: u1
  command_write:
    seq:
      - id: opcode
        type: u1
        enum: command_op
        valid:
          any-of:
            - command_op::power
            - command_op::brightness
            - command_op::multi
            - command_op::combined_enable
            - command_op::swap
            - command_op::dreamview_module
      - id: body
        size: 17
        type:
          switch-on: opcode
          cases:
            'command_op::power': power_cmd
            'command_op::brightness': brightness_register
            'command_op::multi': multi
            'command_op::combined_enable': combined
            'command_op::swap': empty
            'command_op::dreamview_module': music_group_command
  multi:
    seq:
      - id: sub
        type: u1
        enum: standard_commands::multi_sub
        valid:
          any-of:
            - standard_commands::multi_sub::scene
            - standard_commands::multi_sub::diy
            - standard_commands::multi_sub::early_music
            - standard_commands::multi_sub::whole_static
            - standard_commands::multi_sub::music
            - standard_commands::multi_sub::static
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            'standard_commands::multi_sub::scene': scene_with_music
            'standard_commands::multi_sub::diy': diy_selector
            'standard_commands::multi_sub::early_music': music_write(sub.to_i)
            'standard_commands::multi_sub::whole_static': colour_write
            'standard_commands::multi_sub::music': music_write(sub.to_i)
            'standard_commands::multi_sub::static': static_cmd
  music_group_command:
    seq:
      - id: setting
        type: u1
        enum: dreamview_module::selector
        valid:
          any-of:
            - dreamview_module::selector::switch
            - dreamview_module::selector::brightness
            - dreamview_module::selector::same_brightness
            - dreamview_module::selector::members
      - id: body
        size-eos: true
        type:
          switch-on: setting
          cases:
            'dreamview_module::selector::brightness': music_group_level
            'dreamview_module::selector::members': music_group_connection
            _: music_group_flag
  music_group_query:
    seq:
      - id: setting
        type: u1
        enum: dreamview_module::selector
        valid:
          any-of:
            - dreamview_module::selector::switch
            - dreamview_module::selector::brightness
            - dreamview_module::selector::same_brightness
            - dreamview_module::selector::members
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
  music_group_reply:
    seq:
      - id: setting
        type: u1
        enum: dreamview_module::selector
        valid:
          any-of:
            - dreamview_module::selector::switch
            - dreamview_module::selector::brightness
            - dreamview_module::selector::same_brightness
            - dreamview_module::selector::members
      - id: body
        size-eos: true
        type:
          switch-on: setting
          cases:
            'dreamview_module::selector::brightness': music_group_levels
            'dreamview_module::selector::members': music_group_connections
            _: music_group_flag
  music_group_report:
    doc: The group was switched on or off elsewhere.
    seq:
      - id: kind
        type: u1
        enum: lamp_reports::dreamview_kind
      - id: is_on
        type: u1
        if: kind == lamp_reports::dreamview_kind::switch
      - id: unknown_tail
        size-eos: true
  music_group_flag:
    seq:
      - id: value
        type: u1
      - id: unknown_tail
        size-eos: true
  music_group_level:
    doc: Sets one position's brightness; position 0 is the lamp itself, or the whole group with one brightness.
    seq:
      - id: level
        type: u1
      - id: position
        type: u1
      - id: unknown_tail
        size-eos: true
  music_group_connection:
    doc: Connects or disconnects one member, numbered from 0 in group order.
    seq:
      - id: member
        type: u1
      - id: connected
        type: u1
      - id: unknown_tail
        size-eos: true
  music_group_levels:
    doc: Brightness by position; position 0 is the lamp itself, then each member in group order.
    seq:
      - id: level
        type: u1
        repeat: eos
  music_group_connections:
    doc: One byte per member slot, in group order; zero means not connected.
    seq:
      - id: connected
        type: u1
        repeat: expr
        repeat-expr: 10
      - id: unknown_tail
        size-eos: true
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
            - standard_queries::domain::parts
            - standard_queries::domain::segments
            - standard_queries::domain::dreamview_module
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
            'standard_queries::domain::parts': zero_body
            'standard_queries::domain::segments': segment_query_body(3)
            'standard_queries::domain::dreamview_module': music_group_query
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
            - standard_status::domain::parts
            - standard_status::domain::segments
            - standard_status::domain::dreamview_module
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::power': power_reply
            'standard_status::domain::brightness': brightness_reply
            'standard_status::domain::colour_mode': colour_mode
            'standard_status::domain::firmware': version_reply
            'standard_status::domain::hardware': hardware_version_reply
            'standard_status::domain::parts': parts_reply
            'standard_status::domain::segments': segment_page_reply(segment_count, segment_group_size)
            'standard_status::domain::dreamview_module': music_group_reply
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
            'standard_status::colour_mode::whole_static': ambiguous_reply
            'standard_status::colour_mode::static': ambiguous_reply
            'standard_status::colour_mode::early_music': standard_status::bar_music_reply(true)
            'standard_status::colour_mode::music': standard_status::bar_music_reply(false)
            'standard_status::colour_mode::scene': scene_reply
            'standard_status::colour_mode::diy': diy_reply
  report:
    seq:
      - id: report
        type: u1
        enum: report_kind
        valid:
          any-of: [report_kind::brightness, report_kind::diagnostic, report_kind::dreamview]
      - id: body
        size-eos: true
        type:
          switch-on: report
          cases:
            'report_kind::brightness': lamp_reports_brightness_reply
            'report_kind::diagnostic': diagnostic
            'report_kind::dreamview': music_group_report
  diagnostic:
    seq:
      - id: unknown_status
        size: 10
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
            - effect_bodies::upload_subtype::layered_effect
            - effect_bodies::upload_subtype::palette_diy
            - effect_bodies::upload_subtype::music_body
      - id: body
        size-eos: true
        type:
          switch-on: subtype
          cases:
            'effect_bodies::upload_subtype::layered_effect': layered_effect
            'effect_bodies::upload_subtype::palette_diy': palette_diy
            'effect_bodies::upload_subtype::music_body': music_body
  early_upload_body:
    seq:
      - id: palette
        type: early_palette(effect_bodies::destination_policy::fixed)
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
  music_write:
    params:
      - id: selector
        type: u1
    seq:
      - id: mode
        type: u1
      - id: sensitivity
        type: u1
        valid:
          max: 99
      - id: style
        type: u1
        if: is_rhythm
      - id: fixed
        type: u1
        if: is_base
        valid:
          any-of: [0, 1]
      - id: mask
        type: u1
        enum: shared_values::bar_mask
        if: is_base and fixed == 1
        valid:
          in-enum: true
      - id: rgb
        type: shared_values::rgb
        if: is_base and fixed == 1
      - id: padding
        size: len_padding
    instances:
      len_padding:
        value: '14 - (is_rhythm ? 1 : 0) - (is_base ? 1 : 0) - (is_base and fixed == 1 ? 4 : 0)'
      is_rhythm:
        value: >-
          (selector == standard_commands::multi_sub::early_music.to_i and mode == protocol_1_1_music_mode::rhythm.to_i) or
          (selector == standard_commands::multi_sub::music.to_i and mode == selectors::music_mode::rhythm.to_i)
      is_base:
        value: >-
          is_rhythm or (selector == standard_commands::multi_sub::early_music.to_i and
            (mode == protocol_1_1_music_mode::energetic.to_i or mode == protocol_1_1_music_mode::impact.to_i or mode ==
          protocol_1_1_music_mode::spray.to_i)) or
          (selector == standard_commands::multi_sub::music.to_i and
            (mode == selectors::music_mode::energetic.to_i or mode == selectors::music_mode::impact.to_i or mode == selectors::music_mode::spray.to_i))
  bar_colour_frame:
    seq:
      - id: header
        contents: [0x33, 0x05, 0x0d]
      - id: body
        type: colour_write
      - id: checksum
        type: u1
  protocol_1_1_music_frame:
    seq:
      - id: header
        contents: [0x33, 0x05, 0x0c]
      - id: body
        type: music_write(standard_commands::multi_sub::early_music.to_i)
      - id: checksum
        type: u1
  colour_write:
    meta:
      endian: be
    seq:
      - id: mask
        type: u1
        enum: shared_values::bar_mask
        valid:
          in-enum: true
      - id: rgb
        type: shared_values::rgb
      - id: kelvin
        type: u2
      - id: padding
        size: 10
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
  combined:
    seq:
      - id: mask
        type: u1
      - id: unknown_tail
        size-eos: true
  empty:
    seq:
      - id: unknown_tail
        size-eos: true
  zero_body:
    seq:
      - id: zeros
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
    seq:
      - id: data
        size: 16
    instances:
      bars:
        pos: 0
        type: colour_reply
      modern:
        pos: 0
        type: segmented_reply
  colour_reply:
    seq:
      - id: sources
        type: source_colour_reply
        repeat: expr
        repeat-expr: 2
      - id: unknown_tail
        size-eos: true
  source_colour_reply:
    meta:
      endian: be
    seq:
      - id: rgb
        type: shared_values::rgb
      - id: kelvin
        type: s2
  segmented_reply:
    meta:
      endian: be
    seq:
      - id: unknown
        type: u1
      - id: left_kelvin
        type: s2
      - id: right_kelvin
        type: s2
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
  parts_reply:
    seq:
      - id: wire_mask
        type: u1
      - id: unknown_tail
        size-eos: true
    instances:
      mask:
        value: '(wire_mask & shared_values::bar_mask::both.to_i) == wire_mask ? wire_mask : 0'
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
enums:
  protocol_1_1_music_mode:
    0: energetic
    5: rhythm
    6: impact
    7: spray
  report_kind:
    0x20: brightness
    0x40: diagnostic
    0x60: dreamview
  command_op:
    0x01: power
    0x04: brightness
    0x05: multi
    0x33: combined_enable
    0x34: swap
    0x60: dreamview_module
