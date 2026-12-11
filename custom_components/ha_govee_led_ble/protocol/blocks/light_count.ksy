meta:
  id: light_count
  title: Direct cuttable-strip light-count calibration
  endian: le
seq:
  - id: header
    contents: [0x33]
  - id: opcode
    contents: [0x46]
  - id: body
    size: 17
    type: operation
  - id: checksum
    type: u1
enums:
  action:
    0: start
    1: locate
    3: cancel
    4: confirm
types:
  operation:
    seq:
      - id: action
        type: u1
        enum: action
        valid:
          in-enum: true
      - id: payload
        size-eos: true
        type:
          switch-on: action
          cases:
            'action::locate': locate_body
            _: zero_body
  locate_body:
    seq:
      - id: channel
        contents: [0x00]
      - id: count
        type: u2be
        valid:
          min: 1
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
  zero_body:
    seq:
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
