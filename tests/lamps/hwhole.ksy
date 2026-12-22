meta:
  id: hwhole
  title: Test-only whole-light colour replies
  imports:
    - /protocol/blocks/standard_status
    - /protocol/blocks/shared_values
    - /protocol/blocks/whole_colour
types:
  notify:
    params:
      - id: segment_count
        type: u1
      - id: segment_group_size
        type: u1
    seq:
      - id: header
        type: u1
        valid: 0xaa
      - id: body
        type: status_reply
      - id: checksum
        type: u1
  status_reply:
    seq:
      - id: domain
        type: u1
        enum: standard_status::domain
        valid: standard_status::domain::colour_mode
      - id: body
        type: mode_reply
  mode_reply:
    seq:
      - id: selector
        type: u1
        valid:
          any-of: [0x02, 0x0d]
      - id: mode_body
        size: 16
        type: ambiguous_reply
    instances:
      mode:
        value: standard_status::colour_mode::whole_static
  ambiguous_reply:
    doc: The same mode tag can carry either a companion flag or a signed Kelvin value.
    instances:
      flagged:
        pos: 0
        type: flagged_reply
      signed_kelvin:
        pos: 0
        type: signed_kelvin_reply
  flagged_reply:
    seq:
      - id: rgb
        type: shared_values::rgb
      - id: kelvin_flag
        type: u1
      - id: companion
        type: shared_values::rgb
      - id: unknown_tail
        size-eos: true
    instances:
      is_kelvin:
        value: kelvin_flag == 1
  signed_kelvin_reply:
    meta:
      endian: be
    seq:
      - id: rgb
        type: shared_values::rgb
      - id: kelvin
        type: s2
      - id: companion
        type: shared_values::rgb
      - id: unknown_tail
        size-eos: true
