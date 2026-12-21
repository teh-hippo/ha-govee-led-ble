meta:
  id: compact_music
  title: Counted palette music with compact mode parameters
  endian: le
  imports:
    - shared_values
seq:
  - id: mode
    type: u1
    enum: mode_code
    valid:
      in-enum: true
  - id: num_palette
    type: u1
  - id: palette
    type: shared_values::rgb
    repeat: expr
    repeat-expr: num_palette
  - id: tail
    type:
      switch-on: mode
      cases:
        'mode_code::energetic': style_tail
        'mode_code::rhythm': style_tail
        'mode_code::spectrum': gradient_tail
        'mode_code::separation': gradient_tail
        'mode_code::rolling': directional_tail
        'mode_code::fountain': directional_tail
        'mode_code::hopping': companion_tail
        'mode_code::meteor': direction_tail
  - id: padding
    type: u1
    valid: 0
    repeat: eos
types:
  style_tail:
    seq:
      - id: style
        type: u1
        enum: style
        valid:
          in-enum: true
      - id: reserved
        contents: [0]
  gradient_tail:
    seq:
      - id: gradient
        type: u1
        valid:
          any-of: [0, 1]
      - id: reserved
        contents: [0]
  directional_tail:
    seq:
      - id: gradient
        type: u1
        valid:
          any-of: [0, 1]
      - id: direction
        type: u1
        enum: vertical_direction
        valid:
          in-enum: true
      - id: reserved
        contents: [0]
  companion_tail:
    seq:
      - id: gradient
        type: u1
        valid:
          any-of: [0, 1]
      - id: companion
        type: u1
  direction_tail:
    seq:
      - id: direction
        type: u1
        enum: horizontal_direction
        valid:
          in-enum: true
enums:
  style:
    0: dynamic
    1: soft
  vertical_direction:
    0: up
    1: down
  horizontal_direction:
    0: left
    1: right
  mode_code:
    0x39: energetic
    0x38: rhythm
    0x54: spectrum
    0x55: separation
    0x63: rolling
    0x64: fountain
    0x33: hopping
    0x65: meteor
