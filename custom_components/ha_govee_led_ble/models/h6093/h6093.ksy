meta:
  id: h6093
  title: Govee H6093 BLE protocol
  endian: le
  imports:
    - ../../protocol/blocks/framing
    - ../../protocol/blocks/standard_queries
    - ../../protocol/blocks/standard_status
    - ../../protocol/blocks/lamp_reports
    - ../../protocol/blocks/selectors
    - ../../protocol/blocks/whole_colour
    - ../../protocol/blocks/command_ack
    - ../../protocol/blocks/upload
    - ../../protocol/blocks/projector
doc: A projector that casts stars and moving colours onto walls and ceilings.
enums:
  mode:
    0x04: scene
    0x0a: diy
    0x0c: appearance
    0x0d: whole_static
  domain:
    0x34: power
    0x04: brightness
    0x05: colour_mode
    0x06: firmware
    0x07: hardware
types:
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
            'framing::prefix::bulk': projector::appearance_request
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
          any-of: [framing::prefix::query, framing::prefix::command, framing::prefix::byte_index_upload, framing::prefix::report, framing::prefix::bulk]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            'framing::prefix::query': status_reply
            'framing::prefix::report': report
            'framing::prefix::bulk': projector::appearance_reply
            'framing::prefix::command': command_ack::ack(header.to_i)
            'framing::prefix::byte_index_upload': upload_ack
      - id: checksum
        type: u1
  report:
    seq:
      - id: report
        type: u1
        enum: lamp_reports::report
        valid:
          any-of: [lamp_reports::report::brightness, lamp_reports::report::detail]
      - id: body
        size-eos: true
        type:
          switch-on: report
          cases:
            'lamp_reports::report::brightness': lamp_reports::brightness
            'lamp_reports::report::detail': projection_change
  projection_change:
    seq:
      - id: prefix
        type: u1
      - id: overall
        type: u1
      - id: projection
        type: u1
      - id: remainder
        size-eos: true
    instances:
      projection_on:
        value: (projection & 1) != 0
  command_write:
    seq:
      - id: opcode
        type: u1
        enum: projector::command_op
        valid:
          in-enum: true
      - id: body
        size: 17
        type:
          switch-on: opcode
          cases:
            'projector::command_op::projection': projector::setting
            'projector::command_op::playback': projector::playback
            'projector::command_op::volume': projector::volume
            'projector::command_op::brightness': brightness_cmd
            'projector::command_op::multi': multi
  brightness_cmd:
    seq:
      - id: percent
        type: u1
        valid:
          min: 1
          max: 100
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  multi:
    seq:
      - id: sub
        type: u1
        enum: mode
        valid:
          in-enum: true
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            'mode::scene': selectors::scene_with_music
            'mode::diy': selectors::diy_selector
            'mode::appearance': appearance_selector
            'mode::whole_static': whole_colour::colour
  appearance_selector:
    seq:
      - id: padding
        type: u1
        repeat: eos
        valid: 0
  status_query:
    seq:
      - id: domain
        type: u1
        enum: domain
        valid:
          any-of:
            - domain::power
            - domain::brightness
            - domain::colour_mode
            - domain::firmware
            - domain::hardware
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'domain::power': standard_queries::zero_body
            'domain::brightness': standard_queries::zero_body
            'domain::colour_mode': standard_queries::colour_mode_query_body
            'domain::firmware': standard_queries::zero_body
            'domain::hardware': standard_queries::hardware_query_body
  status_reply:
    seq:
      - id: domain
        type: u1
        enum: domain
        valid:
          any-of:
            - domain::power
            - domain::brightness
            - domain::colour_mode
            - domain::firmware
            - domain::hardware
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'domain::power': projector::status
            'domain::brightness': standard_status::brightness_body
            'domain::colour_mode': colour_mode
            'domain::firmware': standard_status::version_body
            'domain::hardware': standard_status::device_info_body
  colour_mode:
    seq:
      - id: mode
        type: u1
        enum: mode
      - id: mode_body
        size: 16
        type:
          switch-on: mode
          cases:
            'mode::scene': standard_status::scene_mode
            'mode::diy': standard_status::diy_mode
            'mode::whole_static': standard_status::whole_static_mode
  upload_body:
    seq:
      - id: header
        type: upload::header
      - id: subtype
        type: u1
        enum: projector::upload_kind
        valid:
          in-enum: true
      - id: body
        size-eos: true
  upload_ack:
    seq:
      - id: opcode
        type: u1
        enum: projector::upload_kind
        valid:
          in-enum: true
      - id: appearance_prefix
        type: u1
        if: opcode == projector::upload_kind::appearance
      - id: status
        type: u1
      - id: tail
        size-eos: true
    instances:
      is_success:
        value: status == 0
      template_success:
        value: tail[0] == 0
        if: opcode == projector::upload_kind::scene
