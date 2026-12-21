meta:
  id: standard_status
  title: Standard "aa" status-reply bodies
  endian: le
  imports:
    - shared_values
    - selectors
    - early_commands
    - power_on
    - scene_groups
doc: |
  Reply bodies for the standard status domains. Read-only, so there is no writer.
  Each SKU schema declares which domains its reply frame accepts.
enums:
  domain:
    0x01: power
    0x04: brightness
    0x05: colour_mode
    0x06: firmware
    0x07: hardware
    0x0e: current_limit  # current_limit_body
    0x0f: configured_strings
    0x14: gradual_early  # flag_body, as gradual
    0x20: wifi_hardware  # version_body
    0x21: wifi_firmware  # version_body
    0x30: strip_direction  # camera_controls bodies
    0x31: camera_position
    0x32: camera_status
    0x33: parts
    0x36: indexed_parts
    0x39: curtain_direction
    0x40: physical_ic_count
    0x41: power_on_behaviour  # power_on::reply_body
    0x42: source_parts
    0x43: dreamview_members  # dreamview bodies
    0x45: brightness_mode  # brightness_mode_body
    0x48: scene_groups  # scene_groups::geometry
    0x50: dreamview_brightness
    0x51: dreamview_saturation
    0x52: dreamview_sample
    0x53: dreamview_sound
    0x54: dreamview
    0x60: dreamview_module
    0xa2: colour_segments
    0xa3: gradual
    0xa5: segments
    0xa6: logo
    0xa9: display_setting
    0xae: relative_brightness
    0xba: low_blue_light
    0xef: protocol_id
  colour_mode:
    0x00: video
    0x0b: early_static
    0x0c: early_music
    0x0d: whole_static
    0x15: static
    0x04: scene
    0x0a: diy
    0x0f: rhythm_flag_music
    0x13: music
    0x47: scene_groups
types:
  logo_body:
    seq:
      - id: custom
        type: u1
      - id: brightness
        type: u1
      - id: colour
        type: shared_values::rgb
      - id: unknown_tail
        size-eos: true
  parts_body:
    seq:
      - id: mask
        type: u1
      - id: unknown_tail
        size-eos: true
  low_blue_light_body:
    seq:
      - id: method
        type: u1
      - id: enabled
        type: u1
      - id: red
        type: u1
      - id: green
        type: u1
      - id: blue
        type: u1
      - id: unknown_tail
        size-eos: true
  power_body:
    doc: The reference reads the first byte alone; a lamp running DreamView sets the next.
    seq:
      - id: is_on
        type: u1
      - id: unknown_tail
        size-eos: true
  brightness_body:
    doc: The reference reads the first byte alone.
    seq:
      - id: percent
        type: u1
      - id: unknown_tail
        size-eos: true
  colour_mode_body:
    seq:
      - id: mode
        type: u1
        enum: colour_mode
      - id: payload
        type: colour_mode_payload(mode)
    instances:
      mode_body:
        value: payload.mode_body
  colour_mode_payload:
    params:
      - id: mode
        type: u1
        enum: colour_mode
    seq:
      - id: mode_body
        size: 16
        type:
          switch-on: mode
          cases:
            'colour_mode::video': selectors::video_selector
            'colour_mode::early_music': early_commands::music_selector
            'colour_mode::whole_static': whole_static_mode
            'colour_mode::static': static_mode
            'colour_mode::scene': scene_mode
            'colour_mode::scene_groups': scene_groups::mode
            'colour_mode::diy': diy_mode
            'colour_mode::rhythm_flag_music': selectors::rhythm_flag_music_selector
            'colour_mode::music': selectors::music_selector
  colour_mode_with_music_reply:
    params:
      - id: music_reply_mode
        type: u1
        enum: colour_mode
    seq:
      - id: mode
        type: u1
        enum: colour_mode
      - id: music_reply
        size: 16
        type:
          switch-on: mode
          cases:
            'colour_mode::rhythm_flag_music': selectors::rhythm_flag_music_reply
            'colour_mode::early_music': early_commands::music_reply
        if: mode == music_reply_mode
      - id: payload
        type: colour_mode_payload(mode)
        if: mode != music_reply_mode
    instances:
      mode_body:
        value: 'mode == music_reply_mode ? music_reply : payload.mode_body'
  inline_zone_colour_mode_body:
    seq:
      - id: mode
        type: u1
        enum: colour_mode
      - id: mode_body
        size: 16
        type:
          switch-on: mode
          cases:
            'colour_mode::video': selectors::inline_zone_video_selector
            'colour_mode::early_music': early_commands::music_selector
            'colour_mode::whole_static': whole_static_mode
            'colour_mode::static': static_mode
            'colour_mode::scene': scene_mode
            'colour_mode::diy': diy_mode
            'colour_mode::rhythm_flag_music': selectors::rhythm_flag_music_selector
            'colour_mode::music': selectors::music_selector
  static_mode:
    seq:
      - id: sub
        type: u1
      - id: kelvin
        type: u2be
      - id: unknown_tail
        size-eos: true
  whole_static_mode:
    seq:
      - id: rgb
        type: shared_values::rgb
      - id: kelvin
        type: u2be
      - id: companion
        type: shared_values::rgb
      - id: unknown_tail
        size-eos: true
  diy_mode:
    doc: The reference reads a signed number. Keep its unsigned wire identity for comparison with outgoing selectors.
    seq:
      - id: signed_code
        type: s2le
      - id: unknown_tail
        size-eos: true
    instances:
      code:
        value: signed_code & 0xffff
  scene_mode:
    seq:
      - id: scene_id
        type: u2le
      - id: unknown_tail
        size-eos: true
  version_body:
    seq:
      - id: text
        type: strz
        encoding: ASCII
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  hardware_version_body:
    seq:
      - id: prefix
        contents: [0x03]
      - id: text
        type: strz
        encoding: ASCII
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  payload_version_body:
    seq:
      - id: version_bytes
        size-eos: true
  device_info_body:
    doc: Selector 0x02 carries an 8-byte serial; selector 0x03 carries the ASCII hardware version.
    seq:
      - id: selector
        type: u1
        valid:
          any-of: [0x02, 0x03]
      - id: serial
        size: 8
        if: selector == 0x02
      - id: text
        type: strz
        encoding: ASCII
        if: selector == 0x03
      - id: unknown_tail
        size-eos: true
  physical_ic_count_body:
    seq:
      - id: count
        type: s2be
      - id: unknown_tail
        size-eos: true
  configured_strings_body:
    seq:
      - id: count
        type: u1
      - id: unknown_tail
        size-eos: true
  current_limit_body:
    doc: Only a first byte of 1 enables the current limit; the reference ignores the remaining bytes.
    seq:
      - id: value
        type: u1
      - id: unknown_tail
        size-eos: true
  brightness_mode_body:
    seq:
      - id: value
        type: u1
      - id: unknown_tail
        size-eos: true
  flag_body:
    doc: Boolean register reply body; byte 0 carries 0 or 1 and the remaining bytes are zero.
    seq:
      - id: value
        type: u1
      - id: padding
        type: u1
        valid: 0
        repeat: eos
