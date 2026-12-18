meta:
  id: masked_music
  title: Early RGBIC music selector
  imports:
    - shared_values
seq:
  - id: header
    contents: [0x33, 0x05, 0x11]
  - id: body
    size: 16
    type: music_selector
  - id: checksum
    type: u1
types:
  short_energetic_selector:
    seq:
      - id: mode_id
        type: u1
        enum: music_mode
      - id: sensitivity
        type: u1
        valid:
          max: 99
      - id: style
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
        if: mode_id != music_mode::energetic and has_fixed_colour == 1
      - id: unknown_tail
        size-eos: true
  music_selector:
    seq:
      - id: mode_id
        type: u1
        enum: music_mode
      - id: sensitivity
        type: u1
        valid:
          max: 99
      - id: style
        type: u1
        valid:
          max: 1
        if: mode_id == music_mode::rhythm
      - id: has_fixed_colour
        type: u1
        valid:
          max: 1
      - id: rgb
        type: shared_values::rgb
        if: has_fixed_colour == 1
      - id: unknown_tail
        size-eos: true
enums:
  music_mode:
    16: energetic
    17: rhythm
    18: spectrum
    19: rolling
