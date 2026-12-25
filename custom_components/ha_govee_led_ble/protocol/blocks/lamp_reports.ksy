meta:
  id: lamp_reports
  title: Changes a lamp reports unasked
  endian: le
  bit-endian: be
doc: |
  What the lamp sends unasked after a change.
seq:
  - id: report
    type: u1
    enum: report
    valid:
      any-of:
        - report::brightness
        - report::detail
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
    0x21: physical_ic_count
    0x22: installed_light_count
    0x30: detail
    0x40: members
    0x60: dreamview
  detail_kind:
    0x12: white_balance_complete
    0x01: light_status
    0x02: speaker_status
    0x03: hdmi_input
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
