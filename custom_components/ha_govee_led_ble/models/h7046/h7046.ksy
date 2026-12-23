meta:
  id: h7046
  title: Govee H7046 BLE protocol
  endian: le
  imports:
    - ../../protocol/blocks/framing
    - ../../protocol/blocks/shared_values
    - ../../protocol/blocks/standard_commands
    - ../../protocol/blocks/standard_queries
    - ../../protocol/blocks/standard_status
    - ../../protocol/blocks/lamp_reports
    - ../../protocol/blocks/upload
    - ../../protocol/blocks/upload16
    - ../../protocol/blocks/effect_bodies
    - ../../protocol/blocks/power_on
    - ../../protocol/blocks/bulk_status
    - ../../protocol/blocks/chromatic_music
    - ../../protocol/blocks/chromatic_palette
doc: Outdoor Chromatic String Lights with two strings of ten bulbs, individually adjustable colours, tunable white and scenes.
enums:
  command_op:
    0x01: power
    0x04: brightness
    0x05: multi
    0x41: power_on_behaviour
types:
  bulk_payload:
    params:
      - id: segment_count
        type: u1
      - id: group_size
        type: u1
    seq:
      - id: records
        type: bulk_record(segment_count, group_size)
        repeat: eos
  bulk_record:
    params:
      - id: segment_count
        type: u1
      - id: group_size
        type: u1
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
            'bulk_status::domain::colour_mode': colour_mode(true)
            'bulk_status::domain::device_info': device_info_reply
            'bulk_status::domain::power_on_behaviour': power_on_reply
            'bulk_status::domain::segments': segments_reply(segment_count, group_size)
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
            'framing::prefix::command': command_write
            'framing::prefix::query': status_query
            'framing::prefix::byte_index_upload': upload::frame_body
            'framing::prefix::word_index_upload': upload16::frame_body
            'framing::prefix::bulk': combined_query
      - id: checksum
        type: u1
  combined_query:
    seq:
      - id: command
        contents: [0x03, 0x03]
      - id: domains
        contents: [0x41, 0x40, 0xa5]
      - id: padding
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
          any-of: [framing::prefix::command, framing::prefix::query, framing::prefix::report, framing::prefix::byte_index_upload, framing::prefix::word_index_upload, framing::prefix::bulk]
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
            'command_op::power_on_behaviour': setting
  multi:
    seq:
      - id: sub
        type: u1
        enum: standard_commands::multi_sub
        valid:
          any-of:
            - standard_commands::multi_sub::scene
            - standard_commands::multi_sub::diy
            - standard_commands::multi_sub::music
            - standard_commands::multi_sub::static
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            'standard_commands::multi_sub::scene': scene_with_music
            'standard_commands::multi_sub::diy': diy_selector
            'standard_commands::multi_sub::music': music_selector
            'standard_commands::multi_sub::static': static_cmd
  music_selector:
    seq:
      - id: mode_id
        type: u1
        enum: chromatic_music::mode_code
        valid:
          in-enum: true
      - id: sensitivity
        type: u1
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
            - standard_queries::domain::power_on_behaviour
            - standard_queries::domain::segments
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_queries::domain::power': zero_body
            'standard_queries::domain::brightness': zero_body
            'standard_queries::domain::colour_mode': colour_mode_query_body
            'standard_queries::domain::power_on_behaviour': zero_body
            'standard_queries::domain::segments': segment_query_body(20)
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
            - standard_status::domain::power_on_behaviour
            - standard_status::domain::segments
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::power': power_reply
            'standard_status::domain::brightness': brightness_reply
            'standard_status::domain::colour_mode': colour_mode(false)
            'standard_status::domain::power_on_behaviour': power_on_reply
            'standard_status::domain::segments': segment_page_reply(segment_count, segment_group_size)
  colour_mode:
    params:
      - id: combined
        type: bool
    seq:
      - id: mode
        type: u1
        enum: standard_status::colour_mode
      - id: mode_body
        size-eos: true
        type:
          switch-on: mode
          cases:
            'standard_status::colour_mode::static': static_reply(combined)
            'standard_status::colour_mode::music': music_reply
            'standard_status::colour_mode::scene': scene_reply
            'standard_status::colour_mode::diy': diy_reply
  static_reply:
    params:
      - id: combined
        type: bool
    seq:
      - id: sub
        type: u1
        if: not _io.eof
      - id: kelvin
        type: u2be
        if: not combined and _io.size >= 3
  music_reply:
    seq:
      - id: mode_id
        type: u1
      - id: sensitivity
        type: u1
        if: not _io.eof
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
            - effect_bodies::upload_subtype::layered_effect
            - effect_bodies::upload_subtype::native_layers
            - effect_bodies::upload_subtype::music_body
      - id: body
        size-eos: true
        type:
          switch-on: subtype
          cases:
            'effect_bodies::upload_subtype::layered_effect': layered_effect
            'effect_bodies::upload_subtype::native_layers': native_body
            'effect_bodies::upload_subtype::music_body': chromatic_music_body
  word_indexed_upload_body:
    seq:
      - id: header
        type: upload16::header
      - id: subtype
        type: u1
        enum: effect_bodies::upload_subtype
        valid: effect_bodies::upload_subtype::grouped_effect
      - id: body
        type: grouped_effect_body
  native_body:
    instances:
      kind:
        pos: 0
        type: u1
    seq:
      - id: effect
        type:
          switch-on: kind
          cases:
            0x5a: bulb_drawing_body
            _: chromatic_palette_body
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
  zero_body:
    seq:
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
  static_cmd:
    seq:
      - id: static_sub
        type: u1
        enum: standard_commands::static_sub
        valid:
          any-of:
            - standard_commands::static_sub::colour
            - standard_commands::static_sub::brightness
            - standard_commands::static_sub::gradient
      - id: static_body
        size: 15
        type:
          switch-on: static_sub
          cases:
            'standard_commands::static_sub::colour': static_colour
            'standard_commands::static_sub::brightness': static_brightness
            'standard_commands::static_sub::gradient': static_gradient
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
  static_gradient:
    doc: Three colours down each selected bulb, top first.
    seq:
      - id: colours
        type: shared_values::rgb
        repeat: expr
        repeat-expr: 3
      - id: mask
        type: segment_mask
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
  bulb_drawing_body:
    seq:
      - id: marker
        contents: [0x5a]
      - id: background
        type: shared_values::rgb
      - id: brightness
        type: u1
      - id: show_type
        type: u1
        enum: shared_values::drawing_mode
      - id: num_layers
        type: u1
        valid:
          min: 1
          max: 3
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
      - id: len_data
        type: u2
        valid:
          expr: length == len_data + 13
      - id: data
        type: colour_groups
        size: len_data
      - id: speed
        type: u1
      - id: brightness
        type: u1
      - id: action
        type: u1
        valid:
          max: 6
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
  chromatic_palette_body:
    seq:
      - id: family
        type: u1
        enum: chromatic_palette::effect
        valid:
          in-enum: true
      - id: speed
        type: u1
        valid:
          max: 100
      - id: style
        type: u1
        if: has_style
      - id: direction
        type: u1
        if: has_direction
      - id: enabled
        type: u1
        if: has_switch
        valid:
          max: 1
      - id: line_width
        type: u1
        if: family == chromatic_palette::effect::dyeing
        valid:
          min: 1
          max: 3
      - id: background
        type: shared_values::rgb
        if: has_background
      - id: density
        type: u1
        if: family == chromatic_palette::effect::star_flash
        valid:
          min: 1
          max: 3
      - id: num_colours
        type: u1
        valid:
          min: 1
          max: 8
      - id: colours
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_colours
    instances:
      has_style:
        value: not has_switch and family != chromatic_palette::effect::dyeing
      has_direction:
        value: >-
          family == chromatic_palette::effect::rainbow or family == chromatic_palette::effect::fire or family == chromatic_palette::effect::colour_wall
          or family == chromatic_palette::effect::separation or family == chromatic_palette::effect::flowing or family ==
          chromatic_palette::effect::twinkle or family == chromatic_palette::effect::dyeing
      has_switch:
        value: family == chromatic_palette::effect::separation or family == chromatic_palette::effect::flowing or family ==
          chromatic_palette::effect::twinkle or family == chromatic_palette::effect::mist
      has_background:
        value: family == chromatic_palette::effect::star_flash or family == chromatic_palette::effect::twinkle or family ==
          chromatic_palette::effect::mist
  chromatic_music_body:
    seq:
      - id: mode
        type: u1
        enum: chromatic_music::mode_code
        valid:
          in-enum: true
      - id: soft
        type: u1
        valid:
          max: 1
        if: mode == chromatic_music::mode_code::rhythm
      - id: num_palette
        type: u1
        valid:
          min: 'mode == chromatic_music::mode_code::hopping or mode == chromatic_music::mode_code::luminous ? 4 : (mode ==
            chromatic_music::mode_code::cover or mode == chromatic_music::mode_code::flowing_light or mode == chromatic_music::mode_code::smudge
            or mode == chromatic_music::mode_code::separation ? 2 : 1)'
          max: 8
      - id: palette
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_palette
      - id: tail
        type:
          switch-on: mode
          cases:
            'chromatic_music::mode_code::cover': colours
            'chromatic_music::mode_code::flowing_light': vertical
            'chromatic_music::mode_code::color_painting': painting
            'chromatic_music::mode_code::fire': colours
            'chromatic_music::mode_code::light_waves': waves
            'chromatic_music::mode_code::smudge': vertical
            'chromatic_music::mode_code::rhythm': empty
            'chromatic_music::mode_code::sway': colours
            'chromatic_music::mode_code::hopping': hopping
            'chromatic_music::mode_code::flow': flow
            'chromatic_music::mode_code::separation': separation
            'chromatic_music::mode_code::luminous': colours
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  colours:
    seq:
      - id: reserved
        contents: [0, 0, 0]
  vertical:
    seq:
      - id: direction
        type: u1
        enum: chromatic_music::direction
        valid:
          in-enum: true
      - id: speed
        contents: [0]
  painting:
    seq:
      - id: scatter
        type: u1
        valid:
          max: 1
  waves:
    seq:
      - id: sync
        type: u1
        valid:
          max: 1
  empty:
    seq: []
  hopping:
    seq:
      - id: background
        type: shared_values::rgb
      - id: brightness
        contents: [3, 0, 0]
  flow:
    seq:
      - id: direction
        type: u1
        valid:
          max: 1
      - id: groups
        type: u1
        valid:
          min: 1
          max: 3
      - id: lights_per_group
        contents: [5]
  separation:
    seq:
      - id: direction
        type: u1
        valid:
          min: 6
          max: 9
      - id: reserved
        contents: [0, 0]
  grouped_effect_body:
    seq:
      - id: reserved
        contents: [0]
      - id: num_groups
        type: u1
        valid:
          min: 1
      - id: mask_size
        type: u1
        valid: 2
        doc: Ten bulb positions.  Each one is the matching bulb on both strings.
      - id: groups
        type: group
        repeat: expr
        repeat-expr: num_groups
  group:
    seq:
      - id: mask
        size: _parent.mask_size
      - id: mode
        contents: [0x0a, 0, 0]
      - id: len_effect
        type: u2
        valid:
          min: 1
      - id: effect
        size: len_effect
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
  power_on_reply:
    seq:
      - id: unknown_prefix
        type: u1
      - id: state
        type: u1
        enum: power_on::power_on_state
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
      - id: lower_colours
        doc: The middle and bottom of the bulb.  A plain bulb repeats its one colour.
        type: shared_values::rgb
        repeat: expr
        repeat-expr: 2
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
  segments_reply:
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
        repeat-expr: 'group * group_size <= segment_count ? group_size : segment_count - (group - 1) * group_size'
      - id: unknown_tail
        size-eos: true
