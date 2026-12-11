meta:
  id: h6020
  title: Govee H6020 BLE protocol
  endian: le
  imports:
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
doc: |
  Everything H6020 sends and receives. Commands, AA status frames and A3 uploads
  are 20 bytes; A4 graffiti scene uploads use 16-bit indices and allow a short
  final frame (`4..20` bytes). Every frame ends with the XOR of its preceding
  bytes. Segmented status pages carry up to three records (`0xa5`) across six
  logical segments.
types:
  write:
    seq:
      - id: header
        type: u1
        valid:
          any-of: [0x33, 0xaa, 0xa3, 0xa4]
      - id: body
        size: _io.size - 2
        type:
          switch-on: header
          cases:
            0xa3: upload::frame_body
            0xa4: upload16::frame_body
            0x33: command_write
            0xaa: status_query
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
        valid:
          any-of: [0xaa, 0x33, 0xee, 0xa3, 0xa4]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            0xaa: status_reply(segment_count, segment_group_size)
            0xee: lamp_reports
            _: command_ack::ack(header)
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
            - standard_commands::command_op::gradual
      - id: body
        size: 17
        type:
          switch-on: opcode
          cases:
            'standard_commands::command_op::power': standard_commands::power_cmd
            'standard_commands::command_op::brightness': standard_commands::brightness_cmd
            'standard_commands::command_op::multi': multi
            'standard_commands::command_op::gradual': standard_commands::flag_cmd
  multi:
    seq:
      - id: sub
        type: u1
        enum: standard_commands::multi_sub
        valid:
          any-of:
            - standard_commands::multi_sub::scene
            - standard_commands::multi_sub::static
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            'standard_commands::multi_sub::static': standard_commands::static_cmd
            'standard_commands::multi_sub::scene': selectors::scene_activate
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
            'standard_status::colour_mode::diy': selectors::diy_selector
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
  a4_upload_body:
    seq:
      - id: header
        type: upload16::header
      - id: subtype
        type: u1
        enum: effect_bodies::upload_subtype
        valid: effect_bodies::upload_subtype::native_layers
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
      - id: top
        type: 'layer_group(group_mode == 0xff ? 5 : 0)'
      - id: middle
        type: layer_group(10)
      - id: bottom
        type: 'layer_group(group_mode == 0xff ? 5 : 0)'
      - id: remainder
        size-eos: true
        valid:
          expr: _.size == 0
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
      - id: len_image
        type: u2
        valid: _io.size - 11
      - id: image
        size: len_image
      - id: animation_prefix
        size: 3
      - id: ordinal
        type: u1
      - id: animation_suffix
        size: 4
