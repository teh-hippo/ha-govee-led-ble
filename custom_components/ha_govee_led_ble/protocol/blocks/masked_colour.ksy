meta:
  id: masked_colour
  title: Early masked RGB command without a Kelvin field
  endian: le
  imports:
    - shared_values
doc: |
  This 0x0b dialect places its segment mask directly after RGB.
  The separate register_brightness_commands dialect inserts a numeric Kelvin field first.
seq:
  - id: header
    contents: [0x33, 0x05, 0x0b]
  - id: body
    type: colour
  - id: checksum
    type: u1
types:
  colour:
    seq:
      - id: rgb
        type: shared_values::rgb
      - id: mask
        type: u2
        valid:
          min: 1
          max: 0x7fff
      - id: unknown_tail
        size: 11
