meta:
  id: paired_music
  title: Two-bar music selector
  endian: be
  imports:
    - selectors
    - shared_values
seq:
  - id: header
    contents: [0x33, 0x05, 0x13]
  - id: body
    type: music_write
  - id: checksum
    type: u1
types:
  music_write:
    seq:
      - id: mode
        type: u1
      - id: sensitivity
        type: u1
        valid:
          max: 99
      - id: style
        type: u1
        if: is_rhythm
      - id: fixed
        type: u1
        if: is_base
        valid:
          any-of: [0, 1]
      - id: mask
        type: u1
        enum: shared_values::bar_mask
        if: is_base and fixed == 1
        valid:
          in-enum: true
      - id: rgb
        type: shared_values::rgb
        if: is_base and fixed == 1
      - id: padding
        size: len_padding
    instances:
      len_padding:
        value: '14 - (is_rhythm ? 1 : 0) - (is_base ? 1 : 0) - (is_base and fixed == 1 ? 4 : 0)'
      is_rhythm:
        value: mode == selectors::music_mode::rhythm.to_i
      is_base:
        value: >-
          is_rhythm or mode == selectors::music_mode::energetic.to_i or mode == selectors::music_mode::impact.to_i or
          mode == selectors::music_mode::spray.to_i
