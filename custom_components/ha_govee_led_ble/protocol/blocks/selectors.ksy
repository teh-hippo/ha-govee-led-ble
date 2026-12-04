meta:
  id: selectors
  title: Scene, DIY and music selector bodies
  endian: le
  imports:
    - shared_values
doc: |
  Mode selectors carried inside a command frame. Importing this block grants
  nothing; each SKU schema decides which selectors its command frame accepts.
types:
  scene_activate:
    seq:
      - id: code
        type: u2le
      - id: scene_type
        type: u1
  diy_selector:
    seq:
      - id: code
        type: u2le
  music_selector:
    doc: >
      Modes whose parameters travel in an uploaded companion body carry only mode and
      sensitivity; the others carry their style inline. The fixed colour is a zero/nonzero flag, not a palette count.
      The uninterpreted suffix stays opaque.
    seq:
      - id: mode_id
        type: u1
        enum: music_mode
      - id: sensitivity
        type: u1
      - id: style
        type: u1
        if: has_inline_style
      - id: has_fixed_colour
        type: u1
        if: has_inline_style
      - id: rgb
        type: shared_values::rgb
        if: has_inline_style and has_fixed_colour != 0
    instances:
      has_inline_style:
        value: >-
          mode_id == music_mode::rhythm or mode_id == music_mode::spectrum or
          mode_id == music_mode::energetic or mode_id == music_mode::rolling
enums:
  music_mode:
    0x05: energetic
    0x03: rhythm
    0x04: spectrum
    0x06: rolling
    0x30: bloom
    0x31: shiny
    0x32: separation
    0x33: hopping
    0x34: piano_keys
    0x35: fountain
    0x37: day_and_night
