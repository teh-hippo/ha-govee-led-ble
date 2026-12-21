meta:
  id: whole_music
  title: Whole-device music selectors with automatic or fixed colour
  imports:
    - selectors
    - shared_values
doc: |
  Selector 0x03 is a lamp's only music mode, so it carries no mode code: any
  nonzero first byte chooses a fixed colour. Selector 0x0e starts with the
  mode code. Dynamic and soft can carry inline colour; bloom and shiny carry
  sensitivity only, with the other settings in the preceding upload.
seq:
  - id: header
    contents: [0x33, 0x05]
  - id: selector
    type: u1
    enum: selector
    valid:
      in-enum: true
  - id: body
    size: 16
    type:
      switch-on: selector
      cases:
        'selector::single': single_music
        'selector::styled': styled_music(true)
  - id: checksum
    type: u1
enums:
  selector:
    0x03: single
    0x0e: styled
types:
  single_music_reply:
    doc: The only music mode, so its reply carries no mode code; it is dynamic, code 0.
    seq:
      - id: colour_flag
        type: u1
      - id: raw_sensitivity
        type: u1
      - id: rgb
        type: shared_values::rgb
        if: colour_flag != 0
      - id: unknown_tail
        size-eos: true
    instances:
      sensitivity:
        value: 'raw_sensitivity > 99 ? 99 : raw_sensitivity'
      mode_id:
        value: 0
  single_music:
    seq:
      - id: colour_flag
        type: u1
      - id: sensitivity
        type: u1
        valid:
          max: 99
      - id: rgb
        type: shared_values::rgb
        if: has_fixed_colour
      - id: unknown_tail
        size-eos: true
    instances:
      has_fixed_colour:
        value: colour_flag != 0
  styled_music:
    params:
      - id: allow_uploaded_modes
        type: bool
    seq:
      - id: mode_id
        type: u1
        enum: selectors::music_mode
        valid:
          expr: has_inline_colour or (allow_uploaded_modes and (_ == selectors::music_mode::bloom or _ == selectors::music_mode::shiny))
      - id: sensitivity
        type: u1
        valid:
          max: 99
      - id: has_fixed_colour
        type: u1
        valid:
          max: 1
        if: has_inline_colour
      - id: rgb
        type: shared_values::rgb
        if: has_inline_colour and has_fixed_colour == 1
      - id: unknown_tail
        size-eos: true
    instances:
      has_inline_colour:
        value: mode_id == selectors::music_mode::dynamic or mode_id == selectors::music_mode::soft
  styled_music_reply:
    doc: Reply form. Preserve reported values without applying command-side limits.
    seq:
      - id: mode_id
        type: u1
        enum: selectors::music_mode
      - id: sensitivity
        type: u1
      - id: has_fixed_colour
        type: u1
        if: has_inline_colour
      - id: rgb
        type: shared_values::rgb
        if: has_inline_colour and has_fixed_colour != 0
      - id: unknown_tail
        size-eos: true
    instances:
      has_inline_colour:
        value: mode_id == selectors::music_mode::dynamic or mode_id == selectors::music_mode::soft
