meta:
  id: paired_colour
  title: Two independently addressed colours
  endian: be
  imports:
    - shared_values
seq:
  - id: header
    contents: [0x33, 0x05, 0x0d]
  - id: body
    type: colour_write
  - id: checksum
    type: u1
types:
  colour_write:
    seq:
      - id: mask
        type: u1
        enum: shared_values::bar_mask
        valid:
          in-enum: true
      - id: rgb
        type: shared_values::rgb
      - id: kelvin
        type: u2
      - id: padding
        size: 10
