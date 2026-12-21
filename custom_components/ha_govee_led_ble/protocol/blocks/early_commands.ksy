meta:
  id: early_commands
  title: Early "33" command language
  endian: le
  imports:
    - shared_values
doc: |
  20-byte command frame of lamps that predate the standard command language. The
  final byte is the XOR of bytes 0 through 18. Power, scene, DIY and video
  selectors are the standard ones; brightness is a register, and static colour
  and music have their own selectors. This root is the shape the writer builds;
  each SKU schema declares what it accepts. Delivery and rendering of these
  bodies have no device evidence yet.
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
        'command_op::brightness': brightness_register
        'command_op::multi': multi_cmd
  - id: checksum
    type: u1
enums:
  command_op:
    0x04: brightness
    0x05: multi
  multi_sub:
    0x0b: early_static_colour
    0x0c: early_music
  music_mode:
    0x00: energetic
    0x02: rolling
    0x03: spectrum
    0x04: rhythm_without_style
    0x05: rhythm
types:
  brightness_register:
    instances:
      tail_size:
        value: 16
    doc: A register the lamp scales to its own range, not a percentage.
    seq:
      - id: register
        type: u1
      - id: unknown_tail
        size: tail_size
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
            'multi_sub::early_static_colour': static_colour
            'multi_sub::early_music': music_selector
  static_colour:
    instances:
      tail_size:
        value: 9
    doc: A Kelvin write carries its companion RGB in the colour field and the temperature beside it.
    seq:
      - id: rgb
        type: shared_values::rgb
      - id: kelvin
        type: u2be
      - id: mask
        type: u2le
        valid:
          max: 0x7fff
      - id: unknown_tail
        size: tail_size
  music_selector:
    instances:
      tail_size:
        value: 'mode_id == music_mode::energetic ? 14 : (mode_id == music_mode::rhythm ? 9 : 10)'
    doc: Only rhythm code 0x05 carries a calm flag. Energetic carries no fixed colour.
    seq:
      - id: mode_id
        type: u1
        enum: music_mode
      - id: sensitivity
        type: u1
        valid:
          max: 99
      - id: is_calm
        type: u1
        valid:
          max: 1
        if: mode_id == music_mode::rhythm
      - id: has_fixed_colour
        type: u1
        valid:
          max: 1
        if: mode_id != music_mode::energetic
      - id: rgb
        type: shared_values::rgb
        if: mode_id != music_mode::energetic
      - id: unknown_tail
        size: tail_size
  music_reply:
    doc: Keep reported sensitivity and flags raw; an unrecognised mode's suffix stays opaque.
    seq:
      - id: mode_id
        type: u1
        enum: music_mode
      - id: sensitivity
        type: u1
      - id: is_calm
        type: u1
        if: mode_id == music_mode::rhythm
      - id: has_fixed_colour
        type: u1
        if: has_colour_fields
      - id: rgb
        type: shared_values::rgb
        if: has_colour_fields
      - id: unknown_tail
        size-eos: true
    instances:
      has_colour_fields:
        value: >-
          mode_id == music_mode::rolling or mode_id == music_mode::spectrum or
          mode_id == music_mode::rhythm_without_style or mode_id == music_mode::rhythm
