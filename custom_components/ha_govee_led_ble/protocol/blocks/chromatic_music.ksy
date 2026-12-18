meta:
  id: chromatic_music
  title: Outdoor chromatic bulb music
  imports:
    - shared_values
enums:
  mode_code:
    0x41: cover
    0x89: flowing_light
    0x55: color_painting
    0x40: fire
    0x63: light_waves
    0x42: smudge
    0x03: rhythm
    0x8e: sway
    0x48: hopping
    0x59: flow
    0x5d: separation
    0x51: luminous
  direction:
    2: up
    3: down
seq:
  - id: mode
    type: u1
    enum: mode_code
    valid:
      in-enum: true
  - id: soft
    type: u1
    valid:
      max: 1
    if: mode == mode_code::rhythm
  - id: num_palette
    type: u1
    valid:
      min: 'mode == mode_code::hopping or mode == mode_code::luminous ? 4 : (mode == mode_code::cover or mode == mode_code::flowing_light or mode == mode_code::smudge or mode == mode_code::separation ? 2 : 1)'
      max: 8
  - id: palette
    type: shared_values::rgb
    repeat: expr
    repeat-expr: num_palette
  - id: tail
    type:
      switch-on: mode
      cases:
        'mode_code::cover': colours
        'mode_code::flowing_light': vertical
        'mode_code::color_painting': painting
        'mode_code::fire': colours
        'mode_code::light_waves': waves
        'mode_code::smudge': vertical
        'mode_code::rhythm': empty
        'mode_code::sway': colours
        'mode_code::hopping': hopping
        'mode_code::flow': flow
        'mode_code::separation': separation
        'mode_code::luminous': colours
  - id: padding
    type: u1
    valid: 0
    repeat: eos
types:
  empty:
    seq: []
  colours:
    seq:
      - id: reserved
        contents: [0, 0, 0]
  vertical:
    seq:
      - id: direction
        type: u1
        enum: direction
        valid:
          in-enum: true
      - id: speed
        contents: [0]
  painting:
    seq:
      - id: scatter
        type: u1
        valid:
          max: 1
  waves:
    seq:
      - id: sync
        type: u1
        valid:
          max: 1
  hopping:
    seq:
      - id: background
        type: shared_values::rgb
      - id: brightness
        contents: [3, 0, 0]
  flow:
    seq:
      - id: direction
        type: u1
        valid:
          max: 1
      - id: groups
        type: u1
        valid:
          min: 1
          max: 3
      - id: lights_per_group
        contents: [5]
  separation:
    seq:
      - id: direction
        type: u1
        valid:
          min: 6
          max: 9
      - id: reserved
        contents: [0, 0]
