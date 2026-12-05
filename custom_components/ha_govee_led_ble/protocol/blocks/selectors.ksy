meta:
  id: selectors
  title: Scene, DIY, music and video selector bodies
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
  video_selector:
    doc: >
      The lamp follows the picture its camera sees. The same body is read back while the
      mode runs; the uninterpreted suffix stays opaque.
    seq:
      - id: whole_screen
        type: u1
        valid:
          max: 1
      - id: source
        type: u1
        enum: video_source
      - id: saturation
        type: u1
        valid:
          max: 100
      - id: sound_effects
        type: u1
        valid:
          max: 1
      - id: softness
        type: u1
        valid:
          max: 100
      - id: brightness
        doc: A brightness for the whole strip in video mode; lamps that do not offer it keep what they report.
        type: u1
        valid:
          max: 100
      - id: unknown_tail
        size-eos: true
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
  video_source:
    0x00: movie
    0x01: game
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
