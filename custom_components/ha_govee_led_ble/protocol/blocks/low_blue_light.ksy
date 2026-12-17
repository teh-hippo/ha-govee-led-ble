meta:
  id: low_blue_light
  title: Low-blue-light register
  endian: le
doc: |
  The scale-mode setting used by the low-blue-light control. The editor sends
  its level in the blue channel and fixes the other two channels at 100.
seq:
  - id: set_body
    type: set_body
types:
  set_body:
    seq:
      - id: method
        contents: [0x01]
      - id: enabled
        type: u1
        valid:
          any-of: [0, 1]
      - id: red
        type: u1
        valid: 100
      - id: green
        type: u1
        valid: 100
      - id: blue
        type: u1
      - id: padding
        contents: [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
  query_body:
    seq:
      - id: method
        contents: [0x01]
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
