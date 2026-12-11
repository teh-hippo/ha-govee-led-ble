meta:
  id: h60a6
  title: Govee H60A6 BLE protocol
  endian: le
  imports:
    - ../../protocol/blocks/standard_commands
    - ../../protocol/blocks/standard_queries
    - ../../protocol/blocks/standard_status
    - ../../protocol/blocks/lamp_reports
    - ../../protocol/blocks/segment_page
    - ../../protocol/blocks/command_ack
    - ../../protocol/blocks/parts
    - ../../protocol/blocks/bulk_status
    - ../../protocol/blocks/power_on
    - ../../protocol/blocks/upload
    - ../../protocol/blocks/upload16
    - ../../protocol/blocks/native_layers
    - ../../protocol/blocks/point_layers
    - ../../protocol/blocks/effect_bodies
    - ../../protocol/blocks/whole_colour
    - ../../protocol/blocks/selectors
doc: |
  Everything H60A6 sends and receives. Commands, AA status frames and A3 uploads
  are 20 bytes; A4 point-group uploads use 16-bit indices and allow a short final
  frame (`4..20` bytes). Every frame ends with the XOR of its preceding bytes.
  Segmented status pages carry up to four records (`0xa5`); combined status
  queries and replies travel under `0xac`.
types:
  write:
    seq:
      - id: header
        type: u1
        valid:
          any-of: [0x33, 0xaa, 0xac, 0xa3, 0xa4]
      - id: body
        size: _io.size - 2
        type:
          switch-on: header
          cases:
            0xac: bulk_status::query_body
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
          any-of: [0xaa, 0x33, 0xee, 0xac, 0xa3, 0xa4]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            0xac: bulk_status::frame_body
            0xaa: status_reply(segment_count, segment_group_size)
            0xee: lamp_reports
            _: command_ack::ack(header)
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
            'command_op::power': standard_commands::power_cmd
            'command_op::brightness': standard_commands::brightness_cmd
            'command_op::multi': multi
            'command_op::part_enable': parts::enable
            'command_op::power_on_behaviour': power_on::setting
  multi:
    seq:
      - id: sub
        type: u1
        enum: standard_commands::multi_sub
        valid:
          any-of:
            - standard_commands::multi_sub::scene
            - standard_commands::multi_sub::diy
            - standard_commands::multi_sub::whole_static
            - standard_commands::multi_sub::static
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            'standard_commands::multi_sub::static': standard_commands::static_cmd
            'standard_commands::multi_sub::whole_static': whole_colour::colour
            'standard_commands::multi_sub::scene': selectors::scene_activate
            'standard_commands::multi_sub::diy': selectors::diy_selector
  status_query:
    seq:
      - id: domain
        type: u1
        enum: standard_queries::domain
        valid:
          any-of:
            - standard_queries::domain::power
            - standard_queries::domain::firmware
            - standard_queries::domain::hardware
            - standard_queries::domain::segments
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_queries::domain::power': standard_queries::zero_body
            'standard_queries::domain::firmware': standard_queries::zero_body
            'standard_queries::domain::hardware': standard_queries::hardware_query_body
            'standard_queries::domain::segments': standard_queries::segment_query_body(4)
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
            - standard_status::domain::firmware
            - standard_status::domain::hardware
            - standard_status::domain::segments
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::power': standard_status::power_body
            'standard_status::domain::firmware': standard_status::version_body
            'standard_status::domain::hardware': standard_status::hardware_version_body
            'standard_status::domain::segments': segment_page(segment_count, segment_group_size, false)
  bulk_payload:
    params:
      - id: segment_count
        type: u1
      - id: group_size
        type: u1
    seq:
      - id: records
        type: bulk_status::record(segment_count, group_size)
        repeat: eos
  upload_body:
    seq:
      - id: header
        type: upload::header
      - id: subtype
        type: u1
        enum: effect_bodies::upload_subtype
        valid: effect_bodies::upload_subtype::native_layers
      - id: body
        type: native_layers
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
      - id: body
        type: point_layers
enums:
  command_op:
    0x41: power_on_behaviour
    0x01: power
    0x04: brightness
    0x05: multi
    0x30: part_enable
