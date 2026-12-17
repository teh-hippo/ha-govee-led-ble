meta:
  id: h6020
  title: Govee H6020 BLE protocol
  endian: le
  imports:
    - ../../protocol/blocks/framing
    - ../../protocol/blocks/bulk_status
    - ../../protocol/blocks/standard_commands
    - ../../protocol/blocks/standard_queries
    - ../../protocol/blocks/standard_status
    - ../../protocol/blocks/lamp_reports
    - ../../protocol/blocks/segment_page
    - ../../protocol/blocks/command_ack
    - ../../protocol/blocks/upload
    - ../../protocol/blocks/upload16
    - ../../protocol/blocks/effect_bodies
    - ../../protocol/blocks/selectors
    - ../../protocol/blocks/shared_values
doc: A colour-changing table lamp with a built-in JBL speaker.
enums:
  drawing_target:
    1: all
    2: lamp
    3: base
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
            'framing::prefix::bulk': bulk_status::touch_key_query_body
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
            'framing::prefix::report': lamp_reports
            'framing::prefix::bulk': bulk_status::frame_body
            _: command_ack::ack(header.to_i)
      - id: checksum
        type: u1
  device_record:
    enums:
      field:
        0x42: touch_key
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
            'field::touch_key': bulk_status::touch_key_body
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
        enum: standard_commands::command_op
        valid:
          any-of:
            - standard_commands::command_op::power
            - standard_commands::command_op::brightness
            - standard_commands::command_op::multi
            - standard_commands::command_op::gradual
            - standard_commands::command_op::strip_direction
      - id: body
        size: 17
        type:
          switch-on: opcode
          cases:
            'standard_commands::command_op::power': standard_commands::power_cmd
            'standard_commands::command_op::brightness': standard_commands::brightness_cmd
            'standard_commands::command_op::multi': multi
            'standard_commands::command_op::gradual': standard_commands::flag_cmd
            'standard_commands::command_op::strip_direction': standard_commands::touch_key_cmd
  multi:
    seq:
      - id: sub
        type: u1
        enum: standard_commands::multi_sub
        valid:
          any-of:
            - standard_commands::multi_sub::scene
            - standard_commands::multi_sub::diy
            - standard_commands::multi_sub::static
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            'standard_commands::multi_sub::static': standard_commands::static_cmd
            'standard_commands::multi_sub::scene': selectors::scene_with_music
            'standard_commands::multi_sub::diy': selectors::diy_selector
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
            - standard_queries::domain::gradual
            - standard_queries::domain::segments
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_queries::domain::power': standard_queries::zero_body
            'standard_queries::domain::brightness': standard_queries::zero_body
            'standard_queries::domain::colour_mode': standard_queries::colour_mode_query_body
            'standard_queries::domain::firmware': standard_queries::zero_body
            'standard_queries::domain::hardware': standard_queries::hardware_query_body
            'standard_queries::domain::gradual': standard_queries::zero_body
            'standard_queries::domain::segments': standard_queries::segment_query_body(2)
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
            - standard_status::colour_mode::static
      - id: mode_body
        size: 16
        type:
          switch-on: mode
          cases:
            'standard_status::colour_mode::scene': standard_status::scene_mode
            'standard_status::colour_mode::diy': standard_status::diy_mode
            'standard_status::colour_mode::music': music_mode_body
            'standard_status::colour_mode::static': standard_status::static_mode
  music_mode_body:
    seq:
      - id: mode_id
        type: u1
      - id: sensitivity
        type: u1
      - id: unknown_tail
        size-eos: true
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
            - standard_status::domain::gradual
            - standard_status::domain::segments
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::power': standard_status::power_body
            'standard_status::domain::brightness': standard_status::brightness_body
            'standard_status::domain::colour_mode': colour_mode_body
            'standard_status::domain::firmware': standard_status::version_body
            'standard_status::domain::hardware': standard_status::hardware_version_body
            'standard_status::domain::gradual': standard_status::flag_body
            'standard_status::domain::segments': segment_page(segment_count, segment_group_size, false)
  upload_body:
    seq:
      - id: header
        type: upload::header
      - id: subtype
        type: u1
        enum: effect_bodies::upload_subtype
        valid: effect_bodies::upload_subtype::native_layers
      - id: len_effect
        type: u2
      - id: effect
        size: len_effect
        type: scene_effect_payload
      - id: padding
        type: u1
        valid: 0
        repeat: eos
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
        type: layer_group(shared_values::raster_capacity::middle.to_i)
      - id: bottom
        type: layer_group(outer_capacity)
      - id: remainder
        size-eos: true
        valid:
          expr: _.size == 0
    instances:
      outer_capacity:
        value: 'group_mode == shared_values::drawing_mode::mixed ? shared_values::raster_capacity::outer.to_i : 0'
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
