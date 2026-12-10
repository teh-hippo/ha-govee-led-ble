meta:
  id: standard_status
  title: Standard "aa" status-reply bodies
  endian: le
  imports:
    - shared_values
    - selectors
    - early_commands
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
    0x0f: light_count
    0x14: gradual_early  # flag_body, as gradual
    0x20: wifi_hardware  # version_body
    0x21: wifi_firmware  # version_body
    0x30: strip_direction  # camera_controls bodies
    0x31: camera_position
    0x32: camera_status
    0x40: physical_ic_count
    0x43: dreamview_members  # dreamview bodies
    0x50: dreamview_brightness
    0x51: dreamview_saturation
    0x52: dreamview_sample
    0x53: dreamview_sound
    0x54: dreamview
    0x60: dreamview_module
    0xa2: colour_segments
    0xa3: gradual
    0xa5: segments
    0xa9: display_setting
    0xae: relative_brightness
  colour_mode:
    0x00: video
    0x0b: early_static
    0x0c: early_music
    0x0d: whole_static
    0x15: static
    0x04: scene
    0x0a: diy
    0x13: music
types:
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
            'colour_mode::diy': selectors::diy_selector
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
  scene_mode:
    seq:
      - id: scene_id
        type: u2le
      - id: padding
        type: u1
        valid: 0
        repeat: eos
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
  light_count_body:
    doc: |
      AA0F light-count reply body: the first payload byte is interpreted as a
      positive signed byte (1..127), stored separately from physical IC metadata,
      and queried with a zero-filled body. Unconsumed bytes remain unknown.
      Diagnostic only. The signed-positive boundary and ignored tail are
      reconstructed. The count never establishes physical IC count or changes
      logical segment geometry.
    seq:
      - id: light_count
        type: u1
      - id: unknown
        size-eos: true
    instances:
      is_valid:
        value: light_count > 0 and light_count <= 127
  flag_body:
    doc: >
      Readback of the gradual-change register. The value is persistent device state;
      paired physical comparisons found no visible behaviour for true.
    seq:
      - id: value
        type: u1
      - id: padding
        type: u1
        valid: 0
        repeat: eos
