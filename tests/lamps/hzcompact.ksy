meta:
  id: hzcompact
  title: Test-only compact music lamp
  endian: le
  imports:
    - hrgbic
    - /protocol/blocks/effect_bodies
    - /protocol/blocks/framing
    - /protocol/blocks/standard_commands
    - /protocol/blocks/lamp_reports
    - /protocol/blocks/upload
types:
  write:
    seq:
      - id: header
        type: u1
        valid:
          any-of: [0x33, 0xaa, 0xa3]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            0x33: command
            0xaa: hrgbic::status_query
            0xa3: upload::frame_body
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
          any-of: [0xaa, 0x33, 0xa3, 0xee]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            0xaa: hrgbic::status_reply(segment_count, segment_group_size)
            0xee: lamp_reports_reply
            _: ack_reply(header)
      - id: checksum
        type: u1
  command:
    seq:
      - id: opcode
        type: u1
        enum: standard_commands::command_op
        valid:
          any-of:
            - standard_commands::command_op::power
            - standard_commands::command_op::brightness
            - standard_commands::command_op::multi
      - id: body
        size: 17
        type:
          switch-on: opcode
          cases:
            'standard_commands::command_op::power': standard_commands::power_cmd
            'standard_commands::command_op::brightness': standard_commands::brightness_cmd
            'standard_commands::command_op::multi': multi
  multi:
    seq:
      - id: sub
        type: u1
        enum: standard_commands::multi_sub
        valid:
          any-of:
            - standard_commands::multi_sub::music
            - standard_commands::multi_sub::static
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            'standard_commands::multi_sub::music': selector
            'standard_commands::multi_sub::static': standard_commands::static_cmd
  selector:
    seq:
      - id: mode
        type: u1
      - id: sensitivity
        type: u1
      - id: padding
        size-eos: true
  upload_body:
    seq:
      - id: header
        type: upload::header
      - id: subtype
        type: u1
        valid: 0x41
      - id: body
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
    instances:
      switches:
        value: body
        if: kind == lamp_reports::detail_kind::light_status
  light_status_reply:
    seq:
      - id: unknown_flags
        type: b7
      - id: is_on
        type: b1
      - id: parts
        type: part_status_reply
        repeat: eos
    instances:
      part_0:
        value: parts[0].enabled
      part_1:
        value: parts[1].enabled
      part_2:
        value: parts[2].enabled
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
