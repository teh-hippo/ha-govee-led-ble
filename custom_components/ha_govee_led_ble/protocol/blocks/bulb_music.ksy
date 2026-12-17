meta:
  id: bulb_music
  title: Bulb string music with a counted palette
  imports:
    - shared_values
enums:
  mode_code:
    3: rhythm
    0x8e: sway
    0x59: flow
    0x98: star
    0x8f: twinkle
    0x48: hopping
    0x5a: rolling
    0x37: day_and_night
    0x34: piano_keys
    0x5d: separation
  direction:
    6: left
    7: right
    8: spread
    9: inward
  flow_direction:
    0: forward
    1: reverse
seq:
  - id: mode
    type: u1
    enum: mode_code
    valid:
      in-enum: true
  - id: num_palette
    type: u1
    valid:
      min: 'mode == mode_code::separation ? 2 : 1'
      max: 'mode == mode_code::rhythm ? 0 : (mode == mode_code::piano_keys ? 5 : 8)'
  - id: palette
    type: shared_values::rgb
    repeat: expr
    repeat-expr: num_palette
  - id: tail
    type:
      switch-on: mode
      cases:
        'mode_code::flow': flow
        'mode_code::star': star
        'mode_code::hopping': hopping
        'mode_code::rolling': movement
        'mode_code::day_and_night': day_and_night
        'mode_code::piano_keys': piano_keys
        'mode_code::separation': movement
        'mode_code::sway': empty
        'mode_code::twinkle': empty
  - id: padding
    type: u1
    valid: 0
    repeat: eos
types:
  empty:
    seq: []
  flow:
    seq:
      - id: direction
        type: u1
        enum: flow_direction
        valid:
          in-enum: true
      - id: groups
        type: u1
      - id: lights_per_group
        type: u1
  star:
    seq:
      - id: base_colour
        type: shared_values::rgb
      - id: distance
        type: u1
  hopping:
    seq:
      - id: background
        type: shared_values::rgb
      - id: brightness
        type: u1
      - id: reserved
        contents: [0, 0]
  movement:
    seq:
      - id: direction
        type: u1
        enum: direction
        valid:
          in-enum: true
  day_and_night:
    seq:
      - id: pieces
        type: u1
      - id: speed
        type: u1
  piano_keys:
    seq:
      - id: fade
        type: u1
      - id: pieces
        type: u1
      - id: speed
        type: u1
      - id: minimum_off
        type: u1
      - id: maximum_off
        type: u1
