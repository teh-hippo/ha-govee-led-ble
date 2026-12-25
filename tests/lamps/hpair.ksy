meta:
  id: hpair
  title: Test-only paired light protocol
  endian: be
  imports:
    - /protocol/blocks/effect_bodies
    - /protocol/blocks/framing
    - /protocol/blocks/shared_values
    - /protocol/blocks/paired_music
    - /protocol/blocks/standard_status
    - /protocol/blocks/standard_commands
    - /protocol/blocks/standard_queries
    - /protocol/blocks/segment_page
types:
  upload_body:
    doc: No upload can reach this type; write accepts no upload frames.
    seq: []
  write:
    seq:
      - id: header
        type: u1
        valid:
          any-of: [0x33, 0xaa]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            0x33: command
            0xaa: query
      - id: checksum
        type: u1
  command:
    seq:
      - id: opcode
        type: u1
        enum: standard_commands::command_op
        valid:
          any-of:
            - standard_commands::command_op::multi
            - standard_commands::command_op::power
      - id: body
        size: 17
        type:
          switch-on: opcode
          cases:
            'standard_commands::command_op::multi': multi
            'standard_commands::command_op::power': standard_commands::power_cmd
  multi:
    seq:
      - id: sub
        type: u1
        valid:
          any-of: [0x0d, 0x13]
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            0x0d: colour_write
            0x13: paired_music::music_write
  colour_write:
    seq:
      - id: mask
        type: u1
      - id: rgb
        type: shared_values::rgb
      - id: kelvin
        type: u2
      - id: padding
        size: 10
  query:
    seq:
      - id: domain
        type: u1
        enum: standard_queries::domain
        valid: standard_queries::domain::colour_mode
      - id: body
        type: standard_queries::colour_mode_query_body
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
          any-of: [0x33, 0xaa]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            0x33: ack_reply(header)
            0xaa: reply(segment_count, segment_group_size)
      - id: checksum
        type: u1
  reply:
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
            - standard_status::domain::colour_mode
            - standard_status::domain::segments
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::colour_mode': mode
            'standard_status::domain::segments': segment_page_reply(segment_count, segment_group_size)
  mode:
    seq:
      - id: mode
        type: u1
        enum: standard_status::colour_mode
      - id: mode_body
        size: 16
        type:
          switch-on: mode
          cases:
            'standard_status::colour_mode::whole_static': ambiguous_reply
            'standard_status::colour_mode::static': segmented_reply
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
  ambiguous_reply:
    seq:
      - id: data
        size: 16
    instances:
      legacy:
        pos: 0
        type: colour_reply
      modern:
        pos: 0
        type: segmented_reply
  colour_reply:
    seq:
      - id: sources
        type: source_colour_reply
        repeat: expr
        repeat-expr: 2
      - id: unknown_tail
        size-eos: true
  source_colour_reply:
    seq:
      - id: rgb
        type: shared_values::rgb
      - id: kelvin
        type: s2
  segmented_reply:
    seq:
      - id: unknown
        type: u1
      - id: left_kelvin
        type: s2
      - id: right_kelvin
        type: s2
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
