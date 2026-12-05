meta:
  id: lamp_reports
  title: Changes a lamp reports unasked
  endian: le
  bit-endian: be
doc: |
  A 20-byte frame the lamp sends on its own after a change: header 0xee, the report,
  its body, then the XOR of bytes 0 through 18. The layouts come from the reference
  alone. Reports and details without a type here stay opaque.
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
        'report::detail': detail
enums:
  report:
    0x20: brightness
    0x30: detail
  detail_kind:
    0x01: light_status
types:
  brightness:
    seq:
      - id: value
        doc: As the model's brightness reply carries it.
        type: u1
      - id: unknown_tail
        size-eos: true
  detail:
    seq:
      - id: kind
        type: u1
        enum: detail_kind
      - id: body
        size-eos: true
        type:
          switch-on: kind
          cases:
            'detail_kind::light_status': light_status
  light_status:
    seq:
      - id: unknown_flags
        type: b7
      - id: is_on
        type: b1
      - id: unknown_tail
        size-eos: true
