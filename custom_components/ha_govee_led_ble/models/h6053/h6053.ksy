meta:
  id: h6053
  title: Govee H6053 BLE protocol
  endian: le
  imports:
    - ../../protocol/blocks/framing
    - ../../protocol/blocks/shared_values
    - ../../protocol/blocks/standard_commands
    - ../../protocol/blocks/standard_queries
    - ../../protocol/blocks/standard_status
    - ../../protocol/blocks/paired_colour
    - ../../protocol/blocks/paired_music
    - ../../protocol/blocks/parts
    - ../../protocol/blocks/early_commands
    - ../../protocol/blocks/segment_page
    - ../../protocol/blocks/selectors
    - ../../protocol/blocks/lamp_reports
    - ../../protocol/blocks/upload
    - ../../protocol/blocks/early_upload
    - ../../protocol/blocks/effect_bodies
doc: A pair of Flow light bars for ambient lighting around a screen.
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
            'framing::prefix::report': report
            _: ack_reply(header.to_i)
      - id: checksum
        type: u1
  command_write:
    seq:
      - id: opcode
        type: u1
        enum: command_op
        valid:
          any-of:
            - command_op::power
            - command_op::brightness
            - command_op::multi
            - command_op::combined_enable
            - command_op::swap
      - id: body
        size: 17
        type:
          switch-on: opcode
          cases:
            'command_op::power': standard_commands::power_cmd
            'command_op::brightness': early_commands::brightness_register
            'command_op::multi': multi
            'command_op::combined_enable': parts::combined
            'command_op::swap': parts::empty
  multi:
    seq:
      - id: sub
        type: u1
        enum: standard_commands::multi_sub
        valid:
          any-of:
            - standard_commands::multi_sub::scene
            - standard_commands::multi_sub::diy
            - standard_commands::multi_sub::early_music
            - standard_commands::multi_sub::whole_static
            - standard_commands::multi_sub::music
            - standard_commands::multi_sub::static
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            'standard_commands::multi_sub::scene': selectors::scene_with_music
            'standard_commands::multi_sub::diy': selectors::diy_selector
            'standard_commands::multi_sub::early_music': paired_music::music_write(sub.to_i)
            'standard_commands::multi_sub::whole_static': paired_colour::colour_write
            'standard_commands::multi_sub::music': paired_music::music_write(sub.to_i)
            'standard_commands::multi_sub::static': standard_commands::static_cmd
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
            - standard_queries::domain::parts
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
            'standard_queries::domain::parts': standard_queries::zero_body
            'standard_queries::domain::segments': standard_queries::segment_query_body(3)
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
            - standard_status::domain::parts
            - standard_status::domain::segments
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::power': power_reply
            'standard_status::domain::brightness': brightness_reply
            'standard_status::domain::colour_mode': colour_mode
            'standard_status::domain::firmware': version_reply
            'standard_status::domain::hardware': hardware_version_reply
            'standard_status::domain::parts': parts_reply
            'standard_status::domain::segments': segment_page_reply(segment_count, segment_group_size)
  colour_mode:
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
            'standard_status::colour_mode::early_music': music_mode
            'standard_status::colour_mode::music': music_mode
            'standard_status::colour_mode::scene': scene_reply
            'standard_status::colour_mode::diy': diy_reply
  music_mode:
    seq:
      - id: mode_id
        type: u1
      - id: unknown_tail
        size-eos: true
  report:
    seq:
      - id: report
        type: u1
        enum: report_kind
        valid:
          any-of: [report_kind::brightness, report_kind::diagnostic]
      - id: body
        size-eos: true
        type:
          switch-on: report
          cases:
            'report_kind::brightness': lamp_reports_brightness_reply
            'report_kind::diagnostic': diagnostic
  diagnostic:
    seq:
      - id: unknown_status
        size: 10
      - id: unknown_tail
        size-eos: true
  upload_body:
    seq:
      - id: header
        type: upload::header
      - id: subtype
        type: u1
        enum: effect_bodies::upload_subtype
        valid:
          any-of:
            - effect_bodies::upload_subtype::layered_effect
            - effect_bodies::upload_subtype::palette_diy
            - effect_bodies::upload_subtype::music_body
      - id: body
        size-eos: true
        type:
          switch-on: subtype
          cases:
            'effect_bodies::upload_subtype::layered_effect': effect_bodies::layered_effect
            'effect_bodies::upload_subtype::palette_diy': effect_bodies::palette_diy
            'effect_bodies::upload_subtype::music_body': effect_bodies::music_body
  early_upload_body:
    seq:
      - id: palette
        type: effect_bodies::early_palette(effect_bodies::destination_policy::fixed)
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
    meta:
      endian: be
    seq:
      - id: rgb
        type: shared_values::rgb
      - id: kelvin
        type: s2
  segmented_reply:
    meta:
      endian: be
    seq:
      - id: unknown
        type: u1
      - id: left_kelvin
        type: s2
      - id: right_kelvin
        type: s2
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
  parts_reply:
    seq:
      - id: mask
        type: u1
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
  lamp_reports_brightness_reply:
    seq:
      - id: value
        doc: As the model's brightness reply carries it.
        type: u1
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
enums:
  report_kind:
    0x20: brightness
    0x40: diagnostic
  command_op:
    0x01: power
    0x04: brightness
    0x05: multi
    0x33: combined_enable
    0x34: swap
