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
  ambiguous_reply:
    seq:
      - id: data
        size: 16
    instances:
      legacy:
        pos: 0
        type: colour_reply
      modern:
        pos: 0
        type: segmented_reply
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
  colour_reply:
    seq:
      - id: sources
        type: source_colour
        repeat: expr
        repeat-expr: 2
      - id: unknown_tail
        size-eos: true
  source_colour:
    seq:
      - id: rgb
        type: shared_values::rgb
      - id: kelvin
        type: s2
  segmented_reply:
    seq:
      - id: unknown
        type: u1
      - id: left_kelvin
        type: s2
      - id: right_kelvin
        type: s2
      - id: unknown_tail
        size-eos: true
