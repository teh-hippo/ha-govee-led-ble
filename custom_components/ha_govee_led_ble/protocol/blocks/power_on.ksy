meta:
  id: power_on
  title: Three-state power-on behaviour
  endian: le
seq:
  - id: header
    contents: [0x33]
  - id: opcode
    contents: [0x41]
  - id: body
    type: setting
  - id: checksum
    type: u1
enums:
  power_on_state:
    0: previous
    1: "on"
    2: "off"
types:
  setting:
    seq:
      - id: selector
        contents: [0x02]
      - id: state
        type: u1
        enum: power_on_state
        valid:
          in-enum: true
      - id: unknown_tail
        size: 15
  query_body:
    seq:
      - id: selector
        type: u1
        valid:
          any-of: [0, 2]
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
  reply_body:
    seq:
      - id: unknown_prefix
        type: u1
      - id: state
        type: u1
        enum: power_on_state
      - id: unknown_tail
        size-eos: true
