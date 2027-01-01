meta:
  id: h60b0
  title: Govee H60B0 BLE protocol
  -builds-messages: true
  imports:
    - ../../protocol/blocks/framing
    - ../../protocol/blocks/shared_values
    - ../../protocol/blocks/bulk_status
    - ../../protocol/blocks/effect_bodies
    - ../../protocol/blocks/lamp_reports
    - ../../protocol/blocks/power_on
    - ../../protocol/blocks/standard_queries
    - ../../protocol/blocks/standard_status
    - ../../protocol/blocks/upload
    - ../../protocol/blocks/dreamview_module
doc: A floor lamp that projects ripples onto the ceiling and lights the room below.
types:
  bulk_payload:
    params:
      - id: segment_count
        type: u1
      - id: group_size
        type: u1
    seq:
      - id: records
        type: bulk_record
        repeat: eos
  bulk_record:
    seq:
      - id: domain
        type: u1
        enum: bulk_status::domain
      - id: length
        type: u1
      - id: body
        size: length
        type:
          switch-on: domain
          cases:
            'bulk_status::domain::power': bulk_status_power_reply
            'bulk_status::domain::brightness': bulk_status_brightness_reply
            'bulk_status::domain::colour_mode': colour_mode
            'bulk_status::domain::device_info': device_info_reply
            'bulk_status::domain::power_on_behaviour': power_on_reply
            # The connection reply includes all nine positions even before section controls are available.
            'bulk_status::domain::segments': segment_page_reply(9, 4)
            'bulk_status::domain::source_parts': detail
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
            - effect_bodies::upload_subtype::music_body
            - effect_bodies::upload_subtype::ripple_scene
            - effect_bodies::upload_subtype::native_layers
      - id: body
        size-eos: true
        type:
          switch-on: subtype
          cases:
            'effect_bodies::upload_subtype::lamp_presets': preset_edit
            'effect_bodies::upload_subtype::music_body': music_body
            'effect_bodies::upload_subtype::ripple_scene': ripple_upload
            'effect_bodies::upload_subtype::native_layers': source_fade_body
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
          any-of: [0x0a, 0x5a, 0xff]
      - id: len_data
        type: u2le
        if: subtype != 0xff
      - id: data
        size: len_data
        if: subtype != 0xff
  music_body:
    seq:
      - id: effect
        type:
          switch-on: mode
          cases:
            'side_mode::combined': side_pair
            _: side
    instances:
      mode:
        pos: 0
        type: u1
        enum: side_mode
  write:
    seq:
      - id: header
        type: u1
        enum: framing::prefix
        valid:
          any-of: [framing::prefix::command, framing::prefix::query, framing::prefix::byte_index_upload, framing::prefix::bulk]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            'framing::prefix::command': command_write
            'framing::prefix::query': status_query
            'framing::prefix::byte_index_upload': upload::frame_body
            'framing::prefix::bulk': combined_query
      - id: checksum
        type: u1
  combined_query:
    seq:
      - id: command
        contents: [0x03, 0x04]
      - id: domains
        contents: [0x41, 0xa5, 0x42, 0x2c]
      - id: padding
        type: zero_body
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
            'command_op::part_enable': enable
            'command_op::power_on_behaviour': setting
            'command_op::dreamview_module': music_group_command
            'command_op::delete_preset': delete_preset
            'command_op::reorder_presets': reorder_presets
        valid:
          expr: 'opcode != command_op::part_enable or (_.as<enable>.part >= 1 and _.as<enable>.part <= 3)'
  multi:
    seq:
      - id: sub
        type: u1
        enum: subcommand
        valid:
          in-enum: true
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            'subcommand::whole_static': colour
            'subcommand::source': command
            'subcommand::music': music_selector
            'subcommand::scene': scene_with_music
            'subcommand::diy': fade_selector
  fade_selector:
    seq:
      - id: code
        type: u2le
        valid:
          min: 1
          max: 240
      - id: padding
        type: zero_body
  music_selector:
    seq:
      - id: mode
        type: u1
        enum: side_mode
        valid:
          in-enum: true
      - id: sensitivity
        type: u1
      - id: padding
        type: zero_body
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
            - standard_queries::domain::segments
            - standard_queries::domain::source_parts
            - standard_queries::domain::power_on_behaviour
            - standard_queries::domain::dreamview_module
            - standard_queries::domain::preset_count
            - standard_queries::domain::preset_colours
            - standard_queries::domain::preset_scenes
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_queries::domain::segments': segment_query_body(3)
            'standard_queries::domain::dreamview_module': music_group_query
            'standard_queries::domain::preset_colours': preset_page_query
            'standard_queries::domain::preset_scenes': preset_page_query
            _: zero_body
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
  command:
    seq:
      - id: source
        type: u1
        enum: light
        valid:
          in-enum: true
      - id: operation
        type: u1
        enum: source_setting
        if: source != light::sections
        valid:
          expr: _ == source_setting::colour or _ == source_setting::brightness or (_ == source_setting::ripple
            and source == light::top)
      - id: layout
        doc: Sections are named a group at a time.
        type: u1
        enum: section_layout
        if: source == light::sections
        valid:
          in-enum: true
      - id: group
        type: u1
        if: source == light::sections and layout == section_layout::groups
        valid:
          min: 1
      - id: colours
        doc: Four consecutive sections, the side's then the top; places past the last hold zeros.
        type: shared_values::rgb
        repeat: expr
        repeat-expr: 4
        if: source == light::sections and layout == section_layout::groups
      - id: levels
        doc: Every section's level, the side's then the top's.
        type: u1
        repeat: expr
        repeat-expr: 9
        if: source == light::sections and layout == section_layout::levels
      - id: rgb
        type: shared_values::rgb
        if: source != light::sections and source != light::white and operation == source_setting::colour
      - id: kelvin
        type: u2be
        if: source != light::sections and operation == source_setting::colour
      - id: level
        type: u1
        if: source != light::sections and operation != source_setting::colour
        valid:
          expr: 'operation == source_setting::ripple ? _ <= 100 : source != light::white or (_ >= 1 and _ <= 100)'
      - id: mask
        type: u2le
        if: source == light::side
        valid:
          min: 1
          max: positions::side.to_i
      - id: padding
        size: len_padding
    instances:
      len_padding:
        value: 'source == light::sections ? (layout == section_layout::groups ? 1 : 5) : 14 - (operation == source_setting::colour ? (source == light::white
          ? 2 : 5) : 1) - (source == light::side ? 2 : 0)'
  zero_body:
    seq:
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
  scene_with_music:
    seq:
      - id: code
        type: u2le
      - id: music_code
        doc: Zero when scene audio is disabled.
        type: u2le
      - id: unknown_tail
        size-eos: true
  enable:
    seq:
      - id: part
        type: u1
      - id: enabled
        type: u1
        valid:
          any-of: [0, 1]
      - id: unknown_tail
        size-eos: true
  setting:
    seq:
      - id: selector
        type: u1
        enum: power_on::request
        valid: power_on::request::state
      - id: state
        type: u1
        enum: power_on::power_on_state
        valid:
          in-enum: true
      - id: unknown_tail
        size: 15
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
  side_pair:
    seq:
      - id: mode
        type: u1
        enum: side_mode
        valid: side_mode::combined
      - id: top
        type: side_part
      - id: side
        type: side_part
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  side_part:
    seq:
      - id: mode
        type: u1
        enum: side_mode
        valid:
          in-enum: true
      - id: len_body
        type: u1
      - id: body
        type: side_palette(mode, true)
        size: len_body
  side_palette:
    params:
      - id: mode
        type: u1
        enum: side_mode
      - id: paired
        type: bool
    seq:
      - id: num_palette
        type: u1
        valid:
          expr: mode != side_mode::combined and _ >= 1 and _ <= 8
      - id: palette
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_palette
      - id: tail
        type:
          switch-on: mode
          cases:
            'side_mode::stippling': empty
            'side_mode::bloom': style
            'side_mode::shiny': style
            'side_mode::rhythm': side_rhythm
            'side_mode::flowing_light': empty
            'side_mode::whirlwind': empty
            'side_mode::none': empty
            'side_mode::luminous': empty
            'side_mode::hopping': hopping_range
      - id: padding
        type: u1
        valid:
          expr: not paired and _ == 0
        repeat: eos
  empty:
    seq: []
  style:
    seq:
      - id: style
        type: u1
        enum: music_style
        valid:
          in-enum: true
  side_rhythm:
    seq:
      - id: gradient
        type: u1
  hopping_range:
    seq:
      - id: base_colour
        type: shared_values::rgb
      - id: relative_brightness
        type: u1
      - id: speed
        type: u1
      - id: length_min
        type: u1
      - id: length_max
        type: u1
      - id: count_min
        type: u1
      - id: count_max
        type: u1
  side:
    seq:
      - id: mode
        type: u1
        enum: side_mode
        valid:
          in-enum: true
      - id: body
        type: side_palette(mode, false)
  ripple_upload:
    seq:
      - id: len_side
        type: u2be
      - id: side
        type: layered_effect
        size: len_side
      - id: len_top
        type: u2be
      - id: top
        type: ripple_section
        size: len_top
      - id: padding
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
  ripple_section:
    seq:
      - id: num_records
        type: u1
      - id: records
        type: ripple_record
        repeat: expr
        repeat-expr: num_records
      - id: suffix
        size-eos: true
  ripple_record:
    seq:
      - id: len_body
        type: u1
      - id: body
        type: ripple_parameters
        size: len_body
  ripple_parameters:
    seq:
      - id: effect
        type: u1
      - id: duration
        type: u2be
      - id: movement_speed
        type: u1
      - id: movement
        type: u1
      - id: colour_mode
        type: u1
      - id: colour_speed
        type: u1
      - id: suffix
        size-eos: true
  source_fade_body:
    seq:
      - id: layout
        type: u1
      - id: body
        type:
          switch-on: layout
          cases:
            1: basic(layout)
            2: basic(layout)
            3: basic(layout)
            4: basic(layout)
            5: basic(layout)
            6: basic(layout)
            7: basic(layout)
            8: basic(layout)
            9: basic(layout)
            10: basic(layout)
            13: advanced
            _: sections
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  basic:
    params:
      - id: layout
        type: u1
    seq:
      - id: direction
        type: u1
        valid:
          expr: 'layout == 9 ? _ == 1 or _ == 2 : _ == 0'
      - id: speed
        type: u1
        valid:
          min: 1
          max: 100
      - id: num_background
        contents: [1]
        if: layout == 8
      - id: background
        type: shared_values::rgb
        if: layout == 8
      - id: num_colours
        type: u1
        valid:
          expr: '_ >= (layout == 5 or layout == 8 ? 1 : 2) and _ <= 8'
      - id: colours
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_colours
  advanced:
    seq:
      - id: top_family
        type: u1
        enum: advanced_top
        valid:
          in-enum: true
      - id: len_top
        type: u1
        valid:
          expr: '(top_family == advanced_top::none) == (_ == 0)'
      - id: top
        type: advanced_top_effect(top_family)
        size: len_top
        if: top_family != advanced_top::none
      - id: side_family
        type: u1
        valid:
          expr: _ <= 10 and (_ != 0 or top_family != advanced_top::none)
      - id: len_side
        type: u1
        valid:
          expr: '(side_family == 0) == (_ == 0)'
      - id: side
        type: basic(side_family)
        size: len_side
        if: side_family != 0
  advanced_top_effect:
    params:
      - id: family
        type: u1
        enum: advanced_top
    seq:
      - id: style
        contents: [0]
      - id: speed
        type: u1
        valid:
          min: 1
          max: 100
      - id: num_colours
        type: u1
        valid:
          expr: '_ >= (family == advanced_top::fade or family == advanced_top::rainbow ? 2 : 1) and _ <= 8'
      - id: colours
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_colours
      - id: direction
        type: u1
        valid:
          min: 1
          max: 3
      - id: flow_speed
        type: u1
        valid:
          max: 100
  sections:
    seq:
      - id: length_high
        contents: [0]
      - id: len_top
        type: u1
      - id: top
        type: ripple
        size: len_top
        valid:
          expr: >-
            len_top == (_.enabled == 0 ? 3 : _.family == top_family::none ? 4
            : 6 + (_.family == top_family::breathe or _.family == top_family::twinkle ? 2 : 0) + _.effect.num_colours * 3)
      - id: len_side
        type: u1
        valid:
          expr: _parent.layout == len_top + _ + 4
      - id: side
        type: side_zone
        size: len_side
        valid:
          expr: _.family != side_family::dark or (top.enabled == 1 and top.family != top_family::none)
      - id: bottom_disabled
        contents: [1, 1]
  ripple:
    seq:
      - id: flow_speed
        type: u1
        valid:
          max: 100
      - id: direction
        type: u1
        valid:
          min: 1
          max: 3
      - id: enabled
        type: u1
        valid:
          any-of: [0, 1]
      - id: family
        type: u1
        enum: top_family
        if: enabled == 1
      - id: effect
        type: top_effect
        if: enabled == 1 and family != top_family::none
  top_effect:
    seq:
      - id: speed
        type: u1
        valid:
          min: 1
          max: 100
      - id: low
        type: u1
        valid:
          max: 100
        if: _parent.family == top_family::breathe or _parent.family == top_family::twinkle
      - id: high
        type: u1
        valid:
          min: low
          max: 100
        if: _parent.family == top_family::breathe or _parent.family == top_family::twinkle
      - id: num_colours
        type: u1
        valid:
          expr: '_ >= (_parent.family == top_family::jump ? 1 : 2) and _ <= 8'
      - id: colours
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_colours
  side_zone:
    seq:
      - id: family
        type: u1
        enum: side_family
      - id: effect
        type: side_effect
        if: family != side_family::dark
  side_effect:
    seq:
      - id: speed
        type: u1
        valid:
          min: 1
          max: 100
      - id: low
        type: u1
        valid:
          max: 100
        if: _parent.family == side_family::breathe or _parent.family == side_family::twinkle
      - id: high
        type: u1
        valid:
          min: low
          max: 100
        if: _parent.family == side_family::breathe or _parent.family == side_family::twinkle
      - id: setting
        type: u1
        if: >-
          _parent.family == side_family::flow or _parent.family == side_family::cover
          or _parent.family == side_family::diffuse or _parent.family == side_family::meteor
      - id: background
        type: shared_values::rgb
        if: _parent.family == side_family::gleam
      - id: background_flag
        type: u1
        valid: 0
        if: _parent.family == side_family::gleam
      - id: num_colours
        type: u1
        valid:
          expr: _ >= 2 and _ <= 8
      - id: colours
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_colours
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
          any-of: [framing::prefix::command, framing::prefix::query, framing::prefix::report, framing::prefix::byte_index_upload, framing::prefix::bulk]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            'framing::prefix::query': status_reply(segment_count, segment_group_size)
            'framing::prefix::report': report
            'framing::prefix::byte_index_upload': upload_ack
            'framing::prefix::bulk': bulk_status_frame_reply
            _: ack_reply(header.to_i)
      - id: checksum
        type: u1
  upload_ack:
    seq:
      - id: opcode
        type: u1
        valid:
          any-of: [0x0b, 0x41, 0x58, 0x5a]
      - id: prefix
        type: u1
        if: opcode == 0x41
      - id: status
        type: u1
    instances:
      is_success:
        value: status == 0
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
            - standard_status::domain::segments
            - standard_status::domain::source_parts
            - standard_status::domain::power_on_behaviour
            - standard_status::domain::dreamview_module
            - standard_status::domain::preset_count
            - standard_status::domain::preset_colours
            - standard_status::domain::preset_scenes
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::power': power_reply
            'standard_status::domain::brightness': brightness_reply
            'standard_status::domain::colour_mode': colour_mode
            'standard_status::domain::segments': segment_page_reply(segment_count, segment_group_size)
            'standard_status::domain::source_parts': detail
            'standard_status::domain::power_on_behaviour': power_on_reply
            'standard_status::domain::dreamview_module': music_group_reply
            'standard_status::domain::preset_count': preset_count_reply
            'standard_status::domain::preset_colours': preset_colours_reply
            'standard_status::domain::preset_scenes': preset_scenes_reply
  colour_mode:
    seq:
      - id: selector
        type: u1
        enum: read_mode
        valid:
          in-enum: true
      - id: mode_body
        size-eos: true
        type:
          switch-on: selector
          cases:
            'read_mode::music': standard_status::short_music_reply(99)
            'read_mode::scene': scene_reply
            'read_mode::diy': diy_reply
            'read_mode::whole': named_mode_reply
            'read_mode::static': source_mode_reply
    instances:
      mode:
        value: 'selector == read_mode::whole ? read_mode::static : selector'
  source_mode_reply:
    seq:
      - id: appearance
        type: appearance
        if: _io.size >= 6
      - id: unknown_tail
        size-eos: true
  named_mode_reply:
    doc: The colours of each light source arrive in their own reply.
    seq:
      - id: unknown_tail
        size-eos: true
  report:
    seq:
      - id: report
        type: u1
        enum: lamp_reports::report
        valid:
          any-of:
            - lamp_reports::report::brightness
            - lamp_reports::report::detail
            - lamp_reports::report::dreamview
      - id: body
        size: 17
        type:
          switch-on: report
          cases:
            'lamp_reports::report::brightness': lamp_reports_brightness_reply
            'lamp_reports::report::detail': source_report
            'lamp_reports::report::dreamview': music_group_report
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
  power_on_reply:
    seq:
      - id: unknown_prefix
        type: u1
      - id: state
        type: u1
        enum: power_on::power_on_state
      - id: unknown_tail
        size-eos: true
  lamp_reports_brightness_reply:
    seq:
      - id: value
        doc: As the model's brightness reply carries it.
        type: u1
      - id: unknown_tail
        size-eos: true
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
    meta:
      endian: le
    seq:
      - id: frame_count
        type: u2
      - id: final_size
        type: u1
      - id: command
        contents: [0x03]
      - id: discriminator
        contents: [0x00]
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
        if: protocol == framing::prefix::command.to_i and opcode == command_op::dreamview_module.to_i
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
  bulk_status_power_reply:
    seq:
      - id: is_on
        type: u1
      - id: unknown_tail
        size-eos: true
  bulk_status_brightness_reply:
    seq:
      - id: percent
        type: u1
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
    meta:
      endian: le
    seq:
      - id: device_id
        size: 8
      - id: firmware
        type: version_triplet_reply
      - id: hardware
        type: version_triplet_reply
      - id: dsp
        type: u2
  version_triplet_reply:
    seq:
      - id: major
        type: s1
      - id: minor
        type: s1
      - id: patch
        type: s1
  wifi_info_reply:
    seq:
      - id: mac
        size: 6
      - id: firmware
        type: version_triplet_reply
      - id: hardware
        type: version_triplet_reply
  source_write:
    seq:
      - id: header
        contents: [0x33, 0x05, 0x2c]
      - id: body
        type: command
        size: 16
      - id: checksum
        type: u1
  flags:
    seq:
      - id: is_on
        type: b1
      - id: part_1
        type: b1
      - id: part_2
        type: b1
      - id: part_3
        type: b1
      - id: unknown
        type: b4
  source_report:
    seq:
      - id: prefix
        type: u1
      - id: switches
        type: flags
  detail:
    seq:
      - id: switches
        type: flags
      - id: appearance
        type: appearance
  appearance:
    seq:
      - id: top_kelvin
        type: u2be
      - id: ripple_speed
        type: u1
      - id: bottom_kelvin
        type: u2be
      - id: bottom_level
        type: u1
enums:
  advanced_top:
    0: none
    1: fade
    2: breathe
    4: rainbow
    11: twinkle
    12: jump
  top_family:
    1: none
    2: fade
    3: breathe
    4: rainbow
    5: twinkle
    6: jump
  side_family:
    1: dark
    2: fade
    3: breathe
    4: rainbow
    5: twinkle
    6: graffiti
    7: flow
    8: alternate
    9: gleam
    10: cover
    11: colourful
    12: diffuse
    13: meteor
  light:
    1: top
    2: side
    3: white
    5: sections
  section_layout:
    2: levels
    3: groups
  source_setting:
    1: colour
    2: brightness
    3: ripple
  positions:
    0xff: side
    0x100: top
  music_style:
    0: dynamic
    1: soft
  side_mode:
    0x00: none
    0x30: bloom
    0x31: shiny
    0x33: hopping
    0x50: whirlwind
    0x51: luminous
    0x53: flowing_light
    0x72: rhythm
    0x82: combined
    0x83: stippling
  subcommand:
    0x04: scene
    0x0a: diy
    0x0d: whole_static
    0x13: music
    0x2c: source
  command_op:
    0x01: power
    0x04: brightness
    0x05: multi
    0x30: part_enable
    0x41: power_on_behaviour
    0x60: dreamview_module
    0x77: delete_preset
    0x78: reorder_presets
  read_mode:
    0x04: scene
    0x0a: diy
    0x0d: whole
    0x13: music
    0x2c: static
