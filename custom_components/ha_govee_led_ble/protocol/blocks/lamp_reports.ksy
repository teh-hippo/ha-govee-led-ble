meta:
  id: lamp_reports
  title: Changes a lamp reports unasked
  endian: le
doc: |
  A 20-byte frame the lamp sends on its own after a change: header 0xee, the report,
  its body, then the XOR of bytes 0 through 18. The layouts come from the reference
  alone. Reports without a type here stay opaque.
seq:
  - id: report
    type: u1
    enum: report
  - id: body
    size-eos: true
    type:
      switch-on: report
      cases:
        'report::brightness': brightness
enums:
  report:
    0x20: brightness
types:
  brightness:
    seq:
      - id: value
        doc: As the model's brightness reply carries it.
        type: u1
      - id: unknown_tail
        size-eos: true
