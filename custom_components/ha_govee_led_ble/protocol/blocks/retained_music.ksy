meta:
  id: retained_music
  title: Early whole-device music without a fixed-colour flag
  imports:
    - plain_music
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
  music_reply:
    doc: The lamp may report a mode that the writer does not offer.
    seq:
      - id: mode_id
        type: u1
        enum: plain_music::music_mode
      - id: unknown_retained
        type: u1
      - id: rgb
        type: shared_values::rgb
        if: has_rgb
      - id: unknown_tail
        size-eos: true
    instances:
      has_rgb:
        value: mode_id == plain_music::music_mode::spectrum or mode_id == plain_music::music_mode::rolling
  music_selector:
    seq:
      - id: mode_id
        type: u1
        enum: plain_music::music_mode
        valid:
          in-enum: true
      - id: unknown_retained
        type: u1
      - id: rgb
        type: shared_values::rgb
        if: has_rgb
      - id: unknown_tail
        size-eos: true
    instances:
      has_rgb:
        value: mode_id == plain_music::music_mode::spectrum or mode_id == plain_music::music_mode::rolling
