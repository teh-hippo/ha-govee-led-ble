meta:
  id: paired_music
  title: Two-bar music selector
  endian: be
  imports:
    - selectors
    - shared_values
    - standard_commands
seq:
  - id: header
    contents: [0x33, 0x05]
  - id: selector
    type: u1
    valid:
      any-of: [standard_commands::multi_sub::early_music.to_i, standard_commands::multi_sub::music.to_i]
  - id: body
    type: music_write(selector)
  - id: checksum
    type: u1
types:
  music_write:
    params:
      - id: selector
        type: u1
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
        value: >-
          (selector == standard_commands::multi_sub::early_music.to_i and mode == early_mode::rhythm.to_i) or
          (selector == standard_commands::multi_sub::music.to_i and mode == selectors::music_mode::rhythm.to_i)
      is_base:
        value: >-
          is_rhythm or
          (selector == standard_commands::multi_sub::early_music.to_i and
            (mode == early_mode::energetic.to_i or mode == early_mode::impact.to_i or mode == early_mode::spray.to_i)) or
          (selector == standard_commands::multi_sub::music.to_i and
            (mode == selectors::music_mode::energetic.to_i or mode == selectors::music_mode::impact.to_i or mode == selectors::music_mode::spray.to_i))
enums:
  early_mode:
    0: energetic
    5: rhythm
    6: impact
    7: spray
