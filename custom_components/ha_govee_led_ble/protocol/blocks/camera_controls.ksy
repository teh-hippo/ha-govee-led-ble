meta:
  id: camera_controls
  title: Camera control "33" commands and their replies
  endian: le
doc: |
  20-byte command frames that tell a camera lamp how it is installed: which way the
  strip runs, where the camera sits, and whether colours blend between sections
  (the gradual register). The final byte is the XOR of bytes 0 through 18. This root
  is the shape the writer builds; each SKU schema declares what it accepts. The
  previous release tested these registers on one lamp only; the value byte of each
  is 0 or 1, and the bytes after it stay opaque.
seq:
  - id: header
    contents: [0x33]
  - id: opcode
    type: u1
    enum: command_op
  - id: body
    size: 17
    type: control_value
  - id: checksum
    type: u1
enums:
  command_op:
    0x30: strip_direction
    0x31: camera_position
    0xa3: gradual
  camera_status:
    0: absent
    1: healthy
    2: incompatible
types:
  control_value:
    doc: Strip direction clockwise (0) or anticlockwise (1); camera at the top (0) or bottom (1); gradient off (0) or on (1).
    seq:
      - id: value
        type: u1
      - id: unknown_tail
        size-eos: true
  camera_state:
    doc: Whether the camera is connected and one the lamp can use. Only healthy has been seen on a lamp.
    seq:
      - id: status
        type: u1
        enum: camera_status
      - id: unknown_tail
        size-eos: true
