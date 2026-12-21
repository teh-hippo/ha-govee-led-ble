meta:
  id: plain_music
  title: Early whole-device music without a fixed-colour flag
  imports:
    - shared_values
seq:
  - id: header
    contents: [0x33, 0x05, 0x01]
  - id: body
    size: 16
    type: music_selector
  - id: checksum
    type: u1
types:
  music_selector:
    seq:
      - id: mode_id
        type: u1
        enum: music_mode
        valid:
          in-enum: true
      - id: sensitivity
        type: u1
        valid:
          max: 99
      - id: rgb
        type: shared_values::rgb
        if: has_rgb
      - id: unknown_tail
        size-eos: true
    instances:
      has_rgb:
        value: mode_id == music_mode::spectrum or mode_id == music_mode::rolling
  music_reply:
    doc: The lamp may report a mode or sensitivity that the writer cannot send.
    seq:
      - id: mode_id
        type: u1
        enum: music_mode
      - id: sensitivity
        type: u1
      - id: rgb
        type: shared_values::rgb
        if: has_rgb
      - id: unknown_tail
        size-eos: true
    instances:
      has_rgb:
        value: mode_id == music_mode::spectrum or mode_id == music_mode::rolling
enums:
  music_mode:
    0: energetic
    1: spectrum
    2: rolling
    3: rhythm
