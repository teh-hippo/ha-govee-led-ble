meta:
  id: h6199
  title: Govee H6199 BLE protocol
  endian: le
  -builds-messages: true
  imports:
    - ../../protocol/blocks/framing
    - ../../protocol/blocks/shared_values
    - ../../protocol/blocks/standard_commands
    - ../../protocol/blocks/standard_queries
    - ../../protocol/blocks/standard_status
    - ../../protocol/blocks/lamp_reports
    - ../../protocol/blocks/selectors
    - ../../protocol/blocks/upload
    - ../../protocol/blocks/early_upload
    - ../../protocol/blocks/early_commands
    - ../../protocol/blocks/video_settings
    - ../../protocol/blocks/camera_controls
    - ../../protocol/blocks/dreamview
    - ../../protocol/blocks/effect_bodies
doc: A TV backlight that uses a camera to match the colours on screen.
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
            'framing::prefix::report': with_dreamview_reply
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
            - standard_commands::command_op::display_setting
            - standard_commands::command_op::relative_brightness
            - standard_commands::command_op::strip_direction
            - standard_commands::command_op::camera_position
            - standard_commands::command_op::gradual
            - standard_commands::command_op::dreamview
            - standard_commands::command_op::dreamview_members
            - standard_commands::command_op::dreamview_brightness
            - standard_commands::command_op::dreamview_saturation
            - standard_commands::command_op::dreamview_sample
            - standard_commands::command_op::dreamview_sound
            - standard_commands::command_op::dreamview_module
      - id: body
        size: 17
        type:
          switch-on: opcode
          cases:
            'standard_commands::command_op::power': power_cmd
            'standard_commands::command_op::brightness': brightness_register
            'standard_commands::command_op::multi': multi
            'standard_commands::command_op::display_setting': display_setting
            'standard_commands::command_op::relative_brightness': relative_brightness
            'standard_commands::command_op::strip_direction': control_value
            'standard_commands::command_op::camera_position': control_value
            'standard_commands::command_op::gradual': control_value
            'standard_commands::command_op::dreamview': flag
            'standard_commands::command_op::dreamview_members': member_connection
            'standard_commands::command_op::dreamview_brightness': member_level
            'standard_commands::command_op::dreamview_saturation': flag
            'standard_commands::command_op::dreamview_sample': sample
            'standard_commands::command_op::dreamview_sound': sound
            'standard_commands::command_op::dreamview_module': module_state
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
  multi:
    seq:
      - id: sub
        type: u1
        enum: standard_commands::multi_sub
        valid:
          any-of:
            - standard_commands::multi_sub::video
            - standard_commands::multi_sub::scene
            - standard_commands::multi_sub::diy
            - standard_commands::multi_sub::music
            - standard_commands::multi_sub::static
            - standard_commands::multi_sub::early_static_colour
            - standard_commands::multi_sub::early_music
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            'standard_commands::multi_sub::video': video_command
            'standard_commands::multi_sub::scene': scene_with_music
            'standard_commands::multi_sub::diy': diy_selector
            'standard_commands::multi_sub::music': music_selector
            'standard_commands::multi_sub::static': static_cmd
            'standard_commands::multi_sub::early_static_colour': early_commands_static_colour
            'standard_commands::multi_sub::early_music': early_commands_music_selector
  video_command:
    doc: >
      Every setting travels together, so an edit repeats the others as the lamp reported them. The fields repeated
      unchanged carry no limit here; what a user may ask for is limited by the model's video contract.
    seq:
      - id: capture
        doc: Part of the screen (0) or the whole screen (1).
        type: u1
      - id: source
        type: u1
        enum: selectors::video_source
        valid:
          any-of: [selectors::video_source::movie, selectors::video_source::game]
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
      - id: brightness
        doc: A brightness for the whole strip in video mode; lamps that do not offer it keep what they report.
        type: u1
      - id: padding
        size: 10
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
            - standard_queries::domain::segments
            - standard_queries::domain::colour_segments
            - standard_queries::domain::strip_direction
            - standard_queries::domain::camera_position
            - standard_queries::domain::camera_status
            - standard_queries::domain::gradual
            - standard_queries::domain::wifi_hardware
            - standard_queries::domain::wifi_firmware
            - standard_queries::domain::display_setting
            - standard_queries::domain::relative_brightness
            - standard_queries::domain::dreamview_members
            - standard_queries::domain::dreamview_brightness
            - standard_queries::domain::dreamview_saturation
            - standard_queries::domain::dreamview_sample
            - standard_queries::domain::dreamview_sound
            - standard_queries::domain::dreamview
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
            'standard_queries::domain::segments': segment_query_body(4)
            'standard_queries::domain::colour_segments': segment_query_body(4)
            'standard_queries::domain::strip_direction': zero_body
            'standard_queries::domain::camera_position': zero_body
            'standard_queries::domain::camera_status': zero_body
            'standard_queries::domain::gradual': zero_body
            'standard_queries::domain::wifi_hardware': zero_body
            'standard_queries::domain::wifi_firmware': zero_body
            'standard_queries::domain::display_setting': display_setting_query
            'standard_queries::domain::relative_brightness': relative_brightness_query
            'standard_queries::domain::dreamview_members': zero_body
            'standard_queries::domain::dreamview_brightness': zero_body
            'standard_queries::domain::dreamview_saturation': zero_body
            'standard_queries::domain::dreamview_sample': zero_body
            'standard_queries::domain::dreamview_sound': zero_body
            'standard_queries::domain::dreamview': zero_body
            'standard_queries::domain::dreamview_module': module_query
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
            - standard_status::domain::segments
            - standard_status::domain::colour_segments
            - standard_status::domain::strip_direction
            - standard_status::domain::camera_position
            - standard_status::domain::camera_status
            - standard_status::domain::gradual
            - standard_status::domain::wifi_hardware
            - standard_status::domain::wifi_firmware
            - standard_status::domain::display_setting
            - standard_status::domain::relative_brightness
            - standard_status::domain::dreamview_members
            - standard_status::domain::dreamview_brightness
            - standard_status::domain::dreamview_saturation
            - standard_status::domain::dreamview_sample
            - standard_status::domain::dreamview_sound
            - standard_status::domain::dreamview
            - standard_status::domain::dreamview_module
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
            'standard_status::domain::segments': segment_page_reply(segment_count, segment_group_size)
            'standard_status::domain::colour_segments': colour_segment_page_reply(segment_count, segment_group_size)
            'standard_status::domain::strip_direction': control_value_reply
            'standard_status::domain::camera_position': control_value_reply
            'standard_status::domain::camera_status': camera_reply
            'standard_status::domain::gradual': control_value_reply
            'standard_status::domain::wifi_hardware': version_reply
            'standard_status::domain::wifi_firmware': version_reply
            'standard_status::domain::display_setting': display_setting_reply
            'standard_status::domain::relative_brightness': relative_brightness_reply
            'standard_status::domain::dreamview_members': connections_reply
            'standard_status::domain::dreamview_brightness': levels_reply
            'standard_status::domain::dreamview_saturation': flag_reply
            'standard_status::domain::dreamview_sample': sample_reply
            'standard_status::domain::dreamview_sound': sound_reply
            'standard_status::domain::dreamview': flag_reply
            'standard_status::domain::dreamview_module': module_reply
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
            'standard_status::colour_mode::video': video_reply
            'standard_status::colour_mode::static': static_reply
            'standard_status::colour_mode::early_static': static_reply
            'standard_status::colour_mode::scene_groups': group_scene_reply
            'standard_status::colour_mode::scene': scene_reply
            'standard_status::colour_mode::diy': diy_reply
            'standard_status::colour_mode::music': music_reply
            'standard_status::colour_mode::early_music': early_commands_music_reply
  group_scene_reply:
    seq:
      - id: composite_id
        type: s2le
      - id: codes
        type: s2le
        repeat: expr
        repeat-expr: 5
      - id: unknown_tail
        size-eos: true
  video_reply:
    doc: Values as reported. Saturation is signed, and sound is on only for 1.
    seq:
      - id: capture
        type: u1
      - id: source
        type: u1
        enum: selectors::video_source
      - id: saturation
        type: s1
      - id: sound_effects
        type: u1
      - id: softness
        type: u1
      - id: brightness
        type: u1
      - id: unread
        size-eos: true
  upload_body:
    doc: A reassembled upload, including its zero padding to whole frames.
    seq:
      - id: header
        type: upload::header
      - id: subtype
        type: u1
        enum: effect_bodies::upload_subtype
        valid:
          any-of:
            - effect_bodies::upload_subtype::palette_scene
            - effect_bodies::upload_subtype::layered_effect
            - effect_bodies::upload_subtype::palette_diy
      - id: body
        size-eos: true
        type:
          switch-on: subtype
          cases:
            'effect_bodies::upload_subtype::palette_scene': palette_scene
            'effect_bodies::upload_subtype::layered_effect': layered_effect
            'effect_bodies::upload_subtype::palette_diy': palette_diy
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
      - id: mask
        type: segment_mask
        size-eos: true
  early_commands_static_colour:
    instances:
      tail_size:
        value: 9
    doc: A Kelvin write carries its companion RGB in the colour field and the temperature beside it.
    seq:
      - id: rgb
        type: shared_values::rgb
      - id: kelvin
        type: u2be
      - id: mask
        type: u2le
        valid:
          max: 0x7fff
      - id: unknown_tail
        size: tail_size
  early_commands_music_selector:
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
        valid:
          max: 99
      - id: is_calm
        type: u1
        valid:
          max: 1
        if: mode_id == early_commands::music_mode::rhythm
      - id: has_fixed_colour
        type: u1
        valid:
          max: 1
        if: mode_id != early_commands::music_mode::energetic
      - id: rgb
        type: shared_values::rgb
        if: mode_id != early_commands::music_mode::energetic
      - id: unknown_tail
        size: tail_size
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
  relative_brightness:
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
  control_value:
    doc: Strip direction clockwise (0) or anticlockwise (1); camera at the top (0) or bottom (1); gradient off (0) or on (1).
    seq:
      - id: value
        type: u1
      - id: unknown_tail
        size-eos: true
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
  relative_brightness_query:
    seq:
      - id: selector
        contents: [0x01]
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
  static_reply:
    seq:
      - id: sub
        type: u1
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
  early_commands_music_reply:
    doc: Keep reported sensitivity and flags raw; an unrecognised mode's suffix stays opaque.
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
        if: has_colour_fields
      - id: rgb
        type: shared_values::rgb
        if: has_colour_fields
      - id: unknown_tail
        size-eos: true
    instances:
      has_colour_fields:
        value: >-
          mode_id == early_commands::music_mode::rolling or mode_id == early_commands::music_mode::spectrum or mode_id ==
          early_commands::music_mode::rhythm_without_style or mode_id == early_commands::music_mode::rhythm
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
  colour_segment_page_reply:
    doc: |
      RGB records without brightness, answering the colour segment query. Records past the
      model's segment count and any trailing octets are retained, never interpreted.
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
      - id: colours
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_colours
      - id: unused
        size-eos: true
    instances:
      num_colours:
        doc: Meaningful record count on this page.
        value: 'group * group_size <= segment_count ? group_size : segment_count - (group - 1) * group_size'
  control_value_reply:
    doc: Strip direction clockwise (0) or anticlockwise (1); camera at the top (0) or bottom (1); gradient off (0) or on (1).
    seq:
      - id: value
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
  flag_reply:
    doc: DreamView off (0) or on (1); also saturation as a percentage.
    seq:
      - id: value
        type: u1
      - id: unknown_tail
        size-eos: true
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
            'dreamview::module_setting::same_brightness': flag_reply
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
