meta:
  id: h60a4
  title: Govee H60A4 BLE protocol
  endian: le
  imports:
    - ../../protocol/blocks/framing
    - ../../protocol/blocks/shared_values
    - ../../protocol/blocks/standard_commands
    - ../../protocol/blocks/lamp_reports
    - ../../protocol/blocks/bulk_status
    - ../../protocol/blocks/power_on
    - ../../protocol/blocks/upload
    - ../../protocol/blocks/effect_bodies
doc: A ceiling light with a white and RGB light surface, 11 logical colour sections and built-in scenes.
types:
  write:
    seq:
      - id: header
        type: u1
        enum: framing::prefix
        valid:
          any-of: [framing::prefix::command, framing::prefix::bulk, framing::prefix::byte_index_upload]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            'framing::prefix::command': command_write
            'framing::prefix::bulk': query_body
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
          any-of: [framing::prefix::command, framing::prefix::bulk, framing::prefix::byte_index_upload, framing::prefix::report]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            'framing::prefix::bulk': bulk_status_frame_reply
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
          any-of: [standard_commands::command_op::power, standard_commands::command_op::brightness, standard_commands::command_op::multi]
      - id: body
        size: 17
        type:
          switch-on: opcode
          cases:
            'standard_commands::command_op::power': power_cmd
            'standard_commands::command_op::brightness': brightness_cmd
            'standard_commands::command_op::multi': multi
  multi:
    seq:
      - id: sub
        type: u1
        enum: standard_commands::multi_sub
        valid:
          any-of: [standard_commands::multi_sub::scene, standard_commands::multi_sub::static]
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            'standard_commands::multi_sub::scene': scene_with_music
            'standard_commands::multi_sub::static': static_cmd
  upload_body:
    seq:
      - id: header
        type: upload::header
      - id: subtype
        type: u1
        enum: effect_bodies::upload_subtype
        valid: effect_bodies::upload_subtype::layered_effect
      - id: body
        type: layered_effect
        size-eos: true
  bulk_payload:
    params:
      - id: segment_count
        type: u1
      - id: group_size
        type: u1
    seq:
      - id: records
        type: bulk_status_record_reply(segment_count, group_size)
        repeat: eos
  query_body:
    doc: Combined state, device information and section pages.
    seq:
      - id: command
        contents: [0x03]
      - id: num_domains
        type: u1
        valid: 3
      - id: domains
        type: u1
        enum: bulk_status::domain
        repeat: expr
        repeat-expr: num_domains
        valid:
          expr: '(_index == 0 and _ == bulk_status::domain::power_on_behaviour) or (_index == 1 and _ == bulk_status::domain::parts) or (_index == 2 and _ == bulk_status::domain::segments)'
      - id: padding
        type: u1
        valid: 0
        repeat: eos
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
    doc: Eleven logical colour sections; least-significant bit selects section one.
    seq:
      - id: bits
        size: 2
        valid:
          expr: '_[1] <= 7 and (_[0] > 0 or _[1] > 0)'
      - id: padding
        type: u1
        valid: 0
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
        doc: The H60A4 scene selector carries no audio request.
        type: u2le
        valid: 0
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
      - id: body
        size-eos: true
        type:
          switch-on: report
          cases:
            'lamp_reports::report::brightness': brightness_reply
            'lamp_reports::report::detail': detail_reply
  brightness_reply:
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
  bulk_status_record_reply:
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
            'bulk_status::domain::device_info': device_info_reply
            'bulk_status::domain::power': bulk_status_power_reply
            'bulk_status::domain::brightness': bulk_status_brightness_reply
            'bulk_status::domain::colour_mode': mode_reply
            'bulk_status::domain::parts': parts_reply
            'bulk_status::domain::power_on_behaviour': power_on_reply
            'bulk_status::domain::gradual': flag_reply
            'bulk_status::domain::segments': segments_reply(segment_count, group_size)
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
  mode_reply:
    seq:
      - id: mode
        type: u1
        enum: bulk_status::mode
      - id: mode_body
        size-eos: true
        type:
          switch-on: mode
          cases:
            'bulk_status::mode::scene': scene_reply
            'bulk_status::mode::static': static_reply
  scene_reply:
    seq:
      - id: scene_id
        type: u2le
      - id: unknown_tail
        size-eos: true
  static_reply:
    seq:
      - id: temperature_selected
        type: u1
      - id: temperature
        type: s2be
      - id: unknown_tail
        size-eos: true
    instances:
      kelvin:
        value: 'temperature_selected == 1 and temperature > 0 ? temperature : 0'
  parts_reply:
    seq:
      - id: parts
        type: part_status_reply
        repeat: eos
  power_on_reply:
    seq:
      - id: unknown_prefix
        type: u1
      - id: state
        type: u1
        enum: power_on::power_on_state
      - id: unknown_tail
        size-eos: true
  flag_reply:
    seq:
      - id: value
        type: u1
      - id: unknown_tail
        size-eos: true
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
  layered_effect:
    instances:
      header_size:
        value: sizeof<u1>
    doc: >
      Layer-record container used by type-2 H60A4 catalogue scenes.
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
