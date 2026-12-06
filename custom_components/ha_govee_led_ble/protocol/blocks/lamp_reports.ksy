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
        'report::members': members
        'report::dreamview': dreamview_report
enums:
  report:
    0x20: brightness
    0x30: detail
    0x40: members
    0x60: dreamview
  detail_kind:
    0x01: light_status
  dreamview_kind:
    0x01: switch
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
  members:
    doc: Each DreamView member's connection, one byte per slot in group order; zero means not connected.
    seq:
      - id: connected
        type: u1
        repeat: expr
        repeat-expr: 10
      - id: unknown_tail
        size-eos: true
  dreamview_report:
    seq:
      - id: kind
        type: u1
        enum: dreamview_kind
      - id: is_on
        type: u1
        if: kind == dreamview_kind::switch
      - id: unknown_tail
        size-eos: true
  light_status:
    seq:
      - id: unknown_flags
        type: b7
      - id: is_on
        type: b1
      - id: parts
        doc: On a lamp with parts, each part's state by its part number; on other lamps nothing reads these bytes.
        type: part_status
        repeat: eos
  part_status:
    seq:
      - id: unknown_flags
        type: b7
      - id: enabled
        type: b1
