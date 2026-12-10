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
        'command_op::gradual_early': flag_cmd
  - id: checksum
    type: u1
enums:
  command_op:
    0x01: power
    0x04: brightness
    0x05: multi
    0x14: gradual_early  # the gradual register where the early command language keeps it
    0x30: strip_direction  # camera_controls bodies; the standard root leaves them raw
    0x31: camera_position
    0x43: dreamview_members  # dreamview bodies; the standard root leaves them raw
    0x50: dreamview_brightness
    0x51: dreamview_saturation
    0x52: dreamview_sample
    0x53: dreamview_sound
    0x54: dreamview
    0x60: dreamview_module
    0xa3: gradual
    0xa9: display_setting  # video_settings bodies; the standard root leaves them raw
    0xae: relative_brightness
  multi_sub:
    0x00: video
    0x04: scene
    0x0b: early_static_colour  # early_commands bodies; the standard root leaves them raw
    0x0c: early_music
    0x0d: whole_static
    0x0a: diy
    0x13: music
    0x15: static
  static_sub:
    0x01: colour
    0x02: brightness
types:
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
    doc: >
      Boolean gradual-change register. False is written as the prologue to
      per-segment paint batches; the switch is labelled gradual colour change. True is
      accepted, read back and retained across power. Paired native-scene, segment-paint
      and static-colour comparisons on a model marked as not supporting gradual change
      produced no visible difference. The raw state is retained as a device register
      rather than exposed as a capability.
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
            'multi_sub::video': selectors::video_selector
            'multi_sub::scene': selectors::scene_activate
            'multi_sub::diy': selectors::diy_selector
            'multi_sub::music': selectors::music_selector
            'multi_sub::whole_static': whole_colour::colour
            'multi_sub::static': static_cmd
  static_cmd:
    seq:
      - id: static_sub
        type: u1
        enum: static_sub
      - id: static_body
        size: 15
        type:
          switch-on: static_sub
          cases:
            'static_sub::colour': static_colour
            'static_sub::brightness': static_brightness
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
        valid:
          max: 100
      - id: mask
        type: segment_mask
        size-eos: true
