meta:
  id: indexed_parts
  title: Indexed part flags
doc: |
  A standalone 0xaa/0x36 reply carries one flag byte per part.
  Indices run from zero.
seq:
  - id: header
    contents: [0xaa, 0x36]
  - id: body
    type: flags(3)
    size: 17
  - id: checksum
    type: u1
types:
  flags:
    params:
      - id: num_parts
        type: u1
    seq:
      - id: parts
        type: flag
        repeat: expr
        repeat-expr: num_parts
      - id: unknown_tail
        size-eos: true
  flag:
    seq:
      - id: value
        type: u1
    instances:
      enabled:
        value: value == 1
