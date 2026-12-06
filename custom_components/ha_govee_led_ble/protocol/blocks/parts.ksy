meta:
  id: parts
  title: Part enable "33" command
  endian: le
doc: |
  A lamp built from physically separate lights (a panel and a ring, two bars, a pole
  and a base) switches each part on or off by its number. The final byte is the XOR
  of bytes 0 through 18. This root is the shape the shared writer builds; each SKU
  schema declares whether it accepts it. The lamp reports each part's state in its
  light status report (lamp_reports). The bytes after the flag stay opaque.
seq:
  - id: header
    contents: [0x33]
  - id: opcode
    type: u1
    enum: command_op
  - id: body
    size: 17
    type: enable
  - id: checksum
    type: u1
enums:
  command_op:
    0x30: part_enable
types:
  enable:
    seq:
      - id: part
        type: u1
      - id: enabled
        type: u1
        valid:
          any-of: [0, 1]
      - id: unknown_tail
        size-eos: true
