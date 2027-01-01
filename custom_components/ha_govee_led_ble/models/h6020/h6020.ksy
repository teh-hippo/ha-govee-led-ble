meta:
  id: h6020
  title: Govee H6020 BLE protocol
  endian: le
  -builds-messages: true
  imports:
    - ../../protocol/blocks/bulk_status
    - ../../protocol/blocks/framing
    - ../../protocol/blocks/standard_commands
    - ../../protocol/blocks/standard_queries
    - ../../protocol/blocks/standard_status
    - ../../protocol/blocks/lamp_reports
    - ../../protocol/blocks/upload
    - ../../protocol/blocks/upload16
    - ../../protocol/blocks/effect_bodies
    - ../../protocol/blocks/shared_values
    - ../../protocol/blocks/dreamview_module
doc: A colour-changing table lamp with a built-in JBL speaker.
enums:
  command_op:
    0x01: power
    0x04: brightness
    0x05: multi
    0x30: strip_direction
    0x34: forget_phone  # disconnects the phone and drops its pairing
    0x37: disconnect_speaker  # disconnects the phone and keeps its pairing
    0x60: dreamview_module
    0x75: play_white_noise
    0x79: speaker_volume
    0x7a: white_noise_switch
    0x7c: delete_preset
    0xa3: gradual
  detail_kind:
    0x01: light_status
    0x02: speaker_status
    0x03: battery
  raster_capacity:
    5: outer
    10: middle
  speaker_report_kind:
    1: playing
    2: volume
  preset_operation:
    3: add
    4: reorder
  movement:
    1: up
    2: down
    4: diffuse
    5: gather
    6: vertical
    7: horizontal
    8: clockwise
    9: anticlockwise
  outline:
    1: circle
    2: square
    3: diamond
  effect:
    1: breathe
    2: gradient
    3: fire
    4: rainbow
    5: dream
    7: hopping
    8: fireworks
    9: smudge
    10: ripple
    11: flexing
    12: flexing_shape
    13: kaleidoscope
    14: stacking
    15: stacking_shape
    16: alternate
    17: alternate_shape
    18: bouncing_ball
    19: snake
    20: candy_crush
    21: stripes
  drawing_target:
    1: all
    2: lamp
    3: base
  music_mode:
    56: rhythm
    57: energetic
    64: fire
    65: separation
    66: hopping
    67: bloom
    68: gridding
    69: ripple
    70: kaleidoscope
    71: meteor_shower
    72: flexing
    73: sky
    74: color_painting
    75: dandelion
    76: drifting
    77: windmill
    78: beat_a
    79: beat_b
  music_spread:
    1: up
    3: spread
    5: down
  music_vertical:
    0: up
    1: down
  music_rotation:
    0: clockwise
    1: counterclockwise
types:
  write:
    seq:
      - id: header
        type: u1
        enum: framing::prefix
        valid:
          any-of: [framing::prefix::command, framing::prefix::query, framing::prefix::byte_index_upload, framing::prefix::word_index_upload, framing::prefix::bulk]
      - id: body
        size: _io.size - 2
        type:
          switch-on: header
          cases:
            'framing::prefix::byte_index_upload': upload::frame_body
            'framing::prefix::word_index_upload': upload16::frame_body
            'framing::prefix::command': command_write
            'framing::prefix::query': status_query
            'framing::prefix::bulk': bulk_query_body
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
          any-of: [framing::prefix::query, framing::prefix::command, framing::prefix::report, framing::prefix::byte_index_upload, framing::prefix::word_index_upload, framing::prefix::bulk]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            'framing::prefix::query': status_reply(segment_count, segment_group_size)
            'framing::prefix::report': lamp_reports_reply
            'framing::prefix::bulk': bulk_status_frame_reply
            _: ack_reply(header.to_i)
      - id: checksum
        type: u1
  device_record:
    enums:
      field:
        0x01: power
        0x04: brightness
        0x05: colour_mode
        0x07: device_info
        0x42: device_settings
        0x71: player_state
        0x79: speaker_volume
        0x7a: white_noise_switch
        0xa5: section_chunk
    seq:
      - id: domain
        type: u1
        enum: field
      - id: length
        type: u1
      - id: body
        size: length
        type:
          switch-on: domain
          cases:
            'field::power': power_reply
            'field::brightness': brightness_reply
            'field::colour_mode': colour_mode_body
            'field::device_info': device_info_reply
            'field::device_settings': device_settings_reply
            'field::player_state': player_state_reply
            'field::speaker_volume': speaker_volume_reply
            'field::white_noise_switch': white_noise_switch_reply
            'field::section_chunk': section_chunk
  section_chunk:
    doc: Concatenate the payloads in reply order before reading the section records.
    seq:
      - id: index
        type: u1
      - id: payload
        size-eos: true
  packed_sections:
    seq:
      - id: segments
        type: segment_record_reply
        repeat: eos
  bulk_payload:
    params:
      - id: segment_count
        type: u1
      - id: group_size
        type: u1
    seq:
      - id: records
        type: device_record
        repeat: eos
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
            'command_op::gradual': flag_cmd
            'command_op::strip_direction': switch_cmd
            'command_op::play_white_noise': play_white_noise_cmd
            'command_op::speaker_volume': speaker_volume_cmd
            'command_op::white_noise_switch': white_noise_switch_cmd
            'command_op::delete_preset': delete_preset
            'command_op::disconnect_speaker': zero_body
            'command_op::forget_phone': zero_body
            'command_op::dreamview_module': music_group_command
  multi:
    seq:
      - id: sub
        type: u1
        enum: standard_commands::multi_sub
        valid:
          any-of:
            - standard_commands::multi_sub::scene
            - standard_commands::multi_sub::music
            - standard_commands::multi_sub::diy
            - standard_commands::multi_sub::static
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            'standard_commands::multi_sub::static': static_cmd
            'standard_commands::multi_sub::scene': scene_with_music
            'standard_commands::multi_sub::music': music_selector
            'standard_commands::multi_sub::diy': diy_selector
  music_selector:
    seq:
      - id: mode
        type: u1
        enum: music_mode
        valid:
          in-enum: true
      - id: sensitivity
        type: u1
        valid:
          max: 99
      - id: padding
        type: u1
        valid: 0
        repeat: eos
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
            - standard_queries::domain::gradual
            - standard_queries::domain::segments
            - standard_queries::domain::dreamview_module
            - standard_queries::domain::lamp_presets
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_queries::domain::power': zero_body
            'standard_queries::domain::brightness': zero_body
            'standard_queries::domain::colour_mode': colour_mode_query_body
            'standard_queries::domain::gradual': zero_body
            'standard_queries::domain::segments': segment_query_body(2)
            'standard_queries::domain::dreamview_module': music_group_query
            'standard_queries::domain::lamp_presets': preset_query
  colour_mode_body:
    seq:
      - id: mode
        type: u1
        enum: standard_status::colour_mode
        valid:
          any-of:
            - standard_status::colour_mode::scene
            - standard_status::colour_mode::diy
            - standard_status::colour_mode::music
            - standard_status::colour_mode::music_indicator
            - standard_status::colour_mode::whole_static
            - standard_status::colour_mode::static
      - id: mode_body
        size-eos: true
        type:
          switch-on: mode
          cases:
            'standard_status::colour_mode::scene': scene_reply
            'standard_status::colour_mode::diy': diy_reply
            'standard_status::colour_mode::music': music_mode_body
            'standard_status::colour_mode::music_indicator': mode_indicator
            'standard_status::colour_mode::whole_static': mode_indicator
            'standard_status::colour_mode::static': static_reply
  mode_indicator:
    doc: Selects the mode without reporting a colour or music code.
    seq:
      - id: unknown_tail
        size-eos: true
  music_mode_body:
    seq:
      - id: mode_id
        type: u1
      - id: raw_sensitivity
        type: u1
      - id: subcode
        type: u2le
        if: mode_id == 0xfe
      - id: unknown_tail
        size-eos: true
    instances:
      reported_sensitivity:
        value: 'raw_sensitivity > 99 ? 99 : raw_sensitivity'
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
            - standard_status::domain::gradual
            - standard_status::domain::segments
            - standard_status::domain::dreamview_module
            - standard_status::domain::lamp_presets
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::power': power_reply
            'standard_status::domain::brightness': brightness_reply
            'standard_status::domain::colour_mode': colour_mode_body
            'standard_status::domain::gradual': flag_reply
            'standard_status::domain::segments': segment_page_reply(segment_count, segment_group_size)
            'standard_status::domain::dreamview_module': music_group_reply
            'standard_status::domain::lamp_presets': preset_reply
  preset_query:
    doc: Group 0 asks how many presets there are; group 1 asks for a page of them.
    seq:
      - id: group
        type: u1
        valid:
          max: 1
      - id: page
        type: u1
      - id: padding
        size-eos: true
  preset_reply:
    seq:
      - id: group
        type: u1
      - id: count
        type: u1
        if: group == 0
      - id: page
        type: u1
        if: group != 0
      - id: records
        type: preset_record
        repeat: expr
        repeat-expr: 3
        if: group != 0
      - id: padding
        size-eos: true
  preset_record:
    seq:
      - id: kind
        type: u1
      - id: value
        size: 4
        type:
          switch-on: kind
          cases:
            0: preset_colour
            1: preset_scene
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
  preset_scene:
    seq:
      - id: scene_code
        type: u2
      - id: music_code
        type: u2
  preset_edit:
    seq:
      - id: operation
        type: u1
        enum: preset_operation
        valid:
          in-enum: true
      - id: num_entries
        type: u1
        if: operation == preset_operation::reorder
      - id: entries
        type: preset_entry
        repeat: expr
        repeat-expr: 'operation == preset_operation::add ? 1 : num_entries'
      - id: scene
        type: preset_scene_add
        if: operation == preset_operation::add and entries[0].kind == 1
  preset_scene_add:
    seq:
      - id: music_code
        type: u2
      - id: subtype
        type: u1
        valid:
          any-of: [0x58, 0xff]
      - id: len_data
        type: u2
        if: subtype != 0xff
      - id: data
        size: len_data
        if: subtype != 0xff
  preset_entry:
    seq:
      - id: kind
        type: u1
        valid:
          max: 1
      - id: value
        size: 'kind == 1 ? 2 : 4'
  delete_preset:
    seq:
      - id: kind
        type: u1
        valid:
          max: 1
      - id: white
        type: u1
        if: kind == 0
      - id: identifier
        size: 'kind == 0 and white == 0 ? 3 : 2'
      - id: padding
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
            - effect_bodies::upload_subtype::lamp_presets
            - effect_bodies::upload_subtype::native_layers
            - effect_bodies::upload_subtype::music_body
      - id: body
        type:
          switch-on: subtype
          cases:
            'effect_bodies::upload_subtype::lamp_presets': preset_edit
            'effect_bodies::upload_subtype::native_layers': native_effect
            'effect_bodies::upload_subtype::music_body': music_body
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  native_effect:
    seq:
      - id: len_effect
        type: u2
      - id: effect
        size: len_effect
        type: scene_effect_payload
  music_body:
    seq:
      - id: mode
        type: u1
        enum: music_mode
        valid:
          in-enum: true
      - id: num_palette
        type: u1
        valid:
          min: 1
          max: 8
      - id: palette
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_palette
      - id: tail
        type:
          switch-on: mode
          cases:
            'music_mode::rhythm': music_style
            'music_mode::beat_a': music_style
            'music_mode::beat_b': music_style
            'music_mode::separation': music_separation
            'music_mode::hopping': music_background
            'music_mode::bloom': music_background
            'music_mode::gridding': music_background
            'music_mode::ripple': music_background
            'music_mode::meteor_shower': music_background
            'music_mode::drifting': music_background
            'music_mode::sky': music_sky
            'music_mode::color_painting': music_painting
            'music_mode::dandelion': music_dandelion
            'music_mode::windmill': music_windmill
  music_style:
    seq:
      - id: style
        type: u1
        valid:
          max: 1
  music_separation:
    seq:
      - id: gradient
        type: u1
        valid:
          max: 1
      - id: direction
        type: u1
        enum: music_spread
        valid:
          in-enum: true
      - id: reserved
        type: u1
        valid: 0
      - id: speed
        type: u1
  music_background:
    seq:
      - id: base_colour
        type: shared_values::rgb
      - id: relative_brightness
        type: u1
  music_sky:
    seq:
      - id: base_colour
        type: shared_values::rgb
  music_painting:
    seq:
      - id: reserved
        type: u1
        valid: 0
      - id: base_colour
        type: shared_values::rgb
      - id: relative_brightness
        type: u1
  music_dandelion:
    doc: Firmware before 1.00.25 has no background, so its upload ends after the two switches.
    seq:
      - id: direction
        type: u1
        enum: music_vertical
        valid:
          in-enum: true
      - id: colourful_effect
        type: u1
        valid:
          max: 1
      - id: base_colour
        type: shared_values::rgb
        if: has_background
      - id: relative_brightness
        type: u1
        if: has_background
    instances:
      has_background:
        value: _io.size - _io.pos >= 4
  music_windmill:
    seq:
      - id: direction
        type: u1
        enum: music_rotation
        valid:
          in-enum: true
  word_indexed_upload_body:
    seq:
      - id: header
        type: upload16::header
      - id: subtype
        type: u1
        enum: effect_bodies::upload_subtype
        valid: effect_bodies::upload_subtype::native_layers
      - id: drawing
        type: raster_drawing
  raster_drawing:
    seq:
      - id: len_effect
        type: u2
      - id: effect
        size: len_effect
        type: graffiti_effect_payload
  sprite_scene:
    seq:
      - id: len_effect
        type: u2
      - id: kind
        type: u1
      - id: speed
        type: u1
      - id: direction
        type: u1
        doc: Kinds without a direction keep another setting here.
      - id: rest
        size-eos: true
        valid:
          expr: _.size == len_effect - 3
  scene_effect_payload:
    seq:
      - id: kind
        type: u1
        valid:
          min: 1
          max: 0x15
      - id: body
        size-eos: true
  graffiti_effect_payload:
    seq:
      - id: kind
        contents: [0x16]
      - id: body
        size-eos: true
        type: graffiti
  graffiti:
    seq:
      - id: background
        type: shared_values::rgb
      - id: brightness
        type: u1
      - id: group_mode
        type: u1
        enum: shared_values::drawing_mode
      - id: top
        type: layer_group(outer_capacity)
      - id: middle
        type: layer_group(raster_capacity::middle.to_i)
      - id: bottom
        type: layer_group(outer_capacity)
      - id: remainder
        size-eos: true
        valid:
          expr: _.size == 0
    instances:
      outer_capacity:
        value: 'group_mode == shared_values::drawing_mode::mixed ? raster_capacity::outer.to_i : 0'
  layer_group:
    params:
      - id: capacity
        type: u1
    seq:
      - id: num_layers
        type: u1
        valid:
          max: capacity
      - id: layers
        type: layer
        repeat: expr
        repeat-expr: num_layers
  layer:
    seq:
      - id: len_record
        type: u2
      - id: record
        size: len_record
        type: layer_record
  layer_record:
    seq:
      - id: kind
        type: u1
        enum: drawing_target
        valid:
          in-enum: true
      - id: len_image
        type: u2
        valid: _io.size - 11
      - id: image
        size: len_image
      - id: action
        type: u1
      - id: speed
        type: u1
      - id: brightness
        type: u1
      - id: ordinal
        type: u1
      - id: duration
        type: u2
      - id: transitions
        size: 2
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
  static_cmd:
    seq:
      - id: static_sub
        type: u1
        enum: standard_commands::static_sub
        valid:
          any-of:
            - standard_commands::static_sub::colour
            - standard_commands::static_sub::brightness
            - standard_commands::static_sub::levels
      - id: static_body
        size: 15
        type:
          switch-on: static_sub
          cases:
            'standard_commands::static_sub::colour': static_colour
            'standard_commands::static_sub::brightness': static_brightness
            'standard_commands::static_sub::levels': static_levels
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
  static_levels:
    doc: >
      The level of each section in order, or a group number from 1 and then the levels of that group.
      Places past the last section hold zeros.
    seq:
      - id: values
        type: u1
        repeat: eos
  static_brightness:
    doc: >
      Segment-relative brightness, not the level of a white colour-temperature mode. It compounds with master brightness.
    seq:
      - id: percent
        type: u1
      - id: mask
        type: segment_mask
        size-eos: true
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
  flag_cmd:
    doc: Boolean register body; byte 0 carries 0 or 1 and the remaining bytes are zero.
    seq:
      - id: value
        type: u1
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  switch_cmd:
    seq:
      - id: selector
        doc: The switch number. 0 selects the light, 1 the base; the model names the others.
        type: u1
        valid:
          any-of: [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 0x0a, 0x0b]
      - id: value
        type: u1
        valid:
          any-of: [0, 1]
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  play_white_noise_cmd:
    seq:
      - id: state
        doc: 1 plays the white noise that follows; 0 stops.
        type: u1
        valid:
          any-of: [0, 1]
      - id: code
        type: u2le
        if: state == 1
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  speaker_volume_cmd:
    seq:
      - id: level
        type: u1
        valid:
          min: 1
          max: 100
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  white_noise_switch_cmd:
    seq:
      - id: disabled
        type: u1
        valid:
          any-of: [0, 1]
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
  bulk_query_body:
    doc: Asked whole and answered over several frames. The settings are command 3, the Bluetooth names command 6.
    seq:
      - id: command
        type: u1
        valid:
          any-of: [3, 6]
      - id: num_domains
        type: u1
        valid:
          expr: '_ == (command == 3 ? 7 : 1)'
      - id: domains
        size: num_domains
        if: command == 3
        valid:
          expr: '_ == [0x42, 0x36, 0x7a, 0x71, 0x79, 0xa5, 0x41]'
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  speaker_names_query:
    seq:
      - id: header
        contents: [0xac]
      - id: command
        contents: [0x06, 0x01]
      - id: padding
        size: 16
      - id: checksum
        type: u1
  speaker_names:
    doc: The phone connected for audio, then the name the lamp pairs under.
    seq:
      - id: connected
        type: u1
      - id: len_phone
        type: u1
      - id: phone
        type: str
        size: len_phone
        encoding: UTF-8
      - id: len_lamp
        type: u1
      - id: lamp
        type: str
        size: len_lamp
        encoding: UTF-8
  device_settings_query:
    seq:
      - id: header
        contents: [0xac]
      - id: body
        type: device_settings_query_body
      - id: checksum
        type: u1
  device_settings_query_body:
    seq:
      - id: command
        contents: [0x03, 0x07]
      - id: domains
        contents: [0x42, 0x36, 0x7a, 0x71, 0x79, 0xa5, 0x41]
      - id: padding
        size: 9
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
  static_reply:
    seq:
      - id: gradual
        type: u1
      - id: kelvin
        type: s2be
      - id: unknown_tail
        size-eos: true
  device_info_reply:
    seq:
      - id: selector
        type: u1
        enum: bulk_status::device_info_kind
      - id: detail
        size-eos: true
        type:
          switch-on: selector
          cases:
            'bulk_status::device_info_kind::ble': ble_info_reply
            'bulk_status::device_info_kind::wifi': wifi_info_reply
  ble_info_reply:
    seq:
      - id: device_id
        size: 8
      - id: firmware
        type: version_triplet_reply
      - id: hardware
        type: version_triplet_reply
      - id: dsp
        type: u2
  wifi_info_reply:
    seq:
      - id: mac
        size: 6
      - id: firmware
        type: version_triplet_reply
      - id: hardware
        type: version_triplet_reply
  version_triplet_reply:
    seq:
      - id: major
        type: s1
      - id: minor
        type: s1
      - id: patch
        type: s1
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
            - lamp_reports::report::dreamview
            - lamp_reports::report::speaker
      - id: body
        size-eos: true
        type:
          switch-on: report
          cases:
            'lamp_reports::report::brightness': lamp_reports_brightness_reply
            'lamp_reports::report::detail': detail_reply
            'lamp_reports::report::dreamview': music_group_report
            'lamp_reports::report::speaker': speaker_report
  speaker_report:
    doc: The speaker changed what it plays, or its volume.
    seq:
      - id: kind
        type: u1
        enum: speaker_report_kind
      - id: body
        size-eos: true
        type:
          switch-on: kind
          cases:
            'speaker_report_kind::playing': player_state_reply
            'speaker_report_kind::volume': speaker_volume_reply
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
        enum: detail_kind
      - id: body
        size-eos: true
        type:
          switch-on: kind
          cases:
            'detail_kind::light_status': light_status_reply
            'detail_kind::speaker_status': speaker_status_reply
            'detail_kind::battery': battery_status
    instances:
      switches:
        value: body
        if: kind == detail_kind::light_status
  speaker_status_reply:
    seq:
      - id: speaker
        type: u1
      - id: connected
        type: u1
      - id: pairing
        type: u1
      - id: unknown_tail
        size-eos: true
    instances:
      bluetooth_speaker:
        value: speaker == 1
      speaker_pairing:
        value: pairing == 1
      phone_connected:
        value: connected == 1
  light_status_reply:
    doc: The light and the base switch separately; the lamp is on while either is.
    seq:
      - id: light
        type: u1
      - id: base
        type: u1
      - id: unknown_tail
        size-eos: true
    instances:
      part_0:
        value: light == 1
      part_1:
        value: base == 1
      is_on:
        value: part_0 or part_1
  bulk_status_frame_reply:
    seq:
      - id: index
        type: u1
      - id: body
        size: 17
        type:
          switch-on: index
          cases:
            0: first_frame_reply
  first_frame_reply:
    seq:
      - id: frame_count
        type: u2
      - id: final_size
        type: u1
      - id: command
        type: u1
        valid:
          any-of: [3, 6]
      - id: discriminator
        type: u1
      - id: payload
        size: 12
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
  player_state_reply:
    doc: What the speaker is playing.
    seq:
      - id: source
        type: u1
      - id: state
        type: u1
        if: _io.size >= 2
      - id: code
        doc: The white noise, while the source is white noise.
        type: u2le
        if: source == 1 and _io.size >= 4
      - id: unknown_tail
        size-eos: true
    instances:
      phone_connected:
        doc: A phone plays through the speaker.
        value: source == 2
      is_playing_white_noise:
        value: "source == 1 and _io.size >= 4 ? state == 2 : false"
  speaker_volume_reply:
    seq:
      - id: level
        type: u1
      - id: unknown_tail
        size-eos: true
  white_noise_switch_reply:
    seq:
      - id: disabled
        type: u1
      - id: unknown_tail
        size-eos: true
    instances:
      is_enabled:
        value: disabled == 0
  device_settings_reply:
    seq:
      - id: switches
        type: u1
      - id: speaker_flags
        type: u1
      - id: battery
        type: battery_status
      - id: flags
        type: u1
        if: _io.size >= 4
      - id: tail
        size-eos: true
    instances:
      part_0:
        value: (switches & 0x40) != 0
      part_1:
        value: (switches & 0x20) != 0
      is_on:
        doc: Either the lamp or the base is lit.
        value: part_0 or part_1
      bluetooth_speaker:
        value: (speaker_flags & 0x80) != 0
      speaker_pairing:
        value: (speaker_flags & 0x40) != 0
      pairing_effect:
        value: (speaker_flags & 0x20) != 0
      pairing_sound:
        value: (speaker_flags & 0x10) != 0
      silent_power_up:
        value: (speaker_flags & 0x08) != 0
      energy_saving:
        value: (speaker_flags & 0x04) != 0
      indicator_light:
        value: (speaker_flags & 0x02) != 0
      shield_mode:
        value: (speaker_flags & 0x01) != 0
      touch_key:
        value: (flags & 0x80) != 0
        if: _io.size >= 4
      touch_wake:
        value: (flags & 0x40) != 0
        if: _io.size >= 4
  battery_status:
    seq:
      - id: flags
        type: u1
    instances:
      charging:
        value: (flags & 0x80) != 0
      level:
        doc: Five steps; the reference shows any other value as the highest.
        value: (flags >> 4) & 7
      charged:
        value: (flags & 0x08) != 0
      plain_standby:
        doc: With energy saving on, the reference shows standby while this is set and energy-saving standby while it is clear.
        value: (flags & 0x04) != 0
      too_hot:
        doc: The reference warns that the lamp is too hot while this is set.
        value: (flags & 0x02) != 0
      standby:
        value: (flags & 0x01) != 0
  matrix_motion:
    seq:
      - id: len_body
        type: u2
      - id: motion
        type: u1
        enum: effect
        valid:
          in-enum: true
      - id: speed
        type: u1
      - id: direction
        type: u1
        enum: movement
        if: has_direction
      - id: shape
        type: u1
        enum: outline
        if: has_shape
      - id: reserved
        contents: [0, 0]
        if: has_reserved
      - id: width
        type: u1
        if: has_width
      - id: cube
        type: u1
        if: has_cube
      - id: count
        type: u1
        if: has_count
      - id: ball_setting
        contents: [3]
        if: has_ball
      - id: trail
        type: u1
        if: has_ball
      - id: ripple_settings
        contents: [1, 1]
        if: has_ripple
      - id: mode
        contents: [0]
        if: has_mode
      - id: kaleidoscope_mode
        contents: [1]
        if: has_kaleidoscope_mode
      - id: background
        type: shared_values::rgb
        if: has_background
      - id: num_colours
        type: u1
      - id: colours
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_colours
    instances:
      encoded_size:
        value: sizeof<u2> + len_body
      body_size:
        value: >-
          3 + has_direction.to_i + has_shape.to_i + has_width.to_i + has_cube.to_i + has_count.to_i
          + (has_reserved ? reserved.size : 0) + (has_ball ? ball_setting.size + 1 : 0)
          + (has_ripple ? ripple_settings.size : 0) + (has_mode ? mode.size : 0)
          + (has_kaleidoscope_mode ? kaleidoscope_mode.size : 0)
          + (num_colours + has_background.to_i) * sizeof<shared_values::rgb>
      has_reserved:
        value: motion == effect::flexing_shape
      has_cube:
        value: motion == effect::candy_crush
      has_count:
        value: has_ball or motion == effect::snake
      has_ball:
        value: motion == effect::bouncing_ball
      has_ripple:
        value: motion == effect::ripple
      has_mode:
        value: motion == effect::flexing or motion == effect::flexing_shape or motion == effect::stacking or motion == effect::stacking_shape
      has_kaleidoscope_mode:
        value: motion == effect::kaleidoscope
      has_shape:
        value: motion == effect::flexing_shape or motion == effect::kaleidoscope or motion == effect::stacking_shape
      has_direction:
        value: has_shape or motion == effect::dream or motion == effect::smudge or motion == effect::flexing or motion == effect::stacking or motion == effect::alternate or motion == effect::alternate_shape or motion == effect::stripes
      has_width:
        value: motion == effect::kaleidoscope or motion == effect::stacking or motion == effect::stacking_shape or motion == effect::stripes
      has_background:
        value: motion == effect::hopping or motion == effect::fireworks or motion == effect::ripple or motion == effect::bouncing_ball or motion == effect::snake
