meta:
  id: power_on
  title: Three-state power-on behaviour
  endian: le
  imports:
    - bulk_status
seq:
  - id: header
    contents: [0x33]
  - id: opcode
    contents: [0x41]
  - id: body
    type: setting
  - id: checksum
    type: u1
types:
  setting:
    seq:
      - id: selector
        contents: [0x02]
      - id: state
        type: u1
        enum: bulk_status::power_on_state
        valid:
          in-enum: true
      - id: unknown_tail
        size: 15
