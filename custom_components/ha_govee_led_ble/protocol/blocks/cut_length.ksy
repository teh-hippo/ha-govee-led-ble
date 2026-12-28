meta:
  id: cut_length
  title: The length a cuttable strip was cut to, in whole metres or at its last light
  endian: le
seq:
  - id: header
    contents: [0x33]
  - id: opcode
    type: u1
    enum: form
    valid:
      in-enum: true
  - id: body
    size: 17
    type: operation(opcode == form::listed)
  - id: checksum
    type: u1
enums:
  form:
    0x46: channel
    0x5a: listed
  action:
    0: start
    1: locate
    3: cancel
    4: confirm
    5: whole_metres
    6: within_metres
types:
  operation:
    params:
      - id: listed
        type: bool
        doc: The length is one of a list, rather than the length of channel 0.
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
            'action::whole_metres': length_body(listed)
            'action::within_metres': length_body(listed)
            'action::locate': locate_body
            _: zero_body
  length_body:
    doc: >-
      Whole metres sets the length.  Within metres shows that many lights so that a locate can choose the last one.
    params:
      - id: listed
        type: bool
    seq:
      - id: channel
        contents: [0x00]
        if: not listed
      - id: lengths
        doc: How many lengths follow; a strip has one.
        contents: [0x01]
        if: listed
      - id: count
        type: u2be
        valid:
          min: 1
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
  locate_body:
    doc: The light the strip now ends at, counted from 1.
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
