meta:
  id: hpicture
  title: Test-only picture and capture video selector
  endian: le
  imports:
    - /protocol/blocks/standard_commands
    - /protocol/blocks/effect_bodies
    - /protocol/blocks/framing
    - /protocol/blocks/shared_values
    - /protocol/blocks/standard_queries
    - /protocol/blocks/standard_status
    - /protocol/blocks/selectors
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
  command_write:
    seq:
      - id: opcode
        type: u1
        enum: standard_commands::command_op
        valid: standard_commands::command_op::multi
      - id: body
        size: 17
        type: multi
  multi:
    seq:
      - id: sub
        type: u1
        enum: standard_commands::multi_sub
        valid: standard_commands::multi_sub::video
      - id: sub_body
        size: 16
        type: selectors::picture_capture_video_selector
  status_query:
    seq:
      - id: domain
        type: u1
        enum: standard_queries::domain
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_queries::domain::colour_mode': standard_queries::colour_mode_query_body
            'standard_queries::domain::hardware': standard_queries::hardware_query_body
            _: standard_queries::zero_body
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
          any-of: [0xaa, 0x33]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            0xaa: status_reply
            _: ack_reply(header)
      - id: checksum
        type: u1
  status_reply:
    seq:
      - id: domain
        type: u1
        enum: standard_status::domain
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::colour_mode': colour_mode
            'standard_status::domain::firmware': version_reply
            'standard_status::domain::hardware': hardware_version_reply
            'standard_status::domain::power': power_reply
            'standard_status::domain::brightness': brightness_reply
  colour_mode:
    seq:
      - id: mode
        type: u1
        enum: standard_status::colour_mode
        valid:
          in-enum: true
      - id: mode_body
        size: 16
        type:
          switch-on: mode
          cases:
            'standard_status::colour_mode::video': picture_capture_video_reply
            'standard_status::colour_mode::static': static_reply
            'standard_status::colour_mode::scene': scene_reply
            'standard_status::colour_mode::diy': diy_reply
            'standard_status::colour_mode::music': music_reply
  picture_capture_video_reply:
    doc: Signed reported parameters stay raw; the fixed byte is not interpreted or validated.
    seq:
      - id: source
        type: s1
      - id: capture_region
        type: s1
      - id: saturation
        type: s1
      - id: sound_effects
        type: s1
      - id: unknown_fixed
        type: u1
      - id: softness
        type: s1
      - id: unknown_tail
        size-eos: true
    instances:
      whole_screen:
        value: capture_region >= 9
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
    seq:
      - id: code
        type: u2le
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
