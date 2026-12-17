meta:
  id: part_info
  title: Device information with packed part switches
  imports:
    - indexed_parts
seq:
  - id: header
    contents: [0xaa, 0x07, 0x08]
  - id: padding
    size: 16
  - id: checksum
    type: u1
types:
  query:
    instances:
      light_status:
        value: selector == 8
    seq:
      - id: selector
        type: u1
        valid:
          any-of: [3, 8]
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
  reply:
    seq:
      - id: selector
        type: u1
        valid:
          any-of: [3, 8]
      - id: text
        type: strz
        encoding: ASCII
        if: selector == 3
      - id: status
        type: indexed_parts::packed_status
        if: selector == 8
      - id: padding
        size-eos: true
