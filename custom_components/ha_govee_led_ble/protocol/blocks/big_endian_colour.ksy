meta:
  id: big_endian_colour
  title: Segment colour with a big-endian mask
  endian: be
  imports:
    - shared_values
doc: |
  An RGB or Kelvin colour and companion, followed by a big-endian segment mask.
seq:
  - id: header
    contents: [0x33, 0x05, 0x14]
  - id: body
    type: colour
  - id: checksum
    type: u1
types:
  colour:
    seq:
      - id: rgb_direct
        type: shared_values::rgb
      - id: kelvin
        type: u2
      - id: rgb_preview
        type: shared_values::rgb
      - id: mask
        type: u2
      - id: unknown_tail
        size: 6
