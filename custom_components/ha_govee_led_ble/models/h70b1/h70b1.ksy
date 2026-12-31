meta:
  id: h70b1
  title: Govee H70B1 RGBIC Curtain Lights
  endian: le
  -builds-messages: true
  imports:
    - ../../protocol/blocks/framing
    - ../../protocol/blocks/selectors
    - ../../protocol/blocks/shared_values
    - ../../protocol/blocks/standard_commands
    - ../../protocol/blocks/standard_queries
    - ../../protocol/blocks/standard_status
    - ../../protocol/blocks/lamp_reports
    - ../../protocol/blocks/upload
    - ../../protocol/blocks/effect_bodies
doc: A curtain of 20 strands with 26 lights each. Set brightness, colour or white temperature across the curtain or play scenes.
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
            'framing::prefix::byte_index_upload': upload::batched_frame_body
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
            'framing::prefix::report': lamp_reports_reply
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
            'command_op::multi': multi_cmd
            'command_op::curtain_direction': flag_cmd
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
            - standard_queries::domain::curtain_direction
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
            'standard_queries::domain::curtain_direction': zero_body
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
            - standard_status::domain::curtain_direction
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::power': power_reply
            'standard_status::domain::brightness': brightness_reply
            'standard_status::domain::colour_mode': colour_mode_reply
            'standard_status::domain::firmware': version_reply
            'standard_status::domain::hardware': hardware_version_reply
            'standard_status::domain::curtain_direction': flag_reply
  upload_body:
    doc: A reassembled upload, including its zero padding to whole frames.
    seq:
      - id: header
        type: upload::batched_header
      - id: subtype
        type: u1
        enum: effect_bodies::upload_subtype
        valid:
          any-of:
            - effect_bodies::upload_subtype::palette_scene
            - effect_bodies::upload_subtype::curtain_scene
            - effect_bodies::upload_subtype::curtain_picture
            - effect_bodies::upload_subtype::curtain_animation
            - effect_bodies::upload_subtype::curtain_gif
            - effect_bodies::upload_subtype::music_body
      - id: body
        size-eos: true
        type:
          switch-on: subtype
          cases:
            'effect_bodies::upload_subtype::palette_scene': palette_scene
            'effect_bodies::upload_subtype::curtain_scene': curtain_scene
            'effect_bodies::upload_subtype::curtain_animation': curtain_effect
            'effect_bodies::upload_subtype::curtain_gif': gif_batch
            'effect_bodies::upload_subtype::music_body': curtain
  curtain_scene:
    seq:
      - id: kind
        type: u1
        enum: effect_bodies::upload_subtype
        valid:
          any-of:
            - effect_bodies::upload_subtype::curtain_picture
            - effect_bodies::upload_subtype::curtain_animation
      - id: body
        size-eos: true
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
  multi_cmd:
    seq:
      - id: sub
        type: u1
        enum: standard_commands::multi_sub
        valid:
          any-of:
            - standard_commands::multi_sub::scene
            - standard_commands::multi_sub::diy
            - standard_commands::multi_sub::music
            - standard_commands::multi_sub::whole_static
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            'standard_commands::multi_sub::scene': scene_activate
            'standard_commands::multi_sub::diy': diy_selector
            'standard_commands::multi_sub::music': music_selector
            'standard_commands::multi_sub::whole_static': colour
  scene_activate:
    seq:
      - id: code
        type: u2le
      - id: scene_type
        type: u1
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
  flag_cmd:
    doc: Boolean register body; byte 0 carries 0 or 1 and the remaining bytes are zero.
    seq:
      - id: value
        type: u1
      - id: padding
        type: u1
        valid: 0
        repeat: eos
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
      - id: unknown_stride_tail
        type: u2
        if: _parent.colour_stride == 5
  curtain:
    seq:
      - id: mode
        type: u1
        enum: curtain_mode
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
            'curtain_mode::meteor_shower': camera_direction
            'curtain_mode::cross_star': empty
            'curtain_mode::dream_colour': outline_choice
            'curtain_mode::floating_mist': mist_origin
            'curtain_mode::spectrum': vertical_spectrum
            'curtain_mode::falling_sand': empty
            'curtain_mode::colour_flip': empty
            'curtain_mode::christmas_night': base_light
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  camera_direction:
    seq:
      - id: direction
        type: u1
        enum: flow_direction
        valid:
          in-enum: true
  empty:
    seq: []
  outline_choice:
    seq:
      - id: shape
        type: u1
        enum: outline
        valid:
          in-enum: true
      - id: reserved
        contents: [0, 0, 0, 0]
  mist_origin:
    seq:
      - id: column
        type: u1
        enum: mist_column
        valid:
          in-enum: true
      - id: row
        type: u1
        enum: mist_row
        valid:
          in-enum: true
  vertical_spectrum:
    seq:
      - id: ball_colour
        type: shared_values::rgb
      - id: direction
        type: u1
        enum: vertical_direction
        valid:
          in-enum: true
      - id: colourful_effect
        type: u1
        valid:
          max: 1
  base_light:
    seq:
      - id: base_colour
        type: shared_values::rgb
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
  colour_mode_reply:
    doc: The modes this lamp reports. Any other mode is left opaque.
    seq:
      - id: mode
        type: u1
        enum: standard_status::colour_mode
      - id: mode_body
        size: 16
        type:
          switch-on: mode
          cases:
            'standard_status::colour_mode::whole_static': whole_static_reply
            'standard_status::colour_mode::scene': scene_reply
            'standard_status::colour_mode::diy': diy_reply
            'standard_status::colour_mode::music': standard_status::short_music_reply(99)
  whole_static_reply:
    seq:
      - id: rgb
        type: shared_values::rgb
      - id: kelvin
        type: s2be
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
  curtain_drawing:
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
        type: picture_layer
        repeat: expr
        repeat-expr: num_layers
  picture_layer:
    seq:
      - id: len_record
        type: u2
      - id: kind
        type: u1
        enum: curtain_layer_kind
        valid:
          in-enum: true
      - id: record
        size: len_record - 1
        type:
          switch-on: kind
          cases:
            curtain_layer_kind::painting: painting
            curtain_layer_kind::text: text_line
  painting:
    seq:
      - id: len_image
        type: u2
      - id: image
        size: len_image
      - id: controls
        type: layer_controls
  text_line:
    seq:
      - id: position
        type: u1
        enum: text_position
        valid:
          in-enum: true
      - id: len_value
        type: u1
      - id: value
        size: len_value
      - id: colour
        type: shared_values::rgb
      - id: backdrop
        contents: [0xff, 0xff, 0xff]
      - id: glyph_size
        type: u1
        enum: text_size
        valid:
          in-enum: true
      - id: controls
        type: layer_controls
  layer_controls:
    seq:
      - id: action
        type: u1
      - id: speed
        type: u1
      - id: brightness
        type: u1
      - id: priority
        type: u1
      - id: duration
        type: u2
  gif_batch:
    doc: One numbered part of a `curtain_gif`; every part repeats the same check bytes.
    seq:
      - id: num_batches
        type: u1
        valid:
          min: 1
      - id: batch
        type: u1
        valid:
          min: 1
          max: num_batches
      - id: check
        size: 8
      - id: part
        size-eos: true
  curtain_gif:
    doc: An imported GIF, sent in `gif_batch` parts.
    seq:
      - id: num_frames
        type: u1
        valid:
          min: 1
      - id: frames
        type: gif_frame
        repeat: expr
        repeat-expr: num_frames
  gif_frame:
    seq:
      - id: duration
        doc: Tens of milliseconds.
        type: u2
      - id: len_image
        type: u2
      - id: image
        size: len_image
  curtain_effect:
    doc: An effect the curtain builds from its own settings.
    seq:
      - id: len_effect
        type: u2
      - id: effect
        type: u1
        enum: curtain_effect_type
      - id: settings
        size: len_effect - 1
        type:
          switch-on: effect
          cases:
            'curtain_effect_type::undulate': undulate
            'curtain_effect_type::spin': spin
            'curtain_effect_type::flow': flow
            'curtain_effect_type::random': random
            'curtain_effect_type::stacking': stacking
            'curtain_effect_type::linearity': linearity
            'curtain_effect_type::smudge': smudge
  undulate:
    seq:
      - id: style
        type: u1
        enum: undulate_style
        valid:
          in-enum: true
      - id: speed
        type: u1
        valid:
          max: 100
      - id: rhythm
        type: rhythm
        if: style == undulate_style::rhythm
      - id: wave_crest
        type: wave_crest
        if: style == undulate_style::wave_crest
      - id: flame
        type: flame
        if: style == undulate_style::flame
      - id: double_helix
        type: double_helix
        if: style == undulate_style::double_helix
      - id: palette
        type: curtain_palette
  rhythm:
    seq:
      - id: grouping
        type: u1
        enum: rhythm_grouping
        valid:
          in-enum: true
      - id: start_x
        type: u1
        valid:
          max: 20
      - id: block_length
        type: u1
        valid:
          min: 1
          max: 20
      - id: start_y
        type: u1
        valid:
          min: 1
          max: 26
      - id: end_y
        type: u1
        valid:
          min: 1
          max: 26
      - id: frequency
        type: u1
        valid:
          min: 1
          max: 4
      - id: same_colour
        type: u1
        valid:
          max: 1
      - id: group
        type: rhythm_group
        if: grouping == rhythm_grouping::individual
  rhythm_group:
    doc: The first group's colours, then the area of the second, whose colours follow as the palette.
    seq:
      - id: first_palette
        type: curtain_palette
      - id: start_x
        type: u1
        valid:
          max: 20
      - id: block_length
        type: u1
        valid:
          min: 1
          max: 20
      - id: start_y
        type: u1
        valid:
          min: 1
          max: 26
      - id: end_y
        type: u1
        valid:
          min: 1
          max: 26
      - id: frequency
        type: u1
        valid:
          min: 1
          max: 4
      - id: same_colour
        type: u1
        valid:
          max: 1
  wave_crest:
    seq:
      - id: max_point
        type: u1
        valid:
          min: 10
          max: 26
      - id: frequency
        type: u1
        valid:
          min: 1
          max: 4
      - id: same_colour
        type: u1
        valid:
          max: 1
  flame:
    seq:
      - id: direction
        type: u1
        enum: cover_direction
        valid:
          in-enum: true
  double_helix:
    seq:
      - id: frequency
        type: u1
        valid:
          min: 1
          max: 4
      - id: trail
        type: u1
        valid:
          max: 2
  spin:
    seq:
      - id: style
        type: u1
        enum: spin_style
        valid:
          in-enum: true
      - id: speed
        type: u1
        valid:
          max: 100
      - id: lollipop
        type: lollipop
        if: style == spin_style::lollipop
      - id: windmill
        type: windmill
        if: style == spin_style::windmill
      - id: palette
        type: curtain_palette
  lollipop:
    seq:
      - id: portions
        type: u1
        valid:
          min: 2
          max: 10
  windmill:
    seq:
      - id: portions
        type: u1
        valid:
          min: 2
          max: 10
      - id: centre_x
        type: u1
      - id: centre_y
        type: u1
  flow:
    seq:
      - id: style
        type: u1
        enum: flow_style
        valid:
          in-enum: true
      - id: speed
        type: u1
        valid:
          max: 100
      - id: flexing
        type: flexing
        if: style == flow_style::flexing
      - id: layer
        type: layer
        if: style == flow_style::layer
      - id: fill
        type: fill
        if: style == flow_style::fill
      - id: alternate
        type: alternate
        if: style == flow_style::alternate
      - id: palette
        type: curtain_palette
  flexing:
    seq:
      - id: progressive_brightness
        type: u1
        valid:
          max: 1
      - id: direction
        type: u1
        enum: effect_direction
        valid:
          in-enum: true
      - id: point
        type: direction_point
        if: direction == effect_direction::around_point or direction == effect_direction::into_point or direction == effect_direction::out_of_point
  layer:
    seq:
      - id: block_length
        type: u1
        valid:
          min: 1
          max: 50
      - id: direction
        type: u1
        enum: effect_direction
        valid:
          in-enum: true
      - id: point
        type: direction_point
        if: direction == effect_direction::around_point or direction == effect_direction::into_point or direction == effect_direction::out_of_point
      - id: gradient
        type: u1
        valid:
          max: 1
  fill:
    seq:
      - id: circuit
        type: u1
        valid:
          max: 1
      - id: direction
        type: u1
        enum: effect_direction
        valid:
          in-enum: true
      - id: point
        type: direction_point
        if: direction == effect_direction::around_point or direction == effect_direction::into_point or direction == effect_direction::out_of_point
      - id: gradient
        type: u1
        valid:
          max: 1
  alternate:
    seq:
      - id: direction
        type: u1
        enum: effect_direction
        valid:
          in-enum: true
      - id: point
        type: direction_point
        if: direction == effect_direction::around_point or direction == effect_direction::into_point or direction == effect_direction::out_of_point
      - id: gradient
        type: u1
        valid:
          max: 1
  direction_point:
    doc: The shape and centre that an effect moving around, into or out of a point uses.
    seq:
      - id: shape
        type: u1
        enum: point_shape
        valid:
          in-enum: true
      - id: x
        type: u1
      - id: y
        type: u1
  random:
    seq:
      - id: style
        type: u1
        enum: random_style
        valid:
          in-enum: true
      - id: speed
        type: u1
        if: style != random_style::fireworks
        valid:
          max: 100
      - id: bouncing_ball
        type: bouncing_ball
        if: style == random_style::bouncing_ball
      - id: bloom
        type: bloom
        if: style == random_style::bloom
      - id: greedy_snake
        type: greedy_snake
        if: style == random_style::greedy_snake
      - id: candy_crush
        type: candy_crush
        if: style == random_style::candy_crush
      - id: fireworks
        type: fireworks
        if: style == random_style::fireworks
      - id: geometry
        type: geometry
        if: style == random_style::geometry
      - id: palette
        type: curtain_palette
  bouncing_ball:
    seq:
      - id: quantity
        type: u1
        valid:
          min: 1
          max: 3
      - id: trail
        type: u1
        valid:
          max: 2
  bloom:
    seq:
      - id: radius
        type: u1
        valid:
          min: 1
          max: 5
      - id: bloom_all
        type: u1
        valid:
          max: 1
      - id: quantity
        type: u1
        valid:
          min: 1
          max: 10
      - id: same_colour
        type: u1
        valid:
          max: 1
      - id: background
        type: shared_values::rgb
        doc: Black leaves the curtain dark behind the blooms.
      - id: brightness
        type: u1
        valid:
          min: 1
          max: 15
  greedy_snake:
    seq:
      - id: quantity
        type: u1
        valid:
          min: 1
          max: 15
  candy_crush:
    seq:
      - id: rectangle_size
        type: u1
        enum: rectangle_size
        valid:
          in-enum: true
  fireworks:
    seq:
      - id: background
        type: shared_values::rgb
        doc: Black leaves the curtain dark behind the fireworks.
  geometry:
    seq:
      - id: num_shapes
        type: u1
        valid:
          min: 1
          max: 3
      - id: shapes
        type: geometry_shape
        repeat: expr
        repeat-expr: num_shapes
      - id: solid
        type: u1
        valid:
          max: 1
  geometry_shape:
    seq:
      - id: shape
        type: u1
        enum: point_shape
        valid:
          in-enum: true
      - id: radius
        type: u1
        valid:
          min: 3
          max: 6
  stacking:
    seq:
      - id: style
        type: u1
        enum: stacking_style
        valid:
          in-enum: true
      - id: speed
        type: u1
        valid:
          max: 100
      - id: layer
        type: layer
        if: style == stacking_style::layer
      - id: fill
        type: layer
        if: style == stacking_style::fill
      - id: fade
        type: fade
        if: style == stacking_style::fade
      - id: release
        type: fade
        if: style == stacking_style::release
      - id: palette
        type: curtain_palette
  fade:
    seq:
      - id: block_length
        type: u1
        valid:
          min: 1
          max: 50
      - id: same_colour
        type: u1
        valid:
          max: 1
      - id: direction
        type: u1
        enum: effect_direction
        valid:
          in-enum: true
      - id: point
        type: direction_point
        if: direction == effect_direction::around_point or direction == effect_direction::into_point or direction == effect_direction::out_of_point
      - id: gradient
        type: u1
        valid:
          max: 1
  linearity:
    seq:
      - id: style
        type: u1
        enum: linearity_style
        valid:
          in-enum: true
      - id: speed
        type: u1
        valid:
          max: 100
      - id: pixel
        type: pixel
        if: style == linearity_style::pixel
      - id: splice
        type: splice
        if: style == linearity_style::splice
      - id: padding
        type: padding
        if: style == linearity_style::padding
      - id: vibrate
        type: vibrate
        if: style == linearity_style::vibrate
      - id: palette
        type: curtain_palette
  pixel:
    seq:
      - id: block_length
        type: u1
        valid:
          min: 1
          max: 50
      - id: direction
        type: u1
        enum: effect_direction
        valid:
          in-enum: true
      - id: gradient
        type: u1
        valid:
          max: 1
  splice:
    seq:
      - id: block_length
        type: u1
        valid:
          min: 1
          max: 50
      - id: same_colour
        type: u1
        valid:
          max: 1
      - id: direction
        type: u1
        enum: effect_direction
        valid:
          in-enum: true
      - id: gradient
        type: u1
        valid:
          max: 1
  padding:
    seq:
      - id: progressive_brightness
        type: u1
        valid:
          max: 1
      - id: direction
        type: u1
        enum: effect_direction
        valid:
          in-enum: true
  vibrate:
    seq:
      - id: block_length
        type: u1
        valid:
          min: 1
          max: 50
      - id: direction
        type: u1
        enum: effect_direction
        valid:
          in-enum: true
  smudge:
    seq:
      - id: style
        type: u1
        enum: smudge_style
        valid:
          in-enum: true
      - id: speed
        type: u1
        valid:
          max: 100
      - id: cover
        type: smudge_cover
        if: style == smudge_style::cover
      - id: palette
        type: curtain_palette
  smudge_cover:
    seq:
      - id: colourful
        type: u1
        valid:
          max: 1
      - id: direction
        type: u1
        enum: cover_direction
        valid:
          in-enum: true
  curtain_palette:
    seq:
      - id: num_colours
        type: u1
        valid:
          min: 1
          max: 8
      - id: colours
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_colours
enums:
  curtain_layer_kind:
    0: painting
    2: text
  text_position:
    0: top
    1: middle
    2: bottom
  text_size:
    0: small
    1: large
  command_op:
    0x01: power
    0x04: brightness
    0x05: multi
    0x39: curtain_direction
  curtain_effect_type:
    1: undulate
    2: flow
    3: random
    4: stacking
    5: linearity
    6: spin
    7: smudge
  undulate_style:
    1: rhythm
    2: wave_crest
    3: flame
    4: double_helix
  flow_style:
    1: flexing
    2: layer
    3: fill
    4: alternate
  random_style:
    1: bouncing_ball
    2: bloom
    3: greedy_snake
    4: candy_crush
    5: fireworks
    6: geometry
  stacking_style:
    1: layer
    2: fill
    3: fade
    4: release
  linearity_style:
    1: pixel
    2: splice
    4: padding
    5: vibrate
  rectangle_size:
    0: small
    1: medium
    2: large
  effect_direction:
    1: up
    2: down
    3: left
    4: right
    9: to_middle_vertically
    10: to_middle_horizontally
    11: around_point
    13: into_point
    14: out_of_point
    15: snake_from_bottom_left
    16: snake_from_top_left
    17: snake_from_top_right
    18: snake_from_bottom_right
    19: converge_clockwise
    20: converge_anticlockwise
    21: spread_anticlockwise
    22: spread_clockwise
  point_shape:
    0: round
    1: rectangle
    2: diamond
  spin_style:
    1: lollipop
    2: windmill
  rhythm_grouping:
    1: unified
    2: individual
  smudge_style:
    1: graffiti
    2: cover
  cover_direction:
    1: up
    2: down
  curtain_marker:
    0x18: picture
    0x19: animation
  curtain_mode:
    84: spectrum
    86: floating_mist
    87: cross_star
    101: meteor_shower
    102: dream_colour
    103: falling_sand
    126: christmas_night
    127: colour_flip
  mist_position:
    0: top_left
    1: middle_left
    2: bottom_left
    3: top_centre
    4: centre
    5: bottom_centre
    6: top_right
    7: middle_right
    8: bottom_right
    9: random
  mist_column:
    0: left
    10: centre
    19: right
    255: random
  mist_row:
    0: bottom
    13: middle
    25: top
    255: random
  vertical_direction:
    0: up
    1: down
  outline:
    0: circle
    1: rectangle
    2: diamond
    255: mixed
  flow_direction:
    0: left
    1: right
