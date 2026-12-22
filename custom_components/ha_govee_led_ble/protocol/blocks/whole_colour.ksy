meta:
  id: whole_colour
  title: Whole-device RGB and Kelvin command
  endian: be
  imports:
    - shared_values
seq:
  - id: header
    contents: [0x33, 0x05, 0x0d]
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
      - id: unknown_tail
        size: 8
