meta:
  id: counted_palette_music_selector
  title: Counted-palette music selector
  endian: le
seq:
  - id: header
    contents: [0x33, 0x05, 0x13]
  - id: mode
    type: u1
  - id: sensitivity
    type: u1
  - id: padding
    contents: [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
  - id: checksum
    type: u1
