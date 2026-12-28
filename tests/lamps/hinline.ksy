meta:
  id: hinline
  title: Test-only inline video protocol
  endian: le
  imports:
    - /protocol/blocks/standard_commands
    - /protocol/blocks/register_brightness_commands
    - /protocol/blocks/effect_bodies
    - /protocol/blocks/framing
    - /protocol/blocks/shared_values
    - /protocol/blocks/standard_queries
    - /protocol/blocks/standard_status
    - /protocol/blocks/selectors
    - /protocol/blocks/video_settings
types:
  inline_zone_video_selector:
    doc: >
      Video mode with a submode and four zone levels. An edit repeats the submode and zones it does not change as the
      lamp reported them, so neither carries a limit here.
    seq:
      - id: submode
        type: u1
      - id: source
        type: u1
        enum: selectors::video_source
        valid:
          any-of: [selectors::video_source::movie, selectors::video_source::game]
      - id: saturation
        type: u1
        valid:
          min: 1
          max: 100
      - id: sound_effects
        type: u1
        valid:
          max: 1
      - id: softness
        type: u1
      - id: reserved
        contents: [0]
      - id: zones
        type: u1
        repeat: expr
        repeat-expr: 4
      - id: padding
        contents: [0, 0, 0, 0, 0, 0]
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
        type: inline_zone_video_selector
  query:
    seq:
      - id: domain
        type: u1
        enum: standard_queries::domain
        valid:
          any-of:
            - standard_queries::domain::power
            - standard_queries::domain::colour_mode
            - standard_queries::domain::relative_brightness
            - standard_queries::domain::firmware
            - standard_queries::domain::hardware
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_queries::domain::power': standard_queries::zero_body
            'standard_queries::domain::colour_mode': standard_queries::colour_mode_query_body
            'standard_queries::domain::relative_brightness': video_settings::relative_brightness_query
            'standard_queries::domain::firmware': standard_queries::zero_body
            'standard_queries::domain::hardware': standard_queries::hardware_query_body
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
            0xaa: reply
      - id: checksum
        type: u1
  reply:
    seq:
      - id: domain
        type: u1
        enum: standard_status::domain
        valid:
          any-of:
            - standard_status::domain::power
            - standard_status::domain::colour_mode
            - standard_status::domain::relative_brightness
            - standard_status::domain::firmware
            - standard_status::domain::hardware
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::power': power_reply
            'standard_status::domain::colour_mode': inline_zone_colour_mode_reply
            'standard_status::domain::relative_brightness': relative_brightness_reply
            'standard_status::domain::firmware': version_reply
            'standard_status::domain::hardware': hardware_version_reply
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
  power_reply:
    doc: Only the first byte is power.
    seq:
      - id: is_on
        type: u1
      - id: unknown_tail
        size-eos: true
  inline_zone_colour_mode_reply:
    seq:
      - id: mode
        type: u1
        enum: standard_status::colour_mode
      - id: mode_body
        size: 16
        type:
          switch-on: mode
          cases:
            'standard_status::colour_mode::video': inline_zone_video_reply
            'standard_status::colour_mode::music_0c': music_reply
            'standard_status::colour_mode::whole_static': whole_static_reply
            'standard_status::colour_mode::static': static_reply
            'standard_status::colour_mode::scene': scene_reply
            'standard_status::colour_mode::diy': diy_reply
            'standard_status::colour_mode::rhythm_flag_music': rhythm_flag_music_reply
            'standard_status::colour_mode::music': selectors_music_reply
  inline_zone_video_reply:
    doc: >
      Video mode with a submode and four zone levels. An edit repeats the submode and zones it does not change as the lamp
      reported them, so neither carries a limit here.
    seq:
      - id: submode
        type: u1
      - id: source
        type: u1
        enum: selectors::video_source
      - id: saturation
        type: u1
      - id: sound_effects
        type: u1
      - id: softness
        type: u1
      - id: reserved
        size: 1
      - id: zones
        type: u1
        repeat: expr
        repeat-expr: 4
      - id: unknown_tail
        size-eos: true
  music_reply:
    instances:
      tail_size:
        value: 'mode_id == register_brightness_commands::music_mode::energetic ? 14 : (mode_id == register_brightness_commands::music_mode::rhythm ? 9
          : 10)'
    doc: Only rhythm code 0x05 carries a calm flag. Energetic carries no fixed colour.
    seq:
      - id: mode_id
        type: u1
        enum: register_brightness_commands::music_mode
      - id: sensitivity
        type: u1
      - id: is_calm
        type: u1
        if: mode_id == register_brightness_commands::music_mode::rhythm
      - id: has_fixed_colour
        type: u1
        if: mode_id != register_brightness_commands::music_mode::energetic
      - id: rgb
        type: shared_values::rgb
        if: mode_id != register_brightness_commands::music_mode::energetic
      - id: unknown_tail
        size: tail_size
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
  rhythm_flag_music_reply:
    doc: >
      Music selector carried under sub-command 0x0f. Inline modes carry their fixed-colour flag and optional RGB inline (rhythm
      also carries a leading dynamic flag: 1 dynamic, 0 calm); companion-backed modes carry only mode and sensitivity.
    seq:
      - id: mode_id
        type: u1
        enum: selectors::rhythm_flag_music_mode
      - id: sensitivity
        type: u1
      - id: dynamic
        type: u1
        if: mode_id == selectors::rhythm_flag_music_mode::rhythm
      - id: has_fixed_colour
        type: u1
        if: has_inline_colour
      - id: rgb
        type: shared_values::rgb
        if: has_inline_colour and has_fixed_colour != 0
    instances:
      has_inline_colour:
        value: >-
          mode_id == selectors::rhythm_flag_music_mode::energetic or mode_id == selectors::rhythm_flag_music_mode::hopping
          or mode_id == selectors::rhythm_flag_music_mode::rhythm or mode_id == selectors::rhythm_flag_music_mode::beat or
          mode_id == selectors::rhythm_flag_music_mode::spray or mode_id == selectors::rhythm_flag_music_mode::bounce
  selectors_music_reply:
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
  relative_brightness_reply:
    doc: Brightness of each screen edge, as a percentage of the strip's.
    seq:
      - id: selector
        contents: [0x01]
      - id: num_edges
        type: u1
      - id: edges
        type: u1
        repeat: expr
        repeat-expr: num_edges
      - id: unknown_tail
        size-eos: true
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
