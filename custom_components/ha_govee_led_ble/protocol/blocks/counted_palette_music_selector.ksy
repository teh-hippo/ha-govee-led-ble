meta:
  id: counted_palette_music_selector
  title: Counted-palette music selector
  endian: le
  imports:
    - counted_palette_music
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
types:
  bar:
    seq:
      - id: header
        contents: [0x33, 0x05, 0x13]
      - id: body
        type: bar_body
      - id: checksum
        type: u1
  bar_body:
    seq:
      - id: sensitivity
        type: u1
      - id: mode_id
        type: u1
        enum: counted_palette_music::bar_mode
      - id: style
        type: u1
        enum: counted_palette_music::music_style
      - id: heavy_bass
        type: u1
        valid:
          max: 1
      - id: padding
        contents: [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
