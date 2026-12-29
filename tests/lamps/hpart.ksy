meta:
  id: hpart
  title: A test-only lamp with two parts
  endian: le
  imports:
    - /protocol/blocks/standard_commands
    - /protocol/blocks/effect_bodies
    - /protocol/blocks/framing
    - /protocol/blocks/selectors
    - /protocol/blocks/shared_values
    - /protocol/blocks/standard_queries
    - /protocol/blocks/standard_status
    - /protocol/blocks/lamp_reports
    - /protocol/blocks/light_count
    - /protocol/blocks/parts
    - /protocol/blocks/power_on
doc: |
  Not a real lamp: the shape a lamp with parts takes, for tests of what parts share.
  A panel (part 0) and a ring (part 1) over fifteen segments, each switched by the
  part enable command and reported in the light status report.
types:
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
          any-of: [0xaa, 0x33, 0xee]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            0xaa: status_reply(segment_count, segment_group_size)
            0xee: lamp_reports_reply
            _: ack_reply(header)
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
            'command_op::combined_enable': parts::combined
            'command_op::swap': parts::empty
            'command_op::power_on_behaviour': power_on::setting
            'command_op::brightness_mode': standard_commands::flag_cmd
            'command_op::light_count': light_count::operation
            'command_op::gradual': standard_commands::flag_cmd
            'command_op::gradual_14': standard_commands::flag_cmd
            'command_op::current_limit': standard_commands::flag_cmd
  multi:
    seq:
      - id: sub
        type: u1
        enum: standard_commands::multi_sub
        valid:
          any-of:
            - standard_commands::multi_sub::static
      - id: sub_body
        size: 16
        type: standard_commands::static_cmd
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
            - standard_queries::domain::current_limit
            - standard_queries::domain::gradual
            - standard_queries::domain::gradual_14
            - standard_queries::domain::physical_ic_count
            - standard_queries::domain::parts
            - standard_queries::domain::power_on_behaviour
            - standard_queries::domain::brightness_mode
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
            'standard_queries::domain::current_limit': standard_queries::zero_body
            'standard_queries::domain::gradual': standard_queries::zero_body
            'standard_queries::domain::gradual_14': standard_queries::zero_body
            'standard_queries::domain::physical_ic_count': standard_queries::zero_body
            'standard_queries::domain::parts': standard_queries::zero_body
            'standard_queries::domain::power_on_behaviour': power_on::query_body
            'standard_queries::domain::brightness_mode': standard_queries::zero_body
            'standard_queries::domain::segments': standard_queries::segment_query_body(6)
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
            - standard_status::domain::current_limit
            - standard_status::domain::gradual
            - standard_status::domain::gradual_14
            - standard_status::domain::physical_ic_count
            - standard_status::domain::parts
            - standard_status::domain::power_on_behaviour
            - standard_status::domain::brightness_mode
            - standard_status::domain::segments
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::power': power_reply
            'standard_status::domain::brightness': brightness_reply
            'standard_status::domain::colour_mode': colour_mode_reply
            'standard_status::domain::firmware': version_reply
            'standard_status::domain::hardware': hardware_version_reply
            'standard_status::domain::current_limit': current_limit_reply
            'standard_status::domain::gradual': flag_reply
            'standard_status::domain::gradual_14': flag_reply
            'standard_status::domain::physical_ic_count': physical_ic_count_reply
            'standard_status::domain::parts': parts_reply
            'standard_status::domain::power_on_behaviour': power_on_reply
            'standard_status::domain::brightness_mode': brightness_mode_reply
            'standard_status::domain::segments': segment_page_reply(segment_count, segment_group_size)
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
  colour_mode_reply:
    doc: The modes this lamp reports. Any other mode is left opaque.
    seq:
      - id: mode
        type: u1
        enum: standard_status::colour_mode
      - id: mode_body
        size: 16
        type:
          switch-on: mode
          cases:
            'standard_status::colour_mode::whole_static': whole_static_reply
            'standard_status::colour_mode::static': static_reply
            'standard_status::colour_mode::scene': scene_reply
            'standard_status::colour_mode::diy': diy_reply
            'standard_status::colour_mode::music': music_reply
  whole_static_reply:
    seq:
      - id: rgb
        type: shared_values::rgb
      - id: kelvin
        type: u2be
      - id: companion
        type: shared_values::rgb
      - id: unknown_tail
        size-eos: true
  static_reply:
    seq:
      - id: sub
        type: u1
      - id: kelvin
        type: u2be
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
  music_reply:
    doc: >
      Modes with an uploaded body report only the mode and sensitivity. The others add a style, and a colour when the fixed-colour
      flag is not zero.
    seq:
      - id: mode_id
        type: u1
        enum: selectors::music_mode
      - id: sensitivity
        type: u1
      - id: style
        type: u1
        if: has_inline_style
      - id: has_fixed_colour
        type: u1
        if: has_inline_style
      - id: rgb
        type: shared_values::rgb
        if: has_inline_style and has_fixed_colour != 0
    instances:
      has_inline_style:
        value: >-
          mode_id == selectors::music_mode::rhythm or mode_id == selectors::music_mode::spectrum or mode_id == selectors::music_mode::energetic
          or mode_id == selectors::music_mode::rolling or mode_id == selectors::music_mode::dynamic or mode_id == selectors::music_mode::soft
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
  current_limit_reply:
    doc: Only a first byte of 1 enables the current limit; the reference ignores the remaining bytes.
    seq:
      - id: value
        type: u1
      - id: unknown_tail
        size-eos: true
  flag_reply:
    doc: Only the first byte is the value.
    seq:
      - id: value
        type: u1
      - id: unknown_tail
        size-eos: true
  physical_ic_count_reply:
    seq:
      - id: count
        type: s2be
      - id: unknown_tail
        size-eos: true
  parts_reply:
    seq:
      - id: wire_mask
        type: u1
      - id: unknown_tail
        size-eos: true
    instances:
      mask:
        value: '(wire_mask & shared_values::bar_mask::both.to_i) == wire_mask ? wire_mask : 0'
  power_on_reply:
    seq:
      - id: unknown_prefix
        type: u1
      - id: state
        type: u1
        enum: power_on::power_on_state
      - id: unknown_tail
        size-eos: true
  brightness_mode_reply:
    seq:
      - id: value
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
enums:
  command_op:
    0x01: power
    0x04: brightness
    0x05: multi
    0x0e: current_limit
    0x14: gradual_14
    0x30: part_enable
    0x33: combined_enable
    0x34: swap
    0x41: power_on_behaviour
    0x45: brightness_mode
    0x46: light_count
    0xa3: gradual
