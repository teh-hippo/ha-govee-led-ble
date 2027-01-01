meta:
  id: standard_commands
  title: Standard "33" command frame
  endian: le
  imports:
    - shared_values
    - selectors
    - whole_colour
doc: |
  20-byte command frame. The final byte is the XOR of bytes 0 through 18.
  This root is the shape the shared writer builds. Importing it grants nothing:
  each SKU schema declares which opcodes and sub-commands it accepts, and every
  outgoing frame is parsed back with that schema.
seq:
  - id: header
    contents: [0x33]
  - id: opcode
    type: u1
    enum: command_op
  - id: body
    size: 17
    type:
      switch-on: opcode
      cases:
        'command_op::power': power_cmd
        'command_op::brightness': brightness_cmd
        'command_op::multi': multi_cmd
        'command_op::gradual': flag_cmd
        'command_op::gradual_14': flag_cmd
        'command_op::current_limit': flag_cmd
        'command_op::configured_strings': configured_strings_cmd
  - id: checksum
    type: u1
enums:
  command_op:
    0x01: power
    0x04: brightness
    0x05: multi
    0x0e: current_limit
    0x0f: configured_strings
    0x14: gradual_14  # the gradual register where register_brightness_commands lamps keep it
    0x30: strip_direction  # camera_controls uses this opcode without a selector
    0x31: camera_position
    0x7c: delete_preset
    0x43: dreamview_members  # dreamview bodies; the standard root leaves them raw
    0x46: scene_group_editor  # light_count uses this opcode for its calibration
    0x48: scene_group_layout
    0x50: dreamview_brightness
    0x51: dreamview_saturation
    0x52: dreamview_sample
    0x53: dreamview_sound
    0x54: dreamview
    0x60: dreamview_module
    0xa3: gradual
    0xa6: logo
    0xa9: display_setting  # video_settings bodies; the standard root leaves them raw
    0xae: relative_brightness
    0xba: low_blue_light
  multi_sub:
    0x00: video
    0x04: scene
    0x0b: static_0b  # register_brightness_commands bodies; the standard root leaves them raw
    0x0c: music_0c
    0x0d: whole_static
    0x0a: diy
    0x0f: rhythm_flag_music
    0x13: music
    0x14: big_endian_static
    0x15: static
    0x20: breathing
    0x47: scene_groups
  static_sub:
    0x00: show_upload
    0x01: colour
    0x02: brightness
    0x03: levels
    0x04: grouped_colours
    0x05: gradient
types:
  configured_strings_cmd:
    seq:
      - id: count
        type: u1
      - id: padding
        contents: [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
  power_cmd:
    seq:
      - id: is_on
        type: u1
  brightness_cmd:
    seq:
      - id: percent
        type: u1
        valid:
          max: 100
  flag_cmd:
    doc: Boolean register body; byte 0 carries 0 or 1 and the remaining bytes are zero.
    seq:
      - id: value
        type: u1
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  multi_cmd:
    seq:
      - id: sub
        type: u1
        enum: multi_sub
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            'multi_sub::video': selectors::picture_capture_video_selector
            'multi_sub::scene': selectors::scene_activate
            'multi_sub::diy': selectors::diy_selector
            'multi_sub::breathing': selectors::breathing_selector
            'multi_sub::rhythm_flag_music': selectors::rhythm_flag_music_selector
            'multi_sub::music': selectors::music_selector
            'multi_sub::whole_static': whole_colour::colour
            'multi_sub::static': static_cmd
  static_cmd:
    seq:
      - id: static_sub
        type: u1
        enum: static_sub
        valid:
          any-of:
            - static_sub::show_upload
            - static_sub::colour
            - static_sub::brightness
            - static_sub::levels
            - static_sub::grouped_colours
      - id: static_body
        size: 15
        type:
          switch-on: static_sub
          cases:
            'static_sub::show_upload': static_show_upload
            'static_sub::colour': static_colour
            'static_sub::brightness': static_brightness
            'static_sub::levels': static_levels
            'static_sub::grouped_colours': static_grouped_colours
  static_show_upload:
    seq:
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  static_levels:
    doc: >
      The level of each section in order, or a group number from 1 and then the levels of that group.
      Places past the last section hold zeros.
    seq:
      - id: values
        type: u1
        repeat: eos
  static_grouped_colours:
    doc: Four consecutive sections; groups count from 1, and places past the last section hold zeros.
    seq:
      - id: group
        type: u1
        valid:
          min: 1
      - id: colours
        type: shared_values::rgb
        repeat: expr
        repeat-expr: 4
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  segment_mask:
    doc: >
      Least-significant-bit-first selection of logical segments, little endian over every byte
      the body has left; a lamp with few segments leaves the high bytes zero.
    seq:
      - id: bits
        size-eos: true
  static_colour:
    doc: >
      A Kelvin write carries constant white as its direct RGB; the device stores the
      preview colour as the rendered companion.
    seq:
      - id: rgb_direct
        type: shared_values::rgb
      - id: kelvin
        type: u2be
      - id: rgb_preview
        type: shared_values::rgb
      - id: mask
        type: segment_mask
        size-eos: true
  static_brightness:
    doc: >
      Segment-relative brightness, not the level of a white colour-temperature mode.
      It compounds with master brightness.
    seq:
      - id: percent
        type: u1
      - id: mask
        type: segment_mask
        size-eos: true
