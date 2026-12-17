meta:
  id: compact_music_selector
  title: Compact music selector
  endian: le
  imports:
    - compact_music
seq:
  - id: header
    contents: [0x33, 0x05, 0x13]
  - id: mode
    type: u1
    enum: compact_music::mode_code
    valid:
      in-enum: true
  - id: sensitivity
    type: u1
    valid:
      max: 99
  - id: padding
    size: 14
  - id: checksum
    type: u1
